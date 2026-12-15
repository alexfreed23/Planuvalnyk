# -*- coding: utf-8 -*-
import sqlite3
from datetime import date, timedelta

import pytest


def _col(client, title="Тест", **kw):
    r = client.post("/api/collections", json={"title": title, **kw})
    assert r.status_code == 201
    return r.json()


def _item(client, cid, **kw):
    r = client.post(f"/api/collections/{cid}/items", json={"type": "task", "title": "t", **kw})
    assert r.status_code == 201
    return r.json()


def test_health_identifies_app(client):
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and r["app"] == "planuvalnyk" and r["version"]


def test_index_and_static_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "<html" in r.text.lower()
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200
    assert client.get("/static/favicon.ico").status_code == 200


def test_collection_lifecycle(client):
    c = _col(client, "Робота", icon="💼", color="#ff0000")
    assert c["title"] == "Робота" and c["task_count"] == 0
    ids = [x["id"] for x in client.get("/api/collections").json()]
    assert c["id"] in ids

    r = client.put(f"/api/collections/{c['id']}", json={"title": "Робота 2"})
    assert r.json()["title"] == "Робота 2"
    assert client.put(f"/api/collections/{c['id']}", json={}).status_code == 400
    assert client.put("/api/collections/nope", json={"title": "x"}).status_code == 404

    # архів: зникає з активних, з'являється в архівних
    client.put(f"/api/collections/{c['id']}", json={"archived": True})
    assert c["id"] not in [x["id"] for x in client.get("/api/collections").json()]
    assert c["id"] in [x["id"] for x in client.get("/api/collections?archived=true").json()]
    client.put(f"/api/collections/{c['id']}", json={"archived": False})
    assert c["id"] in [x["id"] for x in client.get("/api/collections").json()]

    assert client.delete(f"/api/collections/{c['id']}").json() == {"ok": True}
    assert c["id"] not in [x["id"] for x in client.get("/api/collections").json()]


def test_item_crud_and_completion(client):
    c = _col(client)
    it = _item(client, c["id"], title="Купити хліб")
    assert it["done"] == 0 and it["attachments"] == []
    assert client.post("/api/collections/nope/items", json={"type": "task"}).status_code == 404

    r = client.put(f"/api/items/{it['id']}", json={"title": "Купити молоко"}).json()
    assert r["title"] == "Купити молоко"

    r = client.put(f"/api/items/{it['id']}", json={"done": True}).json()
    assert r["done"] == 1 and r["completed_at"]
    counts = next(x for x in client.get("/api/collections").json() if x["id"] == c["id"])
    assert counts["task_count"] == 1 and counts["done_count"] == 1

    r = client.put(f"/api/items/{it['id']}", json={"done": False}).json()
    assert r["done"] == 0 and r["completed_at"] is None

    assert client.put("/api/items/nope", json={"title": "x"}).status_code == 404
    assert client.delete(f"/api/items/{it['id']}").json() == {"ok": True}
    assert client.get(f"/api/collections/{c['id']}/items").json() == []


def test_move_and_reorder(client):
    a, b = _col(client, "A"), _col(client, "B")
    i1, i2, i3 = (_item(client, a["id"], title=t) for t in ("1", "2", "3"))
    _item(client, b["id"], title="b0")

    moved = client.post(f"/api/items/{i2['id']}/move", json={"target_collection_id": b["id"]}).json()
    assert moved["collection_id"] == b["id"] and moved["position"] == 1      # у кінець
    assert client.post(f"/api/items/{i2['id']}/move", json={"target_collection_id": "nope"}).status_code == 404
    assert client.post("/api/items/nope/move", json={"target_collection_id": b["id"]}).status_code == 404

    client.post("/api/items/reorder", json=[{"id": i3["id"], "position": 0}, {"id": i1["id"], "position": 1}])
    titles = [x["title"] for x in client.get(f"/api/collections/{a['id']}/items").json()]
    assert titles == ["3", "1"]
    assert client.post("/api/items/reorder", json=[]).json() == {"ok": True}


def test_due_today(client):
    c = _col(client, "Терміни")
    today = date.today().isoformat()
    past = (date.today() - timedelta(days=2)).isoformat()
    future = (date.today() + timedelta(days=2)).isoformat()
    t_today = _item(client, c["id"], title="сьогодні", due_date=today)
    t_past = _item(client, c["id"], title="прострочене", due_date=past)
    _item(client, c["id"], title="майбутнє", due_date=future)
    done = _item(client, c["id"], title="виконане", due_date=past)
    client.put(f"/api/items/{done['id']}", json={"done": True})

    due = {x["id"]: x["urgency"] for x in client.get("/api/items/due-today").json()}
    assert due.get(t_today["id"]) == "today"
    assert due.get(t_past["id"]) == "overdue"
    assert done["id"] not in due and len([k for k in due if k in (t_today["id"], t_past["id"])]) == 2

    # архівна колекція не показується в «на сьогодні»
    client.put(f"/api/collections/{c['id']}", json={"archived": True})
    due = client.get("/api/items/due-today").json()
    assert t_today["id"] not in [x["id"] for x in due]


