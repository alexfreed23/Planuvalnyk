# -*- coding: utf-8 -*-
"""Пошук по всіх колекціях, теги, фільтри «на сьогодні / прострочені»."""
from datetime import date, timedelta


def _col(client, title):
    r = client.post("/api/collections", json={"title": title, "type": "mixed"})
    assert r.status_code == 201
    return r.json()["id"]


def _item(client, cid, title, type_="task", content="", due=None):
    r = client.post(f"/api/collections/{cid}/items", json={"type": type_, "title": title, "content": content, "due_date": due})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _search(client, **params):
    r = client.get("/api/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_tags_normalized_and_returned(client):
    cid = _col(client, "Теги")
    iid = _item(client, cid, "Купити фарбу")
    r = client.put(f"/api/items/{iid}", json={"tags": ["#Ремонт", " ремонт ", "Дім  Дача", "", "<b>"]})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["tags"]) == ["b", "дім-дача", "ремонт"]
    items = client.get(f"/api/collections/{cid}/items").json()
    assert sorted(items[0]["tags"]) == ["b", "дім-дача", "ремонт"]
    # лише теги, без інших полів — теж можна; порожній список прибирає всі
    assert client.put(f"/api/items/{iid}", json={"tags": []}).json()["tags"] == []
    assert client.put(f"/api/items/{iid}", json={"tags": [f"t{n}" for n in range(25)]}).status_code == 400


def test_tags_list_counts_and_cascade(client):
    cid = _col(client, "Лічильник тегів")
    a = _item(client, cid, "a"); b = _item(client, cid, "b")
    client.put(f"/api/items/{a}", json={"tags": ["унікальний-тег", "спільний"]})
    client.put(f"/api/items/{b}", json={"tags": ["спільний"]})
    tags = {t["tag"]: t["count"] for t in client.get("/api/tags").json()}
    assert tags["спільний"] >= 2 and tags["унікальний-тег"] == 1
    client.delete(f"/api/items/{a}")
    assert "унікальний-тег" not in {t["tag"] for t in client.get("/api/tags").json()}
    # архівна колекція в теги й пошук не потрапляє
    client.put(f"/api/collections/{cid}", json={"archived": True})
    assert all(i["collection_id"] != cid for i in _search(client, tag="спільний")["items"])


def test_search_text_cyrillic_case_and_html(client):
    c1 = _col(client, "Робота"); c2 = _col(client, "Дім")
    _item(client, c1, "Звіт для Петренка", content="<p>Надіслати <b>до п’ятниці</b></p>")
    _item(client, c2, "Квитанції", type_="note", content="Оплатити ГАЗ і світло")
    r = _search(client, q="ЗВІТ")
    assert [i["title"] for i in r["items"]] == ["Звіт для Петренка"]
    assert r["items"][0]["collection_title"] == "Робота"
    assert "content" not in r["items"][0]
    # слово з опису (HTML-теги не заважають), кілька слів — мають бути всі
    assert _search(client, q="до п’ятниці")["total"] == 1
    assert _search(client, q="газ світло")["items"][0]["title"] == "Квитанції"
    assert _search(client, q="газ петренка")["total"] == 0
    assert "Оплатити ГАЗ" in _search(client, q="газ")["items"][0]["snippet"]
    # html-розмітка сама по собі не знаходиться
    assert all("Петренка" not in i["title"] for i in _search(client, q="<b>")["items"])
    assert _search(client, q="звіт", collection=c2)["total"] == 0


def test_status_filters(client):
    cid = _col(client, "Фільтри")
    today = date.today(); iso = lambda d: d.isoformat()
    over = _item(client, cid, "фільтр прострочена", due=iso(today - timedelta(days=3)))
    tod = _item(client, cid, "фільтр сьогодні", due=iso(today))
    fut = _item(client, cid, "фільтр завтра", due=iso(today + timedelta(days=1)))
    nod = _item(client, cid, "фільтр без дати")
    don = _item(client, cid, "фільтр виконана", due=iso(today - timedelta(days=1)))
    _item(client, cid, "фільтр нотатка", type_="note")
    client.put(f"/api/items/{don}", json={"done": True})

    ids = lambda st: [i["id"] for i in _search(client, q="фільтр", status=st)["items"]]
    assert ids("overdue") == [over]
    assert ids("today") == [tod]
    assert ids("due") == [over, tod]
    assert set(ids("open")) == {over, tod, fut, nod}
    assert ids("done") == [don]
    assert ids("nodate") == [nod]
    everything = ids("all")
    assert len(everything) == 6 and everything[:2] == [over, tod]   # термінове — першим
    assert client.get("/api/search", params={"status": "nonsense"}).status_code == 400


def test_tag_filter_combines_with_text(client):
    cid = _col(client, "Комбо")
    a = _item(client, cid, "комбо перший"); b = _item(client, cid, "комбо другий")
    client.put(f"/api/items/{a}", json={"tags": ["Терміново"]})
    assert [i["id"] for i in _search(client, q="комбо", tag="#терміново")["items"]] == [a]
    assert _search(client, q="комбо")["total"] == 2
    found = _search(client, tag="терміново")["items"]
    assert found[0]["tags"] == ["терміново"]


def test_move_keeps_tags(client):
    c1 = _col(client, "З"); c2 = _col(client, "До")
    iid = _item(client, c1, "переїзд")
    client.put(f"/api/items/{iid}", json={"tags": ["їде"]})
    r = client.post(f"/api/items/{iid}/move", json={"target_collection_id": c2})
    assert r.json()["tags"] == ["їде"]
