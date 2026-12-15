# -*- coding: utf-8 -*-
"""
Експорт колекції в Markdown / сторінку для друку (PDF) та імпорт з Markdown.

Формат Markdown (сумісний з Obsidian Tasks, читається будь-яким редактором):

    # 🛒 Покупки                      ← назва колекції (емодзі на початку — її іконка)

    ## Розділ                         ← заголовок (heading)
    - [ ] Задача 📅 2026-12-20 #дім   ← задача, дата, теги
      - [x] Підзадача ✅ 2026-12-15   ← підзадача (відступ 2 пробіли на рівень), дата виконання
      Опис задачі — рядки з відступом під нею
    ### Нотатка                       ← нотатка: заголовок 3-го рівня, далі її текст
    Текст нотатки
    #тег #ще-тег                      ← рядок лише з тегами — теги нотатки
"""
from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass, field
from typing import List, Optional

DATE_RE = re.compile(r"\s*📅\s*(\d{4}-\d{2}-\d{2})")
DONE_RE = re.compile(r"\s*✅\s*(\d{4}-\d{2}-\d{2})")
TAGS_TAIL_RE = re.compile(r"(?:\s+#[^\s#]+)+\s*$")
TASK_RE = re.compile(r"^(\s*)[-*+]\s+(?:\[( |x|X)\]\s*)?(.*)$")
TAGS_ONLY_RE = re.compile(r"^\s*(#[^\s#]+\s*)+$")


