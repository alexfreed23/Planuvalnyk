# -*- coding: utf-8 -*-
"""Резервні копії: створення, раз на день, ротація, відновлення бази й вкладень (лише тимчасова папка даних)."""
import zipfile

import backup


def _titles(client):
    return {c["title"] for c in client.get("/api/collections").json()}


def test_backup_contains_db_and_uploads(client, data_dir):
    (backup.UPLOAD_DIR / "note.txt").write_text("вкладення", encoding="utf-8")
    p = backup.make_backup(force=True)
    assert p is not None and p.parent == backup.BACKUP_DIR and str(p).startswith(str(data_dir))
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
    assert "planuvalnyk.db" in names and "uploads/note.txt" in names


def test_daily_backup_only_once(client):
    backup.make_backup(force=True)
    assert backup.make_backup() is None  # сьогодні вже є


def test_prune_keeps_latest(client):
    for b in backup.list_backups():
        (backup.BACKUP_DIR / b["name"]).unlink()
    for i in range(16):
        (backup.BACKUP_DIR / f"planuvalnyk_2026-01-{i + 1:02d}_120000.zip").write_bytes(b"x")
    backup.prune()
    names = [b["name"] for b in backup.list_backups()]
    assert len(names) == backup.KEEP and names[0] == "planuvalnyk_2026-01-16_120000.zip"


def test_restore_brings_back_deleted_collection(client):
    cid = client.post("/api/collections", json={"title": "Відновити мене"}).json()["id"]
    (backup.UPLOAD_DIR / "photo.bin").write_bytes(b"123")
    name = client.post("/api/backups").json()["name"]
    client.delete(f"/api/collections/{cid}")
    (backup.UPLOAD_DIR / "photo.bin").unlink()
    assert "Відновити мене" not in _titles(client)
    r = client.post(f"/api/backups/{name}/restore").json()
    assert r["restored"] == name and r["before_restore"].endswith("_before-restore.zip")
    assert "Відновити мене" in _titles(client)
    assert (backup.UPLOAD_DIR / "photo.bin").read_bytes() == b"123"
    assert any(b["name"] == r["before_restore"] for b in client.get("/api/backups").json())


def test_restore_rejects_bad_names(client):
    assert client.post("/api/backups/..%2F..%2Fx.zip/restore").status_code in (400, 404)
    assert client.post("/api/backups/evil.zip/restore").status_code == 400
    assert client.post("/api/backups/planuvalnyk_2020-01-01_000000.zip/restore").status_code == 404
