# -*- coding: utf-8 -*-
"""
Planuvalnyk – by Oleksii Horbachevskyi
v2.2 – data in %APPDATA%\\Planuvalnyk, installer, tray autostart
v2.1 – adds archive, task moving, due dates, completion timestamps
"""
from fastapi import FastAPI, HTTPException, UploadFile, File, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, Response
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel
from typing import Optional, List
import sys
import re
import sqlite3
import uuid
import shutil
import logging
import contextlib
from datetime import datetime, timezone, date
import html as _html
from pathlib import Path

from paths import (APP_ID, APP_VERSION, RESOURCE_DIR, DATA_DIR, DB_PATH,
                   UPLOAD_DIR, LOGS_DIR, migrate_legacy_data)

# ── Logging ──────────────────────────────────────────────────────────────────
_handlers = [logging.FileHandler(LOGS_DIR / "server.log", encoding="utf-8")]
if sys.stderr is not None:          # у віконній збірці (без консолі) stderr немає
    _handlers.append(logging.StreamHandler())
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(message)s",
    handlers=_handlers,
)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
log = logging.getLogger("planuvalnyk")

if migrate_legacy_data():
    log.info("Дані скопійовано зі старої папки програми в %s (оригінали залишено)", DATA_DIR)

# ── Database ─────────────────────────────────────────────────────────────────
@contextlib.contextmanager
def conn():
    c = sqlite3.connect(str(DB_PATH), timeout=10.0)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode = WAL")
    c.execute("PRAGMA synchronous  = NORMAL")
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()

def _column_exists(c, table: str, col: str) -> bool:
    return any(r["name"] == col for r in c.execute(f"PRAGMA table_info({table})"))