# ── HTML опису ↔ текст ───────────────────────────────────────────────────────
def html_to_text(content: str) -> str:
    """HTML з редактора опису → текст з переносами рядків."""
    t = re.sub(r"<(div|p)[^>]*>\s*<br\s*/?>\s*</\1>", "\n", content or "", flags=re.I)   # порожній рядок
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"<(div|p|h\d)(\s[^>]*)?>", "\n", t, flags=re.I)       # новий абзац у редакторі
    t = re.sub(r"</(div|p|h\d)>", "", t, flags=re.I)
    t = re.sub(r"</li>", "\n", t, flags=re.I)
    t = re.sub(r"<li[^>]*>", "• ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = _html.unescape(t).replace("\xa0", " ")
    lines = [ln.rstrip() for ln in t.split("\n")]
    out = "\n".join(lines).strip("\n")
    return re.sub(r"\n{3,}", "\n\n", out)


def text_to_html(text: str) -> str:
    return "<br>".join(_html.escape(ln, quote=False) for ln in (text or "").split("\n"))


# ── Експорт ──────────────────────────────────────────────────────────────────
def _children(items, pid):
    return [i for i in items if (i.get("parent_id") or None) == pid]


def _roots(items):
    ids = {i["id"] for i in items}
    return [i for i in items if not i.get("parent_id") or i["parent_id"] not in ids]


def _tags_str(tags) -> str:
    return "".join(f" #{t}" for t in tags or [])


def to_markdown(col: dict, items: List[dict]) -> str:
    """items — у порядку показу (position), з полями tags."""
    out = [f"# {(col.get('icon') or '').strip()} {col['title']}".replace("#  ", "# ").rstrip(), ""]

    def task(it, depth):
        pad = "  " * depth
        line = f"{pad}- [{'x' if it.get('done') else ' '}] {(it.get('title') or '').strip()}"
        if it.get("due_date"):
            line += f" 📅 {it['due_date'][:10]}"
        if it.get("done") and it.get("completed_at"):
            line += f" ✅ {it['completed_at'][:10]}"
        line += _tags_str(it.get("tags"))
        out.append(line)
        desc = html_to_text(it.get("content") or "")
        for ln in desc.split("\n") if desc else []:
            out.append(f"{pad}  {ln}" if ln.strip() else "")
        for k in _children(items, it["id"]):
            if k["type"] == "task":
                task(k, depth + 1)

    prev = None
    for it in _roots(items):
        t = it["type"]
        if t == "heading":
            if out[-1] != "":
                out.append("")
            out += [f"## {(it.get('title') or '').strip()}", ""]
        elif t == "note":
            if out[-1] != "":
                out.append("")
            out.append(f"### {(it.get('title') or '').strip() or '…'}")
            body = html_to_text(it.get("content") or "")
            if body:
                out.append(body)
            if it.get("tags"):
                out.append(_tags_str(it["tags"]).strip())
            out.append("")
        else:
            if prev == "note" and out[-1] != "":
                out.append("")
            task(it, 0)
        prev = t
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"


# ── Імпорт ───────────────────────────────────────────────────────────────────
@dataclass
class MdItem:
    type: str
    title: str = ""
    content: str = ""
    done: bool = False
    due_date: Optional[str] = None
    completed_at: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    children: List["MdItem"] = field(default_factory=list)
    depth: int = 0


@dataclass
class MdCollection:
    title: str
    icon: Optional[str]
    type: str
    items: List[MdItem]          # корінь; підзадачі — у children


def _split_title(text: str):
    """«Задача 📅 2026-12-20 ✅ 2026-12-21 #a #b» → (назва, дата, виконано, теги)."""
    due = done_at = None
    m = DATE_RE.search(text)
    if m:
        due = m.group(1)
        text = text[:m.start()] + text[m.end():]
    m = DONE_RE.search(text)
    if m:
        done_at = m.group(1)
        text = text[:m.start()] + text[m.end():]
    tags = []
    m = TAGS_TAIL_RE.search(text)
    if m and m.start() > 0:
        tags = [t[1:] for t in m.group(0).split()]
        text = text[:m.start()]
    return text.strip(), due, done_at, tags


def _is_emoji(tok: str) -> bool:
    return bool(tok) and not any(ch.isalnum() for ch in tok) and len(tok) <= 8


def parse_markdown(text: str, fallback_title: str = "Imported") -> MdCollection:
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    title, icon = None, None
    roots: List[MdItem] = []
    stack: List[MdItem] = []          # відкриті задачі для вкладення
    note: Optional[MdItem] = None
    last_task: Optional[MdItem] = None
    para: List[str] = []              # вільний текст поза нотатками

    def flush_para():
        nonlocal para
        body = "\n".join(para).strip("\n")
        if body.strip():
            first, _, rest = body.partition("\n")
            roots.append(MdItem("note", first.strip()[:200], rest.strip("\n")))
        para = []

    def end_note():
        nonlocal note
        if note is not None:
            note.content = note.content.strip("\n")
            note = None

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            stripped = line = ""      # огорожі коду — як звичайний текст без позначок
        if re.match(r"^#\s+\S", stripped) and title is None and not roots and note is None:
            head = stripped[2:].strip()
            first, _, rest = head.partition(" ")
            if _is_emoji(first) and rest:
                icon, title = first, rest.strip()
            else:
                title = head
            continue
        m_h = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m_h and not TAGS_ONLY_RE.match(stripped):
            flush_para(); end_note()
            stack, last_task = [], None
            level, txt = len(m_h.group(1)), m_h.group(2).strip()
            if level <= 2:
                roots.append(MdItem("heading", txt))
            else:
                t, _, _, tags = _split_title(txt)
                note = MdItem("note", t, tags=tags)
                roots.append(note)
            continue
        m_t = TASK_RE.match(line)
        if m_t and note is None:
            flush_para()
            indent = len(m_t.group(1).expandtabs(2))
            depth = indent // 2
            t, due, done_at, tags = _split_title(m_t.group(3))
            it = MdItem("task", t, done=(m_t.group(2) or " ").lower() == "x", due_date=due,
                        completed_at=done_at, tags=tags, depth=depth)
            while stack and stack[-1].depth >= depth:
                stack.pop()
            (stack[-1].children if stack else roots).append(it)
            stack.append(it)
            last_task = it
            continue
        if note is not None:
            if TAGS_ONLY_RE.match(stripped):
                note.tags += [t[1:] for t in stripped.split()]
            elif m_t:                         # список усередині нотатки — це її текст
                note.content += line.strip() + "\n"
            else:
                note.content += stripped + "\n"
            continue
        if last_task is not None and line.startswith(" ") and stripped:
            last_task.content = (last_task.content + "\n" if last_task.content else "") + stripped
            continue
        if not stripped:
            if para:
                flush_para()
            last_task = None if not stack else last_task
            continue
        stack, last_task = [], None
        para.append(stripped)
    flush_para(); end_note()

    kinds = set()

    def walk(xs):
        for x in xs:
            kinds.add(x.type)
            walk(x.children)
    walk(roots)
    if kinds == {"note"}:
        ctype = "notes"
    elif "note" in kinds:
        ctype = "mixed"
    else:
        ctype = "tasks"
    return MdCollection(title=(title or fallback_title)[:200], icon=icon, type=ctype, items=roots)


# ── Сторінка для друку (збереження в PDF) ────────────────────────────────────
LABELS = {
    "en": {"done": "done", "due": "due", "of": "of", "tasks": "tasks", "printed": "Printed",
           "hint": "To save as PDF choose “Save as PDF” / “Microsoft Print to PDF” as the printer."},
    "uk": {"done": "виконано", "due": "до", "of": "з", "tasks": "задач", "printed": "Надруковано",
           "hint": "Щоб зберегти в PDF, оберіть принтер «Зберегти як PDF» / «Microsoft Print to PDF»."},
}


def to_print_html(col: dict, items: List[dict], lang: str = "uk", printed: str = "") -> str:
    L = LABELS.get(lang, LABELS["uk"])
    e = lambda s: _html.escape(s or "", quote=True)   # noqa: E731
    tasks = [i for i in items if i["type"] == "task"]
    done = sum(1 for i in tasks if i.get("done"))
    parts = []

    def tags(it):
        return "".join(f'<span class="tag">#{e(t)}</span>' for t in it.get("tags") or [])

    def task(it):
        meta = []
        if it.get("due_date"):
            meta.append(f'{L["due"]} {e(it["due_date"][:10])}')
        if it.get("done") and it.get("completed_at"):
            meta.append(f'{L["done"]} {e(it["completed_at"][:10])}')
        desc = html_to_text(it.get("content") or "")
        kids = [k for k in _children(items, it["id"]) if k["type"] == "task"]
        return (f'<li class="task{" done" if it.get("done") else ""}"><span class="box">{"✓" if it.get("done") else ""}</span>'
                f'<span class="t">{e(it.get("title"))}</span>'
                + (f' <span class="meta">{" · ".join(meta)}</span>' if meta else "") + tags(it)
                + (f'<div class="desc">{text_to_html(desc)}</div>' if desc else "")
                + (f'<ul>{"".join(task(k) for k in kids)}</ul>' if kids else "") + "</li>")

    open_ul = False
    for it in _roots(items):
        if it["type"] == "task":
            if not open_ul:
                parts.append("<ul>")
                open_ul = True
            parts.append(task(it))
            continue
        if open_ul:
            parts.append("</ul>")
            open_ul = False
        if it["type"] == "heading":
            parts.append(f"<h2>{e(it.get('title'))}</h2>")
        else:
            body = html_to_text(it.get("content") or "")
            parts.append(f'<div class="note"><h3>{e(it.get("title"))}</h3>'
                         + (f"<p>{text_to_html(body)}</p>" if body else "") + tags(it) + "</div>")
    if open_ul:
        parts.append("</ul>")
    summary = f'{done} {L["of"]} {len(tasks)} {L["tasks"]} {L["done"]}' if tasks else ""
    return f"""<!DOCTYPE html>
<html lang="{e(lang)}"><head><meta charset="utf-8"><title>{e(col['title'])}</title>
<style>
@page {{ size: A4; margin: 16mm 15mm; }}
body {{ font: 12pt/1.45 "Segoe UI", Arial, sans-serif; color: #111; max-width: 780px; margin: 24px auto; padding: 0 16px; }}
h1 {{ font-size: 20pt; margin: 0 0 2px; }} .sub {{ color: #666; font-size: 9.5pt; margin-bottom: 14px; }}
h2 {{ font-size: 14pt; margin: 18px 0 6px; border-bottom: 1px solid #ddd; padding-bottom: 3px; }}
ul {{ list-style: none; padding-left: 0; margin: 4px 0; }} ul ul {{ padding-left: 24px; }}
li.task {{ margin: 4px 0; break-inside: avoid; }}
.box {{ display: inline-block; width: 12px; height: 12px; border: 1.4px solid #555; border-radius: 3px; margin-right: 8px;
        font-size: 10px; line-height: 12px; text-align: center; vertical-align: -1px; }}
li.done > .t {{ text-decoration: line-through; color: #777; }}
.meta {{ color: #666; font-size: 9.5pt; }} .tag {{ color: #5b4fd6; font-size: 9.5pt; margin-left: 6px; }}
.desc {{ color: #444; font-size: 10.5pt; margin: 2px 0 0 22px; }}
.note {{ border: 1px solid #ddd; border-radius: 6px; padding: 8px 12px; margin: 10px 0; break-inside: avoid; }}
.note h3 {{ margin: 0 0 4px; font-size: 12pt; }} .note p {{ margin: 0; }}
.hint {{ background: #f3f1ff; border-radius: 6px; padding: 8px 12px; font-size: 10pt; margin-bottom: 14px; }}
@media print {{ .hint {{ display: none; }} body {{ margin: 0; }} }}
</style></head><body>
<div class="hint">{e(L["hint"])}</div>
<h1>{e((col.get("icon") or "") + " " + col["title"]).strip()}</h1>
<div class="sub">{e(summary)}{" · " if summary and printed else ""}{e(L["printed"] + " " + printed) if printed else ""}</div>
{"".join(parts)}
<script>window.addEventListener('load', () => setTimeout(() => window.print(), 300));</script>
</body></html>"""
