# -*- coding: utf-8 -*-
"""
Резервні копії Planuvalnyk: база + вкладення в один zip у %APPDATA%\\Planuvalnyk\\backups.

- make_backup()      — раз на день під час запуску сервера (і вручну з трею / API); зберігаються KEEP останніх.
- restore_backup()   — відновлення з копії. Спершу робиться копія поточного стану («before-restore»),
                       потім база замінюється копією (через SQLite backup API — коректно і з WAL),
                       вкладення з копії дописуються в теку uploads (наявні файли не видаляються).
"""
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from paths import DATA_DIR, DB_PATH, UPLOAD_DIR

BACKUP_DIR = DATA_DIR / "backups"
KEEP = 14
# копії старої назви програми (oholex_*.zip) теж показуються й відновлюються
_NAME = re.compile(r"^(planuvalnyk|oholex)_\d{4}-\d{2}-\d{2}_\d{6}(_[a-z-]+)?\.zip$")
_DB_NAMES = ("planuvalnyk.db", "oholex.db")


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H%M%S")


def list_backups() -> list:
    """Копії від найновішої: [{name, size, created}]."""
    if not BACKUP_DIR.is_dir():
        return []
    out = []
    files = [f for f in BACKUP_DIR.glob("*.zip") if _NAME.match(f.name)]
    for f in sorted(files, key=lambda f: f.name.split("_", 1)[1], reverse=True):   # за датою в назві
        out.append({"name": f.name, "size": f.stat().st_size,
                    "created": datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds")})
    return out


def _today_done() -> bool:
    today = datetime.now().strftime("%Y-%m-%d")
    return any(b["name"].startswith(f"planuvalnyk_{today}_") for b in list_backups())


def make_backup(force: bool = False, tag: str = "") -> Path | None:
    """Створює копію (якщо сьогодні ще не було або force). Повертає шлях до zip або None."""
    if not DB_PATH.exists() or (not force and _today_done()):
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    name = f"planuvalnyk_{_stamp()}{'_' + tag if tag else ''}.zip"
    target = BACKUP_DIR / name
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "planuvalnyk.db"
        src = sqlite3.connect(str(DB_PATH))
        dst = sqlite3.connect(str(snap))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        part = target.with_suffix(".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "planuvalnyk.db")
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
    with tempfile.TemporaryDirectory() as tmp:
        # спершу читаємо копію повністю: страхувальна копія нижче може мати ту саму назву
        # (відновлення копії «before-restore» у ту саму секунду) і перезаписати файл
        with zipfile.ZipFile(src_zip) as z:
            db_name = next((n for n in _DB_NAMES if n in z.namelist()), None)
            if not db_name:
                raise ValueError("У копії немає бази")
            z.extract(db_name, tmp)
            uploads = []
            for n in z.namelist():
                fname = n.split("/", 1)[1] if n.startswith("uploads/") else ""
                if fname and "/" not in fname and "\\" not in fname and fname not in (".", ".."):
                    z.extract(n, tmp)
                    uploads.append(fname)
        safety = make_backup(force=True, tag="before-restore")
        src = sqlite3.connect(str(Path(tmp) / db_name))
        dst = sqlite3.connect(str(DB_PATH), timeout=10.0)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        for fname in uploads:
            shutil.copyfile(Path(tmp) / "uploads" / fname, UPLOAD_DIR / fname)
    return safety
