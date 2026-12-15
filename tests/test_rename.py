"""Перейменування OHoLex → Planuvalnyk: дані зі старої теки переносяться, старі копії відновлюються."""
import sqlite3
import zipfile

import backup
import paths


def _make_old_dir(root):
    old = root / "OHoLex"
    (old / "uploads").mkdir(parents=True)
    (old / "backups").mkdir()
    with sqlite3.connect(old / "oholex.db") as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE t (v TEXT)")
        db.execute("INSERT INTO t VALUES ('стара нотатка')")
    (old / "uploads" / "файл.txt").write_text("вкладення", encoding="utf-8")
    (old / "server.json").write_text('{"port": 1}', encoding="utf-8")
    return old


def test_old_data_copied_once(tmp_path):
    old = _make_old_dir(tmp_path)
    new = tmp_path / "Planuvalnyk"
    assert paths.migrate_old_name(new, old) is True
    with sqlite3.connect(new / "planuvalnyk.db") as db:
        assert db.execute("SELECT v FROM t").fetchone()[0] == "стара нотатка"
    assert (new / "uploads" / "файл.txt").read_text(encoding="utf-8") == "вкладення"
    assert not (new / "server.json").exists() and not (new / "oholex.db").exists()
    assert (old / "oholex.db").exists()                       # стара тека лишилась
    assert paths.migrate_old_name(new, old) is False          # вдруге нічого не робить


def test_no_old_data_nothing_happens(tmp_path):
    assert paths.migrate_old_name(tmp_path / "Planuvalnyk", tmp_path / "OHoLex") is False
    assert not (tmp_path / "Planuvalnyk").exists()


def test_old_backup_listed_and_restored(client, monkeypatch, tmp_path):
    backup.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    src = tmp_path / "snap.db"
    with sqlite3.connect(src) as db:
        db.execute("CREATE TABLE IF NOT EXISTS probe (v TEXT)")
        db.execute("INSERT INTO probe VALUES ('з oholex-копії')")
    name = "oholex_2026-12-01_120000.zip"
    with zipfile.ZipFile(backup.BACKUP_DIR / name, "w") as z:
        z.write(src, "oholex.db")
    safety = None
    try:
        assert name in [b["name"] for b in backup.list_backups()]
        safety = backup.restore_backup(name)
        with sqlite3.connect(paths.DB_PATH) as db:
            assert db.execute("SELECT v FROM probe").fetchone()[0] == "з oholex-копії"
    finally:
        (backup.BACKUP_DIR / name).unlink(missing_ok=True)
        if safety:  # повернути спільну тестову базу, інакше наступні тести лишаться без таблиць
            backup.restore_backup(safety.name)
