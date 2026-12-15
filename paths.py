# -*- coding: utf-8 -*-
"""
Шляхи OHoLex.

RESOURCE_DIR — шаблони й статика: поруч із кодом або всередині зібраної програми (PyInstaller).
DATA_DIR     — дані користувача (база, вкладення, журнали) у %APPDATA%\\OHoLex, окремо від програми,
               тому встановлення / оновлення / видалення програми їх не зачіпає.
               Для тестів можна підмінити змінною середовища OHOLEX_DATA_DIR.
"""
import os
import sqlite3
import shutil
import sys
from pathlib import Path

APP_NAME = "OHoLex"
APP_ID = "oholex"
APP_VERSION = "2.2.4"

FROZEN = getattr(sys, "frozen", False)
CODE_DIR = Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", CODE_DIR))


def _user_data_dir() -> Path:
    env = os.environ.get("OHOLEX_DATA_DIR")
    if env:
        return Path(env)
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home())
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


DATA_DIR = _user_data_dir()
DB_PATH = DATA_DIR / "oholex.db"
UPLOAD_DIR = DATA_DIR / "uploads"
LOGS_DIR = DATA_DIR / "logs"
SERVER_FILE = DATA_DIR / "server.json"

for _d in (DATA_DIR, UPLOAD_DIR, LOGS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def migrate_legacy_data(legacy_root: Path = CODE_DIR) -> bool:
    """Один раз КОПІЮЄ дані зі старого місця (папка програми: data\\oholex.db + static\\uploads)
    у DATA_DIR. Старі файли лишаються на місці як резервна копія. True — якщо щось скопійовано."""
    old_db = legacy_root / "data" / "oholex.db"
    if DB_PATH.exists() or not old_db.exists() or not legacy_root.is_dir():
        return False
    if os.environ.get("OHOLEX_DATA_DIR") and legacy_root == CODE_DIR:
        # папку даних підмінено (тести) — справжні дані не копіюємо
        return False
    # backup API коректно забирає і вміст WAL-журналу
    src = sqlite3.connect(str(old_db))
    dst = sqlite3.connect(str(DB_PATH))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    old_up = legacy_root / "static" / "uploads"
    if old_up.is_dir():
        for f in old_up.iterdir():
            if f.is_file() and not (UPLOAD_DIR / f.name).exists():
                shutil.copy2(f, UPLOAD_DIR / f.name)
    return True
