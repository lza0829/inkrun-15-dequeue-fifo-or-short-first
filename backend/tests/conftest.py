"""每个测试用独立临时库，跑完即弃。"""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def fresh_db():
    tmp = tempfile.TemporaryDirectory()
    db_path = Path(tmp.name) / "inkrun_test.db"
    os.environ["INKRUN_DB"] = str(db_path)
    for mod in ("app.config", "app.db", "app.seed", "app.services.spool"):
        sys.modules.pop(mod, None)
    config = importlib.import_module("app.config")
    importlib.import_module("app.db")
    seed = importlib.import_module("app.seed")
    spool = importlib.import_module("app.services.spool")
    seed.seed_if_empty()
    yield spool
    sys.modules.pop("app.services.spool", None)
    tmp.cleanup()
