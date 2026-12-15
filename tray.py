# -*- coding: utf-8 -*-
"""
Planuvalnyk — запуск у треї.

    pythonw tray.py          сервер + іконка в треї + вікно програми
    pythonw tray.py --tray   лише сервер і трей, без вікна (так запускається з автозапуску)

Друга копія не стартує: якщо Planuvalnyk уже працює, просто відкривається його вікно.
"""
import io
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from paths import (APP_ID, APP_NAME, APP_VERSION, CODE_DIR, DATA_DIR, FROZEN,
                   LOGS_DIR, RESOURCE_DIR, SERVER_FILE)

SETTINGS_FILE = DATA_DIR / "settings.json"

if not FROZEN:
    os.chdir(CODE_DIR)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(message)s",
    handlers=[logging.FileHandler(LOGS_DIR / "tray.log", encoding="utf-8")],
)
log = logging.getLogger("tray")


class _LogWriter(io.TextIOBase):
    """pythonw / віконна збірка не мають консолі — усе з stdout/stderr іде в журнал."""
    def __init__(self, level):
        self.level = level
        self._buf = ""

    def write(self, msg):
        if not msg:
            return 0
        self._buf += msg
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if line.strip():
                log.log(self.level, "[std] %s", line)
        return len(msg)

    def flush(self):
        pass

    def isatty(self):
        return False


HOST = "127.0.0.1"
PREFERRED_PORT = 8000
# сталі запасні порти: тема й налаштування в браузері прив'язані до адреси й не губляться
FALLBACK_PORTS = tuple(range(51800, 51810))
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

_server = None
_server_thread = None
_server_error = None
_port = PREFERRED_PORT
_icon = None
_due = []                 # задачі на сьогодні й прострочені (останнє опитування сервера)
REMIND_EVERY_S = 60
REMIND_FIRST_S = 20


def url() -> str:
    return f"http://{HOST}:{_port}"


# ── Одна копія ───────────────────────────────────────────────────────────────
def is_our_server(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8")).get("app") == APP_ID
    except Exception:
        return False


def running_instance_port():
    ports = []
    try:
        ports.append(int(json.loads(SERVER_FILE.read_text(encoding="utf-8"))["port"]))
    except Exception:
        pass
    ports += [PREFERRED_PORT, *FALLBACK_PORTS]
    for p in dict.fromkeys(ports):
        if not port_free(p) and is_our_server(p):
            return p
    return None


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((HOST, port))
            return True
        except OSError:
            return False


def pick_port() -> int:
    for p in (PREFERRED_PORT, *FALLBACK_PORTS):
        if port_free(p):
            return p
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


# ── Сервер ───────────────────────────────────────────────────────────────────
def _run_server():
    global _server, _server_error
    try:
        import uvicorn
        from main import app
        config = uvicorn.Config(app, host=HOST, port=_port, log_level="warning",
                                access_log=False, use_colors=False, log_config=None)
        _server = uvicorn.Server(config)
        _server.install_signal_handlers = lambda: None
        _server.run()
        log.info("Сервер зупинено.")
    except BaseException as e:      # SystemExit від uvicorn при зайнятому порту теж ловимо
        log.exception("СЕРВЕР ВПАВ")
        _server_error = f"{type(e).__name__}: {e}"


def start_server() -> bool:
    global _server_thread, _port, _server_error
    _server_error = None
    _port = pick_port()
    log.info("Запуск сервера на %s", url())
    _server_thread = threading.Thread(target=_run_server, daemon=True, name="uvicorn")
    _server_thread.start()
    for i in range(300):
        if not _server_thread.is_alive():
            log.error("Сервер не запустився: %s", _server_error or "(невідомо)")
            return False
        if is_our_server(_port):
            log.info("Сервер готовий за %.1f с.", i * 0.1)
            try:
                SERVER_FILE.write_text(json.dumps({"port": _port, "pid": os.getpid()}), encoding="utf-8")
            except OSError:
                pass
            return True
        time.sleep(0.1)
    log.warning("Сервер не відповів за 30 с.")
    return False


def stop_server():
    global _server
    if _server is not None:
        log.info("Зупинка сервера ...")
        _server.should_exit = True
        if _server_thread is not None:
            _server_thread.join(timeout=5)
        _server = None


# ── Вікно: окреме вікно Edge/Chrome без вкладок, інакше — звичайний браузер ──
def app_browser():
    cands = []
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                      os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")]
    for c in cands:
        if os.path.exists(c):
            return c
    return shutil.which("msedge") or shutil.which("chrome")


# ── Налаштування: як відкривати Planuvalnyk (окреме вікно чи вкладка браузера) ─────
def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(data: dict):
    try:
        SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        log.exception("Налаштування не збережено")


def app_window_mode(item=None) -> bool:
    """True — окреме вікно без вкладок (типово), False — звичайна вкладка браузера за замовчуванням."""
    return load_settings().get("open_mode", "window") != "browser"


def set_app_window_mode(enabled: bool):
    s = load_settings()
    s["open_mode"] = "window" if enabled else "browser"
    save_settings(s)


def open_in_browser(target_url=None):
    webbrowser.open(target_url or url())


def open_window(target_url=None):
    """Відкрити Planuvalnyk так, як обрано в налаштуваннях."""
    target_url = target_url or url()
    if not app_window_mode():
        open_in_browser(target_url)
        return
    exe = app_browser() if sys.platform.startswith("win") else None
    try:
        if exe:
            subprocess.Popen([exe, f"--app={target_url}", "--window-size=1280,860"], close_fds=True)
            return
    except Exception:
        log.exception("Не вдалося відкрити вікно програми")
    open_in_browser(target_url)


def open_data_folder():
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(DATA_DIR))  # noqa: S606
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(DATA_DIR)])
    except Exception:
        log.exception("Не вдалося відкрити теку даних")


