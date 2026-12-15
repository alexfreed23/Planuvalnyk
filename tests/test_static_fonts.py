"""Шрифти лежать локально: сторінка не звертається до Google Fonts, fonts.css і файли шрифтів віддаються."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_no_google_fonts_in_page():
    html = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    assert "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html
    assert "/static/css/fonts.css" in html


def test_fonts_css_points_to_existing_files(client):
    r = client.get("/static/css/fonts.css")
    assert r.status_code == 200
    names = set(re.findall(r"url\(\.\./fonts/([^)]+)\)", r.text))
    assert names, "у fonts.css немає жодного шрифту"
    for n in names:
        f = client.get(f"/static/fonts/{n}")
        assert f.status_code == 200 and f.content[:4] == b"wOF2", n
