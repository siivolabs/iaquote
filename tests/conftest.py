from __future__ import annotations

import re
import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "test.sqlite"), "SECRET_KEY": "test", "OLLAMA_TIMEOUT_SECONDS": 0.01})
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client, path="/"):
    client.get(path)
    with client.session_transaction() as sess:
        return sess["csrf_token"]
