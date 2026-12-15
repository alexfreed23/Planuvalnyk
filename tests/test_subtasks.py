# -*- coding: utf-8 -*-
"""Підзадачі: задача виконана лише тоді, коли виконані всі її підзадачі."""


def _col(client, title="Підзадачі"):
    r = client.post("/api/collections", json={"title": title})
    assert r.status_code == 201
    return r.json()["id"]


def _task(client, cid, parent=None, title="t"):
    body = {"type": "task", "title": title}
    if parent:
        body["parent_id"] = parent
    r = client.post(f"/api/collections/{cid}/items", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _items(client, cid):
    return {i["id"]: i for i in client.get(f"/api/collections/{cid}/items").json()}


def test_parent_done_only_after_all_subtasks(client):
    cid = _col(client)
    main = _task(client, cid, title="Головна")
    subs = [_task(client, cid, main, f"Крок {n}") for n in range(5)]
    assert all(_items(client, cid)[s]["parent_id"] == main for s in subs)

    r = client.put(f"/api/items/{main}", json={"done": True})
    assert r.status_code == 409 and r.json()["detail"]["count"] == 5
    assert _items(client, cid)[main]["done"] == 0

    for s in subs:
        assert client.put(f"/api/items/{s}", json={"done": True}).status_code == 200
    assert client.put(f"/api/items/{main}", json={"done": True}).status_code == 200
    assert _items(client, cid)[main]["done"] == 1


def test_complete_with_subtasks(client):
    cid = _col(client)
    main = _task(client, cid)
    a = _task(client, cid, main)
    b = _task(client, cid, a)                       # підзадача підзадачі
    r = client.put(f"/api/items/{main}", json={"done": True, "with_subtasks": True})
    assert r.status_code == 200
    items = _items(client, cid)
    assert all(items[x]["done"] == 1 and items[x]["completed_at"] for x in (main, a, b))


def test_undone_subtask_reopens_parents(client):
    cid = _col(client)
    main = _task(client, cid)
    a = _task(client, cid, main)
    b = _task(client, cid, a)
    client.put(f"/api/items/{main}", json={"done": True, "with_subtasks": True})
    client.put(f"/api/items/{b}", json={"done": False})
    items = _items(client, cid)
    assert items[main]["done"] == 0 and items[a]["done"] == 0 and items[main]["completed_at"] is None

    # нова підзадача під виконаною задачею теж знімає з неї позначку
    client.put(f"/api/items/{main}", json={"done": True, "with_subtasks": True})
    _task(client, cid, main)
    assert _items(client, cid)[main]["done"] == 0


def test_indent_outdent_and_cycles(client):
    cid = _col(client)
    a, b, c = (_task(client, cid) for _ in range(3))
    assert client.put(f"/api/items/{b}", json={"parent_id": a}).status_code == 200
    assert client.put(f"/api/items/{c}", json={"parent_id": b}).status_code == 200
    assert client.put(f"/api/items/{a}", json={"parent_id": c}).status_code == 400   # цикл
    assert client.put(f"/api/items/{a}", json={"parent_id": a}).status_code == 400
    note = client.post(f"/api/collections/{cid}/items", json={"type": "note", "title": "n"}).json()["id"]
    assert client.put(f"/api/items/{c}", json={"parent_id": note}).status_code == 400  # батько — лише задача
    other = _task(client, _col(client, "Інша"))
    assert client.put(f"/api/items/{c}", json={"parent_id": other}).status_code == 400  # інша колекція
    assert client.put(f"/api/items/{c}", json={"parent_id": ""}).status_code == 200
    assert _items(client, cid)[c]["parent_id"] is None

    # виконана задача, під яку перенесли невиконану, стає невиконаною
    client.put(f"/api/items/{a}", json={"done": True, "with_subtasks": True})
    assert client.put(f"/api/items/{c}", json={"parent_id": a}).status_code == 200
    assert _items(client, cid)[a]["done"] == 0


def test_delete_and_move_take_subtasks(client):
    cid, cid2 = _col(client), _col(client, "Куди")
    main = _task(client, cid)
    a = _task(client, cid, main)
    b = _task(client, cid, a)
    r = client.post(f"/api/items/{main}/move", json={"target_collection_id": cid2})
    assert r.status_code == 200
    moved = _items(client, cid2)
    assert set(moved) == {main, a, b} and moved[b]["parent_id"] == a and not _items(client, cid)

    # перенесена окремо підзадача стає звичайною задачею
    client.post(f"/api/items/{b}/move", json={"target_collection_id": cid})
    assert _items(client, cid)[b]["parent_id"] is None

    client.delete(f"/api/items/{main}")
    assert not _items(client, cid2)


def test_subtask_validation(client):
    cid = _col(client)
    r = client.post(f"/api/collections/{cid}/items", json={"type": "task", "parent_id": "немає"})
    assert r.status_code == 404
    main = _task(client, cid)
    r = client.post(f"/api/collections/{cid}/items", json={"type": "note", "parent_id": main})
    assert r.status_code == 400
