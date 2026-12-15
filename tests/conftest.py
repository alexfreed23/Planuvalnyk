# -*- coding: utf-8 -*-
"""Тести працюють лише з тимчасовою папкою даних — справжня база в %APPDATA%\\Planuvalnyk не зачіпається."""
import os
import sys
import tempfile
from pathlib import Path

import shutil as _shutil  # noqa: E402

# залишки попередніх запусків (на Windows журнал інколи ще зайнятий у момент прибирання)
for _old in Path(tempfile.gettempdir()).glob("planuvalnyk_test_*"):
    _shutil.rmtree(_old, ignore_errors=True)

_TMP = tempfile.mkdtemp(prefix="planuvalnyk_test_")
os.environ["PLANUVALNYK_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


def pytest_unconfigure(config):
    import logging
    import shutil
    # на Windows відкриті файли журналів не дають видалити папку — спершу закриваємо їх
    for name in (None, "planuvalnyk", "tray"):
        lg = logging.getLogger(name)
        for h in list(lg.handlers):
            h.close()
            lg.removeHandler(h)
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def data_dir():
    return Path(_TMP)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    import main
    assert str(main.DB_PATH).startswith(_TMP), "тести мають працювати на тимчасовій базі"
    with TestClient(main.app) as c:
        yield c
