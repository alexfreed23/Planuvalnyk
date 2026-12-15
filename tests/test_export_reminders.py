# -*- coding: utf-8 -*-
"""Експорт у Markdown / друк, імпорт з Markdown, нагадування з трею."""
from datetime import date, timedelta

import mdio
import reminders
import tray


def _col(client, title, type_="mixed", icon="🛒"):
    r = client.post("/api/collections", json={"title": title, "type": type_, "icon": icon})
    assert r.status_code == 201
    return r.json()["id"]


def _item(client, cid, title, type_="task", content="", due=None, parent=None):
    r = client.post(f"/api/collections/{cid}/items",
                    json={"type": type_, "title": title, "content": content, "due_date": due, "parent_id": parent})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_export_markdown_and_import_roundtrip(client):
    cid = _col(client, "Ремонт: кухня")
    _item(client, cid, "Матеріали", "heading")
    t1 = _item(client, cid, "Купити фарбу", content="Біла, 5 л<br>Магазин &amp; склад", due="2026-12-20")
    client.put(f"/api/items/{t1}", json={"tags": ["дім", "ремонт"]})
    s1 = _item(client, cid, "Валик", parent=t1)
    client.put(f"/api/items/{s1}", json={"done": True})
    _item(client, cid, "Стрічка", parent=t1)
    n1 = _item(client, cid, "Розміри", "note", content="Стіна 3.2 м<div>Вікно 1.4 м</div>")
    client.put(f"/api/items/{n1}", json={"tags": ["заміри"]})

    r = client.get(f"/api/collections/{cid}/export.md")
    assert r.status_code == 200
    assert "filename*=UTF-8''" in r.headers["content-disposition"]
    md = r.text
    assert md.startswith("# 🛒 Ремонт: кухня\n")
    assert "## Матеріали" in md
    assert "- [ ] Купити фарбу 📅 2026-12-20 #дім #ремонт" in md
    assert "  Біла, 5 л\n  Магазин & склад" in md
    assert "  - [x] Валик ✅ " in md and "  - [ ] Стрічка" in md
    assert "### Розміри\nСтіна 3.2 м\nВікно 1.4 м\n#заміри" in md

    r = client.post("/api/import/markdown", json={"text": md, "filename": "x.md"})
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["title"] == "Ремонт: кухня" and new["icon"] == "🛒" and new["type"] == "mixed" and new["imported"] == 5
    items = client.get(f"/api/collections/{new['id']}/items").json()
    by = {i["title"]: i for i in items}
    assert by["Матеріали"]["type"] == "heading"
    paint = by["Купити фарбу"]
    assert paint["due_date"] == "2026-12-20" and paint["tags"] == ["дім", "ремонт"] and not paint["done"]
    assert mdio.html_to_text(paint["content"]) == "Біла, 5 л\nМагазин & склад"
    assert by["Валик"]["parent_id"] == paint["id"] and by["Валик"]["done"] == 1
    assert by["Стрічка"]["parent_id"] == paint["id"]
    assert by["Розміри"]["type"] == "note" and by["Розміри"]["tags"] == ["заміри"]
    # повторний експорт імпортованої колекції дає той самий текст (крім дати виконання — вона та сама)
    again = client.get(f"/api/collections/{new['id']}/export.md").text
    assert again == md


def test_import_plain_markdown_list(client):
    text = "Список на тиждень\n\n- молоко\n- хліб\n  - житній\n* [x] яйця\n"
    r = client.post("/api/import/markdown", json={"text": text, "filename": "Покупки.md"})
    assert r.status_code == 201, r.text
    col = r.json()
    assert col["title"] == "Покупки" and col["type"] == "mixed"
    items = client.get(f"/api/collections/{col['id']}/items").json()
    titles = [(i["type"], i["title"]) for i in items]
    assert ("note", "Список на тиждень") in titles
    assert [t for k, t in titles if k == "task"] == ["молоко", "хліб", "житній", "яйця"]
    by = {i["title"]: i for i in items}
    assert by["житній"]["parent_id"] == by["хліб"]["id"] and by["яйця"]["done"] == 1


def test_import_rejects_empty_and_huge(client):
    assert client.post("/api/import/markdown", json={"text": "\n\n"}).status_code == 400
    assert client.post("/api/import/markdown", json={"text": "x" * (2049 * 1024)}).status_code == 413