def test_attachments_upload_serve_delete(client, data_dir):
    c = _col(client)
    it = _item(client, c["id"])
    r = client.post(f"/api/items/{it['id']}/attachments",
                    files={"file": ("нотатка.txt", "привіт".encode("utf-8"), "text/plain")})
    assert r.status_code == 201
    att = r.json()
    stored = data_dir / "uploads" / att["filename"]
    assert stored.is_file() and att["original_name"] == "нотатка.txt"
    assert client.get(f"/uploads/{att['filename']}").content == "привіт".encode("utf-8")

    items = client.get(f"/api/collections/{c['id']}/items").json()
    assert items[0]["attachments"][0]["id"] == att["id"]

    assert client.delete(f"/api/attachments/{att['id']}").json() == {"ok": True}
    assert not stored.exists()
    assert client.delete(f"/api/attachments/{att['id']}").status_code == 404

    bad = client.post("/api/items/nope/attachments", files={"file": ("x.txt", b"x", "text/plain")})
    assert bad.status_code == 404
    assert list((data_dir / "uploads").glob("*.txt")) == []     # файл до неіснуючого елемента не лишається


def test_deleting_item_and_collection_removes_files(client, data_dir):
    c = _col(client)
    i1, i2 = _item(client, c["id"]), _item(client, c["id"])
    f1 = client.post(f"/api/items/{i1['id']}/attachments", files={"file": ("a.bin", b"1", "x/y")}).json()
    f2 = client.post(f"/api/items/{i2['id']}/attachments", files={"file": ("b.bin", b"2", "x/y")}).json()
    client.delete(f"/api/items/{i1['id']}")
    assert not (data_dir / "uploads" / f1["filename"]).exists()
    client.delete(f"/api/collections/{c['id']}")
    assert not (data_dir / "uploads" / f2["filename"]).exists()


@pytest.mark.parametrize("name", ["..%5Cmain.py", "..%2F..%2Fmain.py", "..%5C..%5Cpaths.py", "nope.txt"])
def test_uploads_no_path_traversal(client, name):
    assert client.get(f"/uploads/{name}").status_code == 404


@pytest.mark.parametrize("name", ["..", ".", "", "..\\main.py", "../main.py", "sub/x.txt"])
def test_serve_upload_rejects_paths_directly(client, name):
    from fastapi import HTTPException
    import main
    with pytest.raises(HTTPException) as e:
        main.serve_upload(name)
    assert e.value.status_code == 404


def test_real_data_not_copied_into_test_dir(data_dir):
    # під час тестів база й вкладення зі старої папки програми не копіюються
    assert list((data_dir / "uploads").glob("5b3fab9e*")) == []


def test_migrate_legacy_data_copies_and_keeps_originals(tmp_path, monkeypatch):
    import paths
    legacy = tmp_path / "old_app"
    (legacy / "data").mkdir(parents=True)
    (legacy / "static" / "uploads").mkdir(parents=True)
    with sqlite3.connect(legacy / "data" / "planuvalnyk.db") as db:
        db.execute("CREATE TABLE t (x TEXT)")
        db.execute("INSERT INTO t VALUES ('стара нотатка')")
    (legacy / "static" / "uploads" / "f.jpg").write_bytes(b"img")

    new = tmp_path / "appdata"
    (new / "uploads").mkdir(parents=True)
    monkeypatch.setattr(paths, "DB_PATH", new / "planuvalnyk.db")
    monkeypatch.setattr(paths, "UPLOAD_DIR", new / "uploads")

    assert paths.migrate_legacy_data(legacy) is True
    with sqlite3.connect(new / "planuvalnyk.db") as db:
        assert db.execute("SELECT x FROM t").fetchone()[0] == "стара нотатка"
    assert (new / "uploads" / "f.jpg").read_bytes() == b"img"
    # оригінали на місці, повторно не копіює
    assert (legacy / "data" / "planuvalnyk.db").exists() and (legacy / "static" / "uploads" / "f.jpg").exists()
    assert paths.migrate_legacy_data(legacy) is False


def test_attachment_type_and_size_checks(client, data_dir, monkeypatch):
    import main
    c = _col(client)
    it = _item(client, c["id"])
    up = lambda name, data, mime="application/octet-stream": client.post(
        f"/api/items/{it['id']}/attachments", files={"file": (name, data, mime)})
    for bad in ("setup.exe", "run.BAT", "script.ps1", "virus.vbs", "link.lnk"):
        r = up(bad, b"MZ")
        assert r.status_code == 415 and "blocked" in r.json()["detail"], bad
    assert up("empty.txt", b"").status_code == 400
    monkeypatch.setattr(main, "MAX_UPLOAD_MB", 1)
    big = up("big.bin", b"0" * (1024 * 1024 + 1))
    assert big.status_code == 413 and "1 MB" in big.json()["detail"]
    assert list((data_dir / "uploads").glob("*.bin")) == []      # обірване завантаження не лишає файлу
    # дивне розширення відкидається, назва без шляхів
    odd = up("../../evil.p h p", b"x").json()
    assert "." not in odd["filename"] and odd["original_name"] == "evil.p h p"
    # HTML / SVG віддаються лише завантаженням (скрипт у них не виконається в програмі), картинки — у браузері
    html = up("page.html", b"<script>alert(1)</script>", "text/html").json()
    r = client.get(f"/uploads/{html['filename']}")
    assert "attachment" in r.headers.get("content-disposition", "") and r.headers["x-content-type-options"] == "nosniff"
    png = up("pic.png", b"\x89PNG\r\n", "image/png").json()
    r = client.get(f"/uploads/{png['filename']}")
    assert "attachment" not in r.headers.get("content-disposition", "") and r.headers["content-type"] == "image/png"
