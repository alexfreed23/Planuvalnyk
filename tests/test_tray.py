# -*- coding: utf-8 -*-
import socket
import sys
import uuid

import pytest

import tray


def test_pick_port_skips_busy_port():
    first = tray.pick_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((tray.HOST, first))
        s.listen()
        second = tray.pick_port()
    assert second != first


def test_server_lifecycle_and_single_instance(monkeypatch):
    """Справжній запуск сервера з трею: відповідає як Planuvalnyk, друга копія його знаходить, зупинка працює."""
    # не чіпати порт 8000, на якому може працювати справжній Planuvalnyk
    monkeypatch.setattr(tray, "PREFERRED_PORT", tray.FALLBACK_PORTS[-1])
    if tray.port_free(tray.PREFERRED_PORT) is False:
        pytest.skip("тестовий порт зайнятий")
    assert tray.start_server() is True
    try:
        assert tray.is_our_server(tray._port)
        assert tray.running_instance_port() == tray._port
        assert tray.SERVER_FILE.exists()
    finally:
        tray.stop_server()
    assert tray.port_free(tray._port)


def test_foreign_server_is_not_ours():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((tray.HOST, 0))
        s.listen()
        assert tray.is_our_server(s.getsockname()[1]) is False


def test_autostart_command_dev_mode():
    cmd = tray.autostart_command()
    assert cmd.endswith("--tray") and "tray.py" in cmd


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="лише Windows")
def test_autostart_toggle_registry(monkeypatch):
    # тимчасове ім'я, щоб не зачепити справжній запис автозапуску
    monkeypatch.setattr(tray, "APP_NAME", f"Planuvalnyk_test_{uuid.uuid4().hex[:8]}")
    try:
        tray.set_autostart(True)
        assert tray.autostart_enabled() is True
    finally:
        tray.set_autostart(False)
    assert tray.autostart_enabled() is False


def test_icon_image():
    img = tray.make_icon_image()
    assert img.mode == "RGBA" and img.size[0] >= 16


def test_tray_menu_builds():
    icon = tray.build_icon()
    labels = [str(i.text) for i in icon.menu.items if i.text]
    assert any("Відкрити" in t for t in labels)
    for need in ("Відкрити в браузері", "Відкривати окремим вікном", "Запускати з Windows", "Вийти"):
        assert need in labels


@pytest.fixture
def opened(monkeypatch):
    """Перехоплює відкриття браузера/вікна, нічого не запускаючи насправді."""
    calls = []
    monkeypatch.setattr(tray.webbrowser, "open", lambda u: calls.append(("browser", u)))
    monkeypatch.setattr(tray, "app_browser", lambda: r"C:\fake\msedge.exe")
    monkeypatch.setattr(tray.subprocess, "Popen", lambda args, **kw: calls.append(("app", args)))
    yield calls
    tray.SETTINGS_FILE.unlink(missing_ok=True)


def test_open_mode_default_is_app_window(opened):
    tray.SETTINGS_FILE.unlink(missing_ok=True)
    assert tray.app_window_mode() is True
    tray.open_window("http://127.0.0.1:1/")
    kind, args = opened[-1]
    assert kind == "app" and "--app=http://127.0.0.1:1/" in args


def test_open_mode_browser_is_saved_and_used(opened):
    tray.set_app_window_mode(False)
    assert tray.app_window_mode() is False
    assert '"browser"' in tray.SETTINGS_FILE.read_text(encoding="utf-8")
    tray.open_window("http://127.0.0.1:2/")
    assert opened[-1] == ("browser", "http://127.0.0.1:2/")
    tray.set_app_window_mode(True)
    assert tray.app_window_mode() is True


def test_open_in_browser_menu_always_uses_browser(opened):
    tray.set_app_window_mode(True)
    tray.open_in_browser("http://127.0.0.1:3/")
    assert opened[-1] == ("browser", "http://127.0.0.1:3/")


def test_broken_settings_file_falls_back_to_window(opened):
    tray.SETTINGS_FILE.write_text("{не json", encoding="utf-8")
    assert tray.app_window_mode() is True


def test_restore_menu_with_backups(monkeypatch):
    """Меню «Відновити з копії», коли копії є: pystray не має відкидати дії (падіння 2.2.2–2.2.3)."""
    import pystray
    import backup
    names = ["planuvalnyk_2026-12-15_095407.zip", "planuvalnyk_2026-12-14_080000.zip"]
    monkeypatch.setattr(backup, "list_backups", lambda: [{"name": n} for n in names])
    restored = []
    monkeypatch.setattr(backup, "restore_backup", lambda n: restored.append(n))
    monkeypatch.setattr(tray, "notify", lambda text: None)
    items = tray._restore_items()
    assert [i.text for i in items] == ["2026-12-15 095407", "2026-12-14 080000"]
    menu = pystray.Menu(*items)
    assert len(list(menu.items)) == 2          # саме тут падало: _assert_action
    items[0](None)                             # клік по першому пункту
    assert restored == [names[0]]