def test_print_page(client):
    cid = _col(client, "Друк <тест>", "tasks", "📋")
    t = _item(client, cid, "Перша <b>задача</b>", due="2026-12-24")
    client.put(f"/api/items/{t}", json={"done": True})
    _item(client, cid, "Друга")
    r = client.get(f"/api/collections/{cid}/print")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    page = r.text
    assert "Друк &lt;тест&gt;" in page and "Перша &lt;b&gt;задача&lt;/b&gt;" in page
    assert "1 з 2 задач виконано" in page and "window.print()" in page
    assert "Save as PDF" in client.get(f"/api/collections/{cid}/print?lang=en").text
    assert client.get("/api/collections/nope/print").status_code == 404
    assert client.get("/api/collections/nope/export.md").status_code == 404


def test_parse_markdown_details():
    md = mdio.parse_markdown("# 📚 Книги\n- [ ] Кобзар #вірші #класика\n\n### Цитата\nрядок 1\n- не задача\n")
    assert (md.title, md.icon, md.type) == ("Книги", "📚", "mixed")
    task, note = md.items
    assert task.title == "Кобзар" and task.tags == ["вірші", "класика"]
    assert note.type == "note" and note.content == "рядок 1\n- не задача"
    assert mdio.parse_markdown("# Без іконки\n- a").icon is None
    assert mdio.parse_markdown("- [ ] #1 у списку").items[0].title == "#1 у списку"


# ── нагадування ──────────────────────────────────────────────────────────────
def test_reminders_once_per_day():
    items = [{"id": "a", "title": "Подзвонити", "urgency": "today"},
             {"id": "b", "title": "Сплатити рахунок", "urgency": "overdue"}]
    new, st = reminders.pick_new(items, None, "2026-12-15")
    assert [i["id"] for i in new] == ["a", "b"] and st == {"date": "2026-12-15", "ids": ["a", "b"]}
    new, st2 = reminders.pick_new(items, st, "2026-12-15")
    assert new == [] and st2 == st
    items.append({"id": "c", "title": "Нова", "urgency": "today"})
    new, st3 = reminders.pick_new(items, st2, "2026-12-15")
    assert [i["id"] for i in new] == ["c"]
    # виконана задача зникає зі стану; наступного дня нагадуємо знову
    new, st4 = reminders.pick_new(items[1:], st3, "2026-12-15")
    assert new == [] and st4["ids"] == ["b", "c"]
    new, _ = reminders.pick_new(items[1:], st4, "2026-12-16")
    assert [i["id"] for i in new] == ["b", "c"]


def test_reminder_message():
    msg = reminders.message([{"id": str(i), "title": f"Задача {i}", "urgency": "today"} for i in range(5)]
                            + [{"id": "x", "title": "Дуже " * 20, "urgency": "overdue"}])
    lines = msg.split("\n")
    assert lines[0] == "На сьогодні 5 задач, прострочено 1:"
    assert lines[1].startswith("• Дуже") and lines[1].endswith("…") and len(lines[1]) <= 43
    assert lines[-1] == "…і ще 3"
    assert reminders.message([{"id": "1", "title": "", "urgency": "overdue"}]) == "Прострочено 1 задача:\n• (без назви)"
    assert reminders.menu_label(0) == "На сьогодні задач немає" and reminders.menu_label(2) == "Задачі на сьогодні: 2"


def test_tray_check_reminders(client, monkeypatch):
    """Трей питає сервер, показує сповіщення один раз, вимикач у меню працює."""
    cid = _col(client, "Нагадування", "tasks")
    _item(client, cid, "Сьогоднішня", due=date.today().isoformat())
    _item(client, cid, "Вчорашня", due=(date.today() - timedelta(days=1)).isoformat())
    _item(client, cid, "Завтрашня", due=(date.today() + timedelta(days=1)).isoformat())
    monkeypatch.setattr(tray, "fetch_due", lambda: client.get("/api/items/due-today").json())
    shown = []
    monkeypatch.setattr(tray, "notify", shown.append)
    tray.SETTINGS_FILE.unlink(missing_ok=True)
    try:
        new = tray.check_reminders()
        titles = {i["title"] for i in new}
        assert {"Сьогоднішня", "Вчорашня"} <= titles and "Завтрашня" not in titles
        assert len(shown) == 1 and "Вчорашня" in shown[0]
        assert tray.check_reminders() == [] and len(shown) == 1        # удруге — тиша
        assert "Задачі на сьогодні" in tray._due_label()
        tray._on_reminders(None, None)
        assert tray.reminders_enabled() is False
        labels = [str(i.text) for i in tray.build_icon().menu.items if i.text]
        assert "Нагадувати про задачі з датою" in labels and any("на сьогодні" in t.lower() for t in labels)
    finally:
        tray.SETTINGS_FILE.unlink(missing_ok=True)
