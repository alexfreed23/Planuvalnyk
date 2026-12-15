# -*- coding: utf-8 -*-
"""
Нагадування з трею про задачі з датою: на сьогодні й прострочені.

Трей раз на хвилину питає сервер (/api/items/due-today). Про кожну задачу нагадуємо один раз
на день (і знову наступного дня, якщо її досі не виконано). Що вже показано сьогодні —
у settings.json («reminded»), тож перезапуск програми не повторює те саме сповіщення.
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional, Tuple

MAX_TITLES = 3
MAX_TITLE_LEN = 40


def pick_new(items: List[dict], reminded: Optional[dict], today: Optional[str] = None) -> Tuple[List[dict], dict]:
    """Задачі, про які ще не нагадували сьогодні, і новий стан «reminded»."""
    today = today or date.today().isoformat()
    shown = set((reminded or {}).get("ids") or []) if (reminded or {}).get("date") == today else set()
    new = [i for i in items if i.get("id") and i["id"] not in shown]
    shown |= {i["id"] for i in new}
    # зберігаємо лише ті, що досі в списку (виконані/видалені не накопичуються)
    alive = {i["id"] for i in items if i.get("id")}
    return new, {"date": today, "ids": sorted(shown & alive)}


def _short(t: str) -> str:
    t = (t or "").strip() or "(без назви)"
    return t if len(t) <= MAX_TITLE_LEN else t[:MAX_TITLE_LEN - 1] + "…"


def _tasks_word(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "задача"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "задачі"
    return "задач"


def message(new: List[dict]) -> str:
    """Текст сповіщення Windows (коротко: заголовок сповіщення — назва програми)."""
    overdue = [i for i in new if i.get("urgency") == "overdue"]
    today = [i for i in new if i.get("urgency") != "overdue"]
    parts = []
    if today:
        parts.append(f"На сьогодні {len(today)} {_tasks_word(len(today))}")
    if overdue:
        parts.append(f"прострочено {len(overdue)}" if today else f"Прострочено {len(overdue)} {_tasks_word(len(overdue))}")
    head = ", ".join(parts) + ":"
    ordered = overdue + today
    lines = [f"• {_short(i.get('title'))}" for i in ordered[:MAX_TITLES]]
    if len(ordered) > MAX_TITLES:
        lines.append(f"…і ще {len(ordered) - MAX_TITLES}")
    return "\n".join([head, *lines])


def menu_label(count: int) -> str:
    return f"Задачі на сьогодні: {count}" if count else "На сьогодні задач немає"
