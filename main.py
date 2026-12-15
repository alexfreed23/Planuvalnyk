# -*- coding: utf-8 -*-
"""
Planuvalnyk – by Oleksii Horbachevskyi
v2.2 – data in %APPDATA%\\Planuvalnyk, installer, tray autostart
v2.1 – adds archive, task moving, due dates, completion timestamps
"""
from fastapi import FastAPI, HTTPException, UploadFile, File, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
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
from datetime import datetime, timezone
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
        ):
            if not _column_exists(c, "items", col):
                c.execute(f"ALTER TABLE items ADD COLUMN {col} {ddl}")
                log.info("Migrated: added items.%s", col)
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

class ItemUpdate(BaseModel):
    title:        Optional[str]  = None
    content:      Optional[str]  = None
    done:         Optional[bool] = None
    position:     Optional[int]  = None
    item_style:   Optional[str]  = None
    due_date:     Optional[str]  = None
    completed_at: Optional[str]  = None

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

@app.get("/api/collections/{cid}/items")
def list_items(cid: str):
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM items WHERE collection_id=? ORDER BY position, created_at",
            (cid,)
        ).fetchall()
        items = [dict(r) for r in rows]
        attach_files(c, items)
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
        c.execute("""
            INSERT INTO items (id, collection_id, type, title, content, done, position, due_date, created_at, updated_at)
            VALUES (?,?,?,?,?,0,?,?,?,?)
        """, (iid, cid, data.type, data.title or "", data.content or "",
              data.position or 0, data.due_date, n, n))
        row = dict(c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone())
    row["attachments"] = []
    return row

@app.put("/api/items/{iid}")
def update_item(iid: str, data: ItemUpdate):
    upd = {k: v for k, v in data.model_dump().items() if v is not None}

    # ── Special handling for `done`: stamp/clear completed_at ──
    if "done" in upd:
        done_bool = bool(upd["done"])
        upd["done"] = 1 if done_bool else 0
        # Only set completed_at server-side if client didn't override it
        if "completed_at" not in upd:
            upd["completed_at"] = now() if done_bool else None

    if not upd:
        raise HTTPException(400, "No fields to update")
    upd["updated_at"] = now()

    with conn() as c:
        result = c.execute(
            f"UPDATE items SET {', '.join(k+'=?' for k in upd)} WHERE id=?",
            (*upd.values(), iid)
        )
        if result.rowcount == 0:
            raise HTTPException(404)
        row = dict(c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone())
        attach_files(c, [row])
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
            UPDATE items SET collection_id=?, position=?, updated_at=? WHERE id=?
        """, (data.target_collection_id, pos, now(), iid))

        row = dict(c.execute("SELECT * FROM items WHERE id=?", (iid,)).fetchone())
        attach_files(c, [row])
    log.info("Moved item %s → collection %s", iid, data.target_collection_id)
    return row

@app.delete("/api/items/{iid}")
def delete_item(iid: str):
    with conn() as c:
        files = c.execute("SELECT filename FROM attachments WHERE item_id=?", (iid,)).fetchall()
        c.execute("DELETE FROM items WHERE id=?", (iid,))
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

# ── Frontend ─────────────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(RESOURCE_DIR / "static")), name="static")

@app.get("/", response_class=HTMLResponse)
def index():
    return (RESOURCE_DIR / "templates" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"status": "ok", "app": APP_ID, "version": APP_VERSION}