def init_db():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS collections (
            id         TEXT PRIMARY KEY,
            title      TEXT NOT NULL,
            icon       TEXT DEFAULT '📋',
            color      TEXT DEFAULT '#7c6af7',
            type       TEXT DEFAULT 'tasks',
            position   INTEGER DEFAULT 0,
            archived   INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS items (
            id            TEXT PRIMARY KEY,
            collection_id TEXT NOT NULL,
            type          TEXT NOT NULL,
            title         TEXT,
            content       TEXT,
            done          INTEGER DEFAULT 0,
            position      INTEGER DEFAULT 0,
            item_style    TEXT,
            due_date      TEXT,
            completed_at  TEXT,
            created_at    TEXT NOT NULL,
            updated_at    TEXT NOT NULL,
            FOREIGN KEY (collection_id) REFERENCES collections(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS attachments (
            id            TEXT PRIMARY KEY,
            item_id       TEXT NOT NULL,
            filename      TEXT NOT NULL,
            original_name TEXT NOT NULL,
            mime_type     TEXT NOT NULL,
            size          INTEGER NOT NULL,
            created_at    TEXT NOT NULL,
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_items_collection ON items(collection_id, position);
        CREATE INDEX IF NOT EXISTS idx_items_due        ON items(due_date);
        CREATE INDEX IF NOT EXISTS idx_atts_item        ON attachments(item_id);
        CREATE INDEX IF NOT EXISTS idx_col_archived     ON collections(archived);
        """)
        # ── Migrations for existing databases ────────────────────────────
        for col in ("archived",):
            if not _column_exists(c, "collections", col):
                c.execute(f"ALTER TABLE collections ADD COLUMN {col} INTEGER DEFAULT 0")
                log.info("Migrated: added collections.%s", col)
        for col, ddl in (
            ("due_date",     "TEXT"),
            ("completed_at", "TEXT"),
            ("parent_id",    "TEXT REFERENCES items(id) ON DELETE CASCADE"),   # 2.3: підзадачі
        ):
            if not _column_exists(c, "items", col):
                c.execute(f"ALTER TABLE items ADD COLUMN {col} {ddl}")
                log.info("Migrated: added items.%s", col)
        c.execute("CREATE INDEX IF NOT EXISTS idx_items_parent ON items(parent_id)")
        # 2.3: теги задач і нотаток (без регістру: зберігаються малими літерами, без «#»)
        c.executescript("""
        CREATE TABLE IF NOT EXISTS item_tags (
            item_id TEXT NOT NULL,
            tag     TEXT NOT NULL,
            PRIMARY KEY (item_id, tag),
            FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_item_tags_tag ON item_tags(tag);
        """)
    log.info("Database ready at %s", DB_PATH)

init_db()

# ── Резервна копія: раз на день під час запуску (зберігаються 14 останніх) ───
import backup
try:
    _b = backup.make_backup()
    if _b:
        log.info("Резервну копію створено: %s", _b.name)
except Exception:
    log.exception("Не вдалося створити резервну копію")

def now()  -> str: return datetime.now(timezone.utc).isoformat()
def uid()  -> str: return uuid.uuid4().hex

# ── Models ───────────────────────────────────────────────────────────────────
class CollectionCreate(BaseModel):
    title: str
    icon:  Optional[str] = "📋"
    color: Optional[str] = "#7c6af7"
    type:  Optional[str] = "tasks"

class CollectionUpdate(BaseModel):
    title:    Optional[str]  = None
    icon:     Optional[str]  = None
    color:    Optional[str]  = None
    archived: Optional[bool] = None

class ItemCreate(BaseModel):
    type:     str
    title:    Optional[str] = ""
    content:  Optional[str] = ""
    position: Optional[int] = 0
    due_date: Optional[str] = None   # ISO 8601 date "YYYY-MM-DD"
    parent_id: Optional[str] = None  # підзадача цієї задачі

class ItemUpdate(BaseModel):
    title:        Optional[str]  = None
    content:      Optional[str]  = None
    done:         Optional[bool] = None
    position:     Optional[int]  = None
    item_style:   Optional[str]  = None
    due_date:     Optional[str]  = None
    completed_at: Optional[str]  = None
    parent_id:    Optional[str]  = None   # "" — зробити звичайною задачею (не підзадачею)
    tags:         Optional[List[str]] = None  # повний новий список тегів ([] — прибрати всі)
    with_subtasks: Optional[bool] = None  # done=True: позначити виконаними й усі підзадачі

class ItemMove(BaseModel):
    target_collection_id: str
    position:             Optional[int] = None

class ReorderEntry(BaseModel):
    id:       str
    position: int

# ── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(title="Planuvalnyk", docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=512)

# ── Резервні копії ───────────────────────────────────────────────────────────
@app.get("/api/backups")
def api_list_backups():
    return backup.list_backups()

@app.post("/api/backups")
def api_make_backup():
    p = backup.make_backup(force=True)
    if p is None:
        raise HTTPException(400, "Немає бази для копіювання")
    return {"name": p.name}

@app.post("/api/backups/{name}/restore")
def api_restore_backup(name: str):
    try:
        safety = backup.restore_backup(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except FileNotFoundError:
        raise HTTPException(404, "Копію не знайдено")
    log.info("Відновлено з копії %s (стан до відновлення: %s)", name, safety.name if safety else "—")
    return {"restored": name, "before_restore": safety.name if safety else None}

# ── Collections ──────────────────────────────────────────────────────────────
@app.get("/api/collections")
def list_collections(archived: bool = Query(False)):
    """List active collections (archived=False by default)."""
    with conn() as c:
        rows = c.execute(f"""
            SELECT
                col.*,
                COALESCE(SUM(CASE WHEN it.type='task'                THEN 1 ELSE 0 END), 0) AS task_count,
                COALESCE(SUM(CASE WHEN it.type='task' AND it.done=1  THEN 1 ELSE 0 END), 0) AS done_count,
                COALESCE(SUM(CASE
                    WHEN it.type='task' AND it.done=0
                    AND date(it.due_date) <= date('now', 'localtime')
                    THEN 1 ELSE 0 END), 0) AS due_today_count
            FROM collections col
            LEFT JOIN items it ON it.collection_id = col.id
            WHERE col.archived = ?
            GROUP BY col.id
            ORDER BY col.position, col.created_at
        """, (1 if archived else 0,)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/collections", status_code=201)
def create_collection(data: CollectionCreate):
    cid = uid(); n = now()
    with conn() as c:
        pos = c.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM collections").fetchone()[0]
        c.execute(
            "INSERT INTO collections (id, title, icon, color, type, position, archived, created_at, updated_at) VALUES (?,?,?,?,?,?,0,?,?)",
            (cid, data.title, data.icon, data.color, data.type, pos, n, n),
        )
        row = dict(c.execute("SELECT * FROM collections WHERE id=?", (cid,)).fetchone())
    row.update(task_count=0, done_count=0, due_today_count=0)
    log.info("Created collection '%s' (%s)", data.title, cid)
    return row

@app.put("/api/collections/{cid}")
def update_collection(cid: str, data: CollectionUpdate):
    upd = {k: v for k, v in data.model_dump().items() if v is not None}
    if "archived" in upd:
        upd["archived"] = 1 if upd["archived"] else 0
    if not upd:
        raise HTTPException(400, "No fields to update")
    upd["updated_at"] = now()
    with conn() as c:
        c.execute(f"UPDATE collections SET {', '.join(k+'=?' for k in upd)} WHERE id=?",
                  (*upd.values(), cid))
        row = c.execute("SELECT * FROM collections WHERE id=?", (cid,)).fetchone()
    if not row:
        raise HTTPException(404)
    if "archived" in upd:
        log.info("Collection %s archived=%s", cid, upd["archived"])
    return dict(row)

@app.delete("/api/collections/{cid}")
def delete_collection(cid: str):
    with conn() as c:
        files = c.execute(
            "SELECT a.filename FROM attachments a JOIN items i ON a.item_id=i.id WHERE i.collection_id=?",
            (cid,)
        ).fetchall()
        c.execute("DELETE FROM collections WHERE id=?", (cid,))
    for f in files:
        p = UPLOAD_DIR / f["filename"]
        if p.exists():
            p.unlink()
    log.info("Deleted collection %s", cid)
    return {"ok": True}

# ── Items ────────────────────────────────────────────────────────────────────
# Підзадачі: items.parent_id → задача-батько (будь-яка глибина, та сама колекція).
# Правило: задача виконана лише тоді, коли виконані всі її підзадачі.
def _descendants(c, iid) -> list:
    return [r[0] for r in c.execute("""
        WITH RECURSIVE sub(id) AS (
            SELECT id FROM items WHERE parent_id=?
            UNION SELECT i.id FROM items i JOIN sub ON i.parent_id = sub.id)
        SELECT id FROM sub""", (iid,))]

def _ancestors(c, iid) -> list:
    out, seen = [], {iid}
    pid = c.execute("SELECT parent_id FROM items WHERE id=?", (iid,)).fetchone()
    pid = pid[0] if pid else None
    while pid and pid not in seen:
        out.append(pid); seen.add(pid)
        r = c.execute("SELECT parent_id FROM items WHERE id=?", (pid,)).fetchone()
        pid = r[0] if r else None
    return out

def _check_parent(c, iid, parent_id, collection_id):
    p = c.execute("SELECT id, type, collection_id FROM items WHERE id=?", (parent_id,)).fetchone()
    if not p:
        raise HTTPException(404, "Parent task not found")
    if p["type"] != "task" or p["collection_id"] != collection_id:
        raise HTTPException(400, "A subtask must belong to a task in the same collection")
    if iid and (parent_id == iid or parent_id in _descendants(c, iid)):
        raise HTTPException(400, "A task can't be a subtask of itself or of its own subtask")

def _subtree_done(c, iid) -> bool:
    ids = [iid] + _descendants(c, iid)
    return c.execute(f"SELECT COUNT(*) FROM items WHERE done=0 AND id IN ({','.join('?' * len(ids))})", ids).fetchone()[0] == 0

def _undo_ancestors(c, iid, n):
    """Підзадача не виконана → її батьки теж не виконані."""
    anc = _ancestors(c, iid)
    if anc:
        c.execute(f"UPDATE items SET done=0, completed_at=NULL, updated_at=? WHERE done=1 AND id IN ({','.join('?' * len(anc))})",
                  (n, *anc))

def attach_files(c, items):
    if not items:
        return items
    ids = [i["id"] for i in items]
    placeholders = ",".join("?" * len(ids))
    atts = c.execute(
        f"SELECT * FROM attachments WHERE item_id IN ({placeholders}) ORDER BY created_at",
        ids
    ).fetchall()
    grouped = {}
    for a in atts:
        grouped.setdefault(a["item_id"], []).append(dict(a))
    for it in items:
        it["attachments"] = grouped.get(it["id"], [])
    return items

# ── Теги ─────────────────────────────────────────────────────────────────────
MAX_TAGS, MAX_TAG_LEN = 20, 30

def norm_tag(t: str) -> str:
    """«  #Робота  Дім » → «робота-дім»: без #, малими літерами, пробіли → дефіс."""
    t = re.sub(r"\s+", "-", str(t or "").strip().lstrip("#").strip()).casefold()
    t = re.sub(r"[,;<>\"']", "", t).strip("-")
    return t[:MAX_TAG_LEN]

def clean_tags(tags) -> list:
    out = []
    for t in tags or []:
        t = norm_tag(t)
        if t and t not in out:
            out.append(t)
    if len(out) > MAX_TAGS:
        raise HTTPException(400, f"No more than {MAX_TAGS} tags per item")
    return out

def set_tags(c, iid, tags):
    c.execute("DELETE FROM item_tags WHERE item_id=?", (iid,))
    c.executemany("INSERT INTO item_tags (item_id, tag) VALUES (?,?)", [(iid, t) for t in tags])

def attach_tags(c, items):
    if not items:
        return items
    ids = [i["id"] for i in items]
    grouped = {}
    for r in c.execute(f"SELECT item_id, tag FROM item_tags WHERE item_id IN ({','.join('?' * len(ids))}) ORDER BY tag", ids):
        grouped.setdefault(r["item_id"], []).append(r["tag"])
    for it in items:
        it["tags"] = grouped.get(it["id"], [])
    return items

def enrich(c, items):
    attach_files(c, items)
    attach_tags(c, items)
    return items

@app.get("/api/tags")
def list_tags():
    """Усі теги з кількістю елементів (лише в неархівних колекціях), найуживаніші першими."""
    with conn() as c:
        rows = c.execute("""
            SELECT t.tag, COUNT(*) AS count FROM item_tags t
            JOIN items it ON it.id = t.item_id JOIN collections col ON col.id = it.collection_id
            WHERE col.archived = 0 GROUP BY t.tag ORDER BY count DESC, t.tag""").fetchall()
    return [dict(r) for r in rows]

# ── Пошук по всіх колекціях ──────────────────────────────────────────────────
SEARCH_STATUSES = {"all", "open", "done", "today", "overdue", "due", "nodate"}

def plain_text(content: str) -> str:
    """HTML опису → звичайний текст (для пошуку й уривка)."""
    t = re.sub(r"<(br|/p|/div|/li)[^>]*>", " ", content or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()

def _snippet(text: str, terms: list, width: int = 120) -> str:
    if not text:
        return ""
    low = text.casefold()
    pos = min((p for p in (low.find(t) for t in terms) if p >= 0), default=0)
    start = max(0, pos - width // 3)
    cut = text[start:start + width]
    return ("…" if start else "") + cut + ("…" if start + width < len(text) else "")

@app.get("/api/search")
def search(q: str = "", tag: str = "", status: str = "all", collection: str = "", limit: int = Query(200, ge=1, le=1000)):
    """
    Пошук по назвах і описах у всіх неархівних колекціях. Регістр не важливий (зокрема кирилиця),
    кілька слів — мають бути всі. tag — один тег; status: all / open / done / today / overdue /
    due (сьогодні + прострочені) / nodate — фільтри лише для задач.
    """
    if status not in SEARCH_STATUSES:
        raise HTTPException(400, "Unknown status")
    terms = [t for t in q.casefold().split() if t]
    tag = norm_tag(tag) if tag else ""
    today = date.today().isoformat()
    sql = """SELECT it.*, col.title AS collection_title, col.icon AS collection_icon, col.color AS collection_color,
                     par.title AS parent_title
              FROM items it JOIN collections col ON col.id = it.collection_id
              LEFT JOIN items par ON par.id = it.parent_id
              WHERE col.archived = 0"""
    args = []
    if collection:
        sql += " AND it.collection_id = ?"; args.append(collection)
    if tag:
        sql += " AND it.id IN (SELECT item_id FROM item_tags WHERE tag = ?)"; args.append(tag)
    sql += " ORDER BY it.updated_at DESC"
    with conn() as c:
        rows = [dict(r) for r in c.execute(sql, args)]
        out = []
        for it in rows:
            is_task = it["type"] == "task"
            due = (it["due_date"] or "")[:10]
            if status != "all":
                if not is_task:
                    continue
                done = bool(it["done"])
                ok = {"open": not done, "done": done,
                      "today": not done and due == today,
                      "overdue": not done and bool(due) and due < today,
                      "due": not done and bool(due) and due <= today,
                      "nodate": not done and not due}[status]
                if not ok:
                    continue
            text = plain_text(it["content"])
            if terms:
                hay = f"{it['title'] or ''} {text}".casefold()
                if not all(t in hay for t in terms):
                    continue
            if not terms and not tag and status == "all" and it["type"] == "heading":
                continue
            it["snippet"] = _snippet(text, terms)
            it["urgency"] = ("overdue" if due < today else "today" if due == today else None) if is_task and due and not it["done"] else None
            out.append(it)
        # спершу прострочені й на сьогодні, далі за датою, решта — свіжіші зверху
        out.sort(key=lambda i: (0 if i["urgency"] == "overdue" else 1 if i["urgency"] == "today" else 2,
                                (i["due_date"] or "9999") if i["urgency"] else "",
                                i["done"]))
        total = len(out)
        out = out[:limit]
        for it in out:
            it.pop("content", None)
        attach_tags(c, out)
    return {"total": total, "items": out}

@app.get("/api/collections/{cid}/items")
def list_items(cid: str):
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM items WHERE collection_id=? ORDER BY position, created_at",
            (cid,)
        ).fetchall()
        items = [dict(r) for r in rows]
        enrich(c, items)
    return items

@app.get("/api/items/due-today")
def due_today():
    """
    All incomplete tasks whose due_date is today or earlier (overdue included).
    Used by the sidebar 'Due today' widget.
    """
    with conn() as c:
        rows = c.execute("""
            SELECT
                it.id, it.title, it.due_date, it.collection_id,
                col.title AS collection_title,
                col.icon  AS collection_icon,
                col.color AS collection_color,
                CASE
                    WHEN date(it.due_date) < date('now','localtime') THEN 'overdue'
                    ELSE 'today'
                END AS urgency
            FROM items it
            JOIN collections col ON col.id = it.collection_id
            WHERE it.type='task'
              AND it.done=0
              AND col.archived=0
              AND it.due_date IS NOT NULL
              AND date(it.due_date) <= date('now','localtime')
            ORDER BY it.due_date, it.position
        """).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/collections/{cid}/items", status_code=201)
def create_item(cid: str, data: ItemCreate):
    iid = uid(); n = now()
    with conn() as c:
        if not c.execute("SELECT 1 FROM collections WHERE id=?", (cid,)).fetchone():
            raise HTTPException(404, "Collection not found")
        if data.parent_id:
            if data.type != "task":
                raise HTTPException(400, "Only tasks can be subtasks")
            _check_parent(c, None, data.parent_id, cid)
        c.execute("""
            INSERT INTO items (id, collection_id, type, title, content, done, position, due_date, parent_id, created_at, updated_at)
            VALUES (?,?,?,?,?,0,?,?,?,?,?)
        """, (iid, cid, data.type, data.title or "", data.content or "",
              data.position or 0, data.due_date, data.parent_id or None, n, n))
        if data.parent_id:
            _undo_ancestors(c, iid, n)
        row = dict(c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone())
    row["attachments"] = []
    row["tags"] = []
    return row

@app.put("/api/items/{iid}")
def update_item(iid: str, data: ItemUpdate):
    upd = {k: v for k, v in data.model_dump().items() if v is not None}
    with_subtasks = bool(upd.pop("with_subtasks", False))
    new_parent = upd.pop("parent_id", None)       # None — не змінювати, "" — зняти з підзадач
    new_tags = upd.pop("tags", None)              # None — не змінювати
    if new_tags is not None:
        new_tags = clean_tags(new_tags)

    # ── Special handling for `done`: stamp/clear completed_at ──
    if "done" in upd:
        done_bool = bool(upd["done"])
        upd["done"] = 1 if done_bool else 0
        # Only set completed_at server-side if client didn't override it
        if "completed_at" not in upd:
            upd["completed_at"] = now() if done_bool else None

    if not upd and new_parent is None and new_tags is None:
        raise HTTPException(400, "No fields to update")
    n = upd["updated_at"] = now()

    with conn() as c:
        cur = c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone()
        if not cur:
            raise HTTPException(404)
        if new_parent is not None:
            if new_parent:
                if cur["type"] != "task":
                    raise HTTPException(400, "Only tasks can be subtasks")
                _check_parent(c, iid, new_parent, cur["collection_id"])
            upd["parent_id"] = new_parent or None
        subs = _descendants(c, iid) if upd.get("done") == 1 else []
        open_subs = [r[0] for r in c.execute(
            f"SELECT id FROM items WHERE done=0 AND id IN ({','.join('?' * len(subs))})", subs)] if subs else []
        if open_subs and not with_subtasks:
            raise HTTPException(409, {"code": "open_subtasks", "count": len(open_subs),
                                      "message": f"{len(open_subs)} subtask(s) are not done yet"})
        c.execute(f"UPDATE items SET {', '.join(k+'=?' for k in upd)} WHERE id=?", (*upd.values(), iid))
        if new_tags is not None:
            set_tags(c, iid, new_tags)
        if open_subs:
            c.execute(f"UPDATE items SET done=1, completed_at=?, updated_at=? WHERE id IN ({','.join('?' * len(open_subs))})",
                      (upd.get("completed_at") or n, n, *open_subs))
        # невиконана підзадача (знята позначка або щойно перенесена під виконану задачу) → батьки невиконані
        if (upd.get("done") == 0 or upd.get("parent_id")) and not _subtree_done(c, iid):
            _undo_ancestors(c, iid, n)
        row = dict(c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone())
        enrich(c, [row])
    return row

@app.post("/api/items/{iid}/move")
def move_item(iid: str, data: ItemMove):
    """Move an item to a different collection."""
    with conn() as c:
        if not c.execute("SELECT 1 FROM items WHERE id=?", (iid,)).fetchone():
            raise HTTPException(404, "Item not found")
        if not c.execute("SELECT 1 FROM collections WHERE id=?", (data.target_collection_id,)).fetchone():
            raise HTTPException(404, "Target collection not found")

        # Determine position: end of target collection unless caller specifies
        if data.position is None:
            pos = c.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM items WHERE collection_id=?",
                (data.target_collection_id,)
            ).fetchone()[0]
        else:
            pos = data.position

        c.execute("""
            UPDATE items SET collection_id=?, position=?, parent_id=NULL, updated_at=? WHERE id=?
        """, (data.target_collection_id, pos, now(), iid))
        # підзадачі переїжджають разом із задачею; перенесена підзадача стає звичайною задачею
        subs = _descendants(c, iid)
        if subs:
            c.execute(f"UPDATE items SET collection_id=? WHERE id IN ({','.join('?' * len(subs))})",
                      (data.target_collection_id, *subs))

        row = dict(c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone())
        enrich(c, [row])
    log.info("Moved item %s → collection %s", iid, data.target_collection_id)
    return row

@app.delete("/api/items/{iid}")
def delete_item(iid: str):
    with conn() as c:
        ids = [iid] + _descendants(c, iid)       # підзадачі видаляються разом із задачею
        files = c.execute(f"SELECT filename FROM attachments WHERE item_id IN ({','.join('?' * len(ids))})", ids).fetchall()
        c.execute(f"DELETE FROM items WHERE id IN ({','.join('?' * len(ids))})", ids)
    for f in files:
        p = UPLOAD_DIR / f["filename"]
        if p.exists():
            p.unlink()
    return {"ok": True}

@app.post("/api/items/reorder")
def reorder_items(entries: List[ReorderEntry]):
    if not entries:
        return {"ok": True}
    with conn() as c:
        c.executemany(
            "UPDATE items SET position=? WHERE id=?",
            [(e.position, e.id) for e in entries]
        )
    return {"ok": True}

# ── Attachments ──────────────────────────────────────────────────────────────
MAX_UPLOAD_MB = 50
# програми й скрипти: вкладенням вони не потрібні, а випадковий подвійний клік по них небезпечний
BLOCKED_EXT = {".exe", ".com", ".scr", ".msi", ".msp", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse",
               ".wsf", ".wsh", ".hta", ".cpl", ".dll", ".sys", ".lnk", ".pif", ".reg", ".jar", ".appx", ".msix", ".application"}
# у браузері відкриваються лише ці типи; решта (зокрема HTML і SVG, де може бути скрипт) — тільки завантаженням
INLINE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".pdf", ".txt", ".webm", ".mp3", ".wav", ".ogg", ".m4a", ".mp4"}


def _safe_ext(name: str) -> str:
    ext = Path(name or "").suffix.lower()
    return ext if re.fullmatch(r"\.[a-z0-9]{1,10}", ext) else ""


@app.post("/api/items/{iid}/attachments", status_code=201)
async def upload_attachment(iid: str, file: UploadFile = File(...)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM items WHERE id=?", (iid,)).fetchone():
            raise HTTPException(404, "Item not found")
    name = Path(file.filename or "file").name
    ext = _safe_ext(name)
    if ext in BLOCKED_EXT:
        raise HTTPException(415, f"Files of type {ext} can't be attached (programs and scripts are blocked)")
    fname = uid() + ext
    dst = UPLOAD_DIR / fname
    limit = MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    with open(dst, "wb") as f:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                dst.unlink(missing_ok=True)
                raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB")
            f.write(chunk)
    if size == 0:
        dst.unlink(missing_ok=True)
        raise HTTPException(400, "File is empty")
    aid = uid(); n = now()
    with conn() as c:
        if not c.execute("SELECT 1 FROM items WHERE id=?", (iid,)).fetchone():
            dst.unlink(missing_ok=True)
            raise HTTPException(404, "Item not found")
        c.execute(
            "INSERT INTO attachments (id, item_id, filename, original_name, mime_type, size, created_at) VALUES (?,?,?,?,?,?,?)",
            (aid, iid, fname, name, file.content_type or "application/octet-stream", size, n)
        )
        row = dict(c.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone())
    log.info("Upload '%s' (%d B) → item %s", name, size, iid)
    return row

@app.delete("/api/attachments/{aid}")
def delete_attachment(aid: str):
    with conn() as c:
        row = c.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone()
        if not row:
            raise HTTPException(404)
        c.execute("DELETE FROM attachments WHERE id=?", (aid,))
    p = UPLOAD_DIR / row["filename"]
    if p.exists():
        p.unlink()
    return {"ok": True}

@app.get("/uploads/{filename}")
def serve_upload(filename: str):
    # лише ім'я файлу, без шляхів: не можна вийти за межі папки вкладень
    if Path(filename).name != filename or filename in ("", ".", ".."):
        raise HTTPException(404)
    p = UPLOAD_DIR / filename
    if not p.is_file():
        raise HTTPException(404)
    headers = {"X-Content-Type-Options": "nosniff"}
    if p.suffix.lower() in INLINE_EXT:
        return FileResponse(str(p), headers=headers)
    return FileResponse(str(p), headers=headers, filename=filename, media_type="application/octet-stream")

# ── Експорт / імпорт (Markdown, друк у PDF) ──────────────────────────────────
import mdio
from urllib.parse import quote as _quote

MAX_IMPORT_KB = 2048

def _collection_with_items(cid: str):
    with conn() as c:
        col = c.execute("SELECT * FROM collections WHERE id=?", (cid,)).fetchone()
        if not col:
            raise HTTPException(404, "Collection not found")
        items = [dict(r) for r in c.execute(
            "SELECT * FROM items WHERE collection_id=? ORDER BY position, created_at", (cid,))]
        attach_tags(c, items)
    return dict(col), items

def _safe_filename(title: str, ext: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title or "").strip(" .") or "collection"
    return name[:80] + ext

@app.get("/api/collections/{cid}/export.md")
def export_markdown(cid: str):
    col, items = _collection_with_items(cid)
    fname = _safe_filename(col["title"], ".md")
    return Response(mdio.to_markdown(col, items).encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=\"collection.md\"; filename*=UTF-8''{_quote(fname)}"})

@app.get("/api/collections/{cid}/print", response_class=HTMLResponse)
def print_collection(cid: str, lang: str = "uk"):
    """Сторінка для друку: браузер одразу відкриває діалог друку, звідти — «Зберегти як PDF»."""
    col, items = _collection_with_items(cid)
    return mdio.to_print_html(col, items, "en" if lang == "en" else "uk",
                              datetime.now().strftime("%d.%m.%Y %H:%M"))

class MarkdownImport(BaseModel):
    text:     str
    filename: Optional[str] = None

@app.post("/api/import/markdown", status_code=201)
def import_markdown(data: MarkdownImport):
    """Нова колекція з Markdown (формат — як в експорті; звичайні списки «- …» стають задачами)."""
    if len(data.text.encode("utf-8")) > MAX_IMPORT_KB * 1024:
        raise HTTPException(413, f"File is larger than {MAX_IMPORT_KB} KB")
    fallback = Path(data.filename or "").stem.strip() or "Imported"
    md = mdio.parse_markdown(data.text, fallback_title=fallback)
    if not md.items:
        raise HTTPException(400, "Nothing to import: no tasks, headings or notes found")
    cid, n = uid(), now()
    count = 0
    with conn() as c:
        cpos = c.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM collections").fetchone()[0]
        c.execute("INSERT INTO collections (id, title, icon, color, type, position, archived, created_at, updated_at) "
                  "VALUES (?,?,?,?,?,?,0,?,?)", (cid, md.title, md.icon or "📥", "#7c6af7", md.type, cpos, n, n))
        pos = 0

        def add(it, parent_id=None):
            nonlocal pos, count
            iid = uid()
            done = it.type == "task" and it.done
            completed = (it.completed_at + "T12:00:00+00:00") if (done and it.completed_at) else (n if done else None)
            c.execute("""INSERT INTO items (id, collection_id, type, title, content, done, position, due_date,
                         completed_at, parent_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (iid, cid, it.type, it.title[:500], mdio.text_to_html(it.content) if it.content else "",
                       1 if done else 0, pos, it.due_date, completed, parent_id, n, n))
            pos += 1
            count += 1
            tags = clean_tags(it.tags[:MAX_TAGS])
            if tags:
                set_tags(c, iid, tags)
            for k in it.children:
                add(k, iid)

        for it in md.items:
            add(it)
        row = dict(c.execute("SELECT * FROM collections WHERE id=?", (cid,)).fetchone())
    log.info("Imported collection '%s' (%s): %d items", md.title, cid, count)
    row.update(task_count=0, done_count=0, due_today_count=0, imported=count)
    return row

# ── Frontend ─────────────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(RESOURCE_DIR / "static")), name="static")

@app.get("/", response_class=HTMLResponse)
def index():
    return (RESOURCE_DIR / "templates" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"status": "ok", "app": APP_ID, "version": APP_VERSION}
