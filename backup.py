# -*- coding: utf-8 -*-
"""
Резервні копії OHoLex: база + вкладення в один zip у %APPDATA%\\OHoLex\\backups.

- make_backup()      — раз на день під час запуску сервера (і вручну з трею / API); зберігаються KEEP останніх.
- restore_backup()   — відновлення з копії. Спершу робиться копія поточного стану («before-restore»),
                       потім база замінюється копією (через SQLite backup API — коректно і з WAL),
                       вкладення з копії дописуються в теку uploads (наявні файли не видаляються).
"""
import re
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from paths import DATA_DIR, DB_PATH, UPLOAD_DIR

BACKUP_DIR = DATA_DIR / "backups"
KEEP = 14
_NAME = re.compile(r"^oholex_\d{4}-\d{2}-\d{2}_\d{6}(_[a-z-]+)?\.zip$")


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H%M%S")


def list_backups() -> list:
    """Копії від найновішої: [{name, size, created}]."""
    if not BACKUP_DIR.is_dir():
        return []
    out = []
    for f in sorted(BACKUP_DIR.glob("oholex_*.zip"), reverse=True):
        if _NAME.match(f.name):
            out.append({"name": f.name, "size": f.stat().st_size,
                        "created": datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds")})
    return out


def _today_done() -> bool:
    today = datetime.now().strftime("%Y-%m-%d")
    return any(b["name"].startswith(f"oholex_{today}_") for b in list_backups())


def make_backup(force: bool = False, tag: str = "") -> Path | None:
    """Створює копію (якщо сьогодні ще не було або force). Повертає шлях до zip або None."""
    if not DB_PATH.exists() or (not force and _today_done()):
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    name = f"oholex_{_stamp()}{'_' + tag if tag else ''}.zip"
    target = BACKUP_DIR / name
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "oholex.db"
        src = sqlite3.connect(str(DB_PATH))
        dst = sqlite3.connect(str(snap))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        part = target.with_suffix(".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "oholex.db")
            if UPLOAD_DIR.is_dir():
                for f in UPLOAD_DIR.iterdir():
                    if f.is_file():
                        z.write(f, f"uploads/{f.name}")
        part.replace(target)
    prune()
    return target


def prune(keep: int = KEEP) -> None:
    """Лишає keep найновіших щоденних копій (копії «before-restore» теж рахуються)."""
    for b in list_backups()[keep:]:
        (BACKUP_DIR / b["name"]).unlink(missing_ok=True)


def restore_backup(name: str) -> Path | None:
    """Відновлює базу й вкладення з копії name. Повертає шлях до копії стану ДО відновлення."""
    if not _NAME.match(name):
        raise ValueError("Невідома назва копії")
    src_zip = BACKUP_DIR / name
    if not src_zip.is_file():
        raise FileNotFoundError(name)
    safety = make_backup(force=True, tag="before-restore")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(src_zip) as z:
        if "oholex.db" not in z.namelist():
            raise ValueError("У копії немає бази")
        z.extract("oholex.db", tmp)
        src = sqlite3.connect(str(Path(tmp) / "oholex.db"))
        dst = sqlite3.connect(str(DB_PATH), timeout=10.0)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        for n in z.namelist():
            fname = n.split("/", 1)[1] if n.startswith("uploads/") else ""
            if fname and "/" not in fname and "\\" not in fname and fname not in (".", ".."):
                (UPLOAD_DIR / fname).write_bytes(z.read(n))
    return safety
