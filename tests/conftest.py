from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from assistant.app import create_app


@pytest.fixture
def app_factory(tmp_path):
    counter = {"n": 0}

    def factory(*, provider=None, config=None, database=None):
        counter["n"] += 1
        base = {
            "TESTING": True,
            "DATABASE": database or str(tmp_path / f"test-{counter['n']}.db"),
            "AI_API_KEY": "",
            "AI_BASE_URL": "http://127.0.0.1:9/v1",
            "AI_MODEL": "fake-model",
            "AI_DEMO_MODE": False,
        }
        if config:
            base.update(config)
        return create_app(base, provider=provider)

    return factory


@pytest.fixture
def client(app_factory):
    return app_factory().test_client()