def _backup_now(icon=None, item=None):
    import backup
    try:
        p = backup.make_backup(force=True)
        notify(f"Резервну копію створено: {p.name}" if p else "Немає бази для копіювання")
    except Exception:
        log.exception("Резервна копія не вдалася")
        notify("Не вдалося створити резервну копію — див. журнал")


def _restore_action(name: str):
    """Дія пункту меню. pystray приймає функції лише з 0–2 параметрами (icon, item) —
    ім'я копії передаємо через замикання, а не параметром за замовчуванням."""
    def act(icon, item):
        try:
            import backup
            backup.restore_backup(name)
            notify(f"Відновлено з копії {name}. Оновіть сторінку програми.")
        except Exception:
            log.exception("Відновлення не вдалося")
            notify("Не вдалося відновити — див. журнал")
    return act


def _restore_items():
    """Підменю «Відновити з копії»: 7 найновіших копій."""
    import pystray
    import backup
    items = []
    for b in backup.list_backups()[:7]:
        items.append(pystray.MenuItem(b["name"].split("_", 1)[1][:-4].replace("_", " "), _restore_action(b["name"])))
    return items or [pystray.MenuItem("Копій ще немає", None, enabled=False)]


# ── Нагадування про задачі з датою ───────────────────────────────────────────
def reminders_enabled(item=None) -> bool:
    return load_settings().get("reminders", True) is not False


def _on_reminders(icon, item):
    s = load_settings()
    s["reminders"] = not reminders_enabled()
    save_settings(s)


def fetch_due():
    with urllib.request.urlopen(f"{url()}/api/items/due-today", timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


def check_reminders():
    """Одне опитування: оновити лічильник у меню й показати сповіщення про нові задачі на сьогодні."""
    global _due
    import reminders
    try:
        items = fetch_due()
    except Exception:
        return None                       # сервер ще не готовий / перезапускається
    changed = len(items) != len(_due)
    _due = items
    if changed and _icon is not None:
        try:
            _icon.update_menu()
        except Exception:
            pass
    if not reminders_enabled():
        return []
    s = load_settings()
    new, state = reminders.pick_new(items, s.get("reminded"))
    if state != s.get("reminded"):
        s["reminded"] = state
        save_settings(s)
    if new:
        notify(reminders.message(new))
        log.info("Нагадування: %d задач", len(new))
    return new


def _reminder_loop(stop: threading.Event):
    if stop.wait(REMIND_FIRST_S):
        return
    while True:
        try:
            check_reminders()
        except Exception:
            log.exception("Нагадування не вдалося")
        if stop.wait(REMIND_EVERY_S):
            return


def _due_label(item=None) -> str:
    import reminders
    return reminders.menu_label(len(_due))


def notify(text: str):
    try:
        if _icon is not None:
            _icon.notify(text, APP_NAME)
    except Exception:
        log.exception("Сповіщення не показано")


# ── Автозапуск з Windows ─────────────────────────────────────────────────────
def autostart_command() -> str:
    if FROZEN:
        return f'"{sys.executable}" --tray'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable)
    return f'"{exe}" "{CODE_DIR / "tray.py"}" --tray'


def autostart_enabled(item=None) -> bool:
    if not sys.platform.startswith("win"):
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


# ── Трей ─────────────────────────────────────────────────────────────────────
def make_icon_image():
    from PIL import Image, ImageDraw
    ico = RESOURCE_DIR / "static" / "favicon.ico"
    if ico.exists():
        try:
            img = Image.open(ico)
            img.load()
            return img.convert("RGBA")
        except Exception:
            log.exception("favicon.ico не прочитано — малюю іконку")
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=14, fill=(124, 106, 247, 255))
    d.line([(18, 34), (28, 44), (48, 22)], fill="white", width=6, joint="curve")
    return img


def _on_open(icon, item):
    open_window()


def _on_browser(icon, item):
    open_in_browser()


def _on_window_mode(icon, item):
    set_app_window_mode(not app_window_mode())
    log.info("Відкривати окремим вікном: %s", app_window_mode())


def _on_data(icon, item):
    open_data_folder()


def _on_autostart(icon, item):
    try:
        set_autostart(not autostart_enabled())
        log.info("Автозапуск: %s", autostart_enabled())
    except OSError as e:
        notify(f"Автозапуск: {e}")


def _on_restart(icon, item):
    stop_server()
    if start_server():
        notify("Сервер перезапущено")
    else:
        notify("Не вдалося перезапустити сервер — див. журнал")


def _on_quit(icon, item):
    log.info("Вихід.")
    stop_server()
    try:
        SERVER_FILE.unlink()
    except OSError:
        pass
    icon.stop()


def build_icon():
    import pystray
    return pystray.Icon(
        APP_ID,
        icon=make_icon_image(),
        title=f"{APP_NAME} — завдання й нотатки",
        menu=pystray.Menu(
            pystray.MenuItem(f"Відкрити {APP_NAME}", _on_open, default=True),
            pystray.MenuItem(_due_label, _on_open),
            pystray.MenuItem("Відкрити в браузері", _on_browser),
            pystray.MenuItem("Відкрити теку даних", _on_data),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Зробити резервну копію", _backup_now),
            pystray.MenuItem("Відновити з копії", pystray.Menu(_restore_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Відкривати окремим вікном", _on_window_mode, checked=app_window_mode),
            pystray.MenuItem("Нагадувати про задачі з датою", _on_reminders, checked=reminders_enabled),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Запускати з Windows", _on_autostart,
                             checked=autostart_enabled, visible=sys.platform.startswith("win")),
            pystray.MenuItem("Перезапустити сервер", _on_restart),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Вийти", _on_quit),
        ),
    )


def main(argv=None):
    global _icon, _port
    argv = sys.argv[1:] if argv is None else argv
    silent = "--tray" in argv
    sys.stderr = _LogWriter(logging.ERROR)
    sys.stdout = _LogWriter(logging.INFO)
    log.info("=" * 44)
    log.info("%s %s, запуск (%s). Дані: %s", APP_NAME, APP_VERSION,
             "exe" if FROZEN else sys.executable, DATA_DIR)

    existing = running_instance_port()
    if existing:
        log.info("Уже працює на порту %s — відкриваю вікно й виходжу.", existing)
        if not silent:
            _port = existing
            open_window()
        return 0

    ok = start_server()
    if not ok:
        log.error("Сервер не запустився. Див. %s", LOGS_DIR)
    elif not silent:
        open_window()

    _icon = build_icon()
    stop = threading.Event()
    threading.Thread(target=_reminder_loop, args=(stop,), daemon=True, name="reminders").start()
    _icon.run()
    stop.set()
    log.info("Трей закрито.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log.exception("Критична помилка")
        raise
