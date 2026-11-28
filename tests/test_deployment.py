from __future__ import annotations

from pathlib import Path
import re

from app.config import Config


ROOT = Path(__file__).resolve().parents[1]


def test_historical_container_identity_is_locked():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    compose = (ROOT / "compose.yml").read_text(encoding="utf-8")

    assert re.search(r"(?m)^USER\s+10001:0\s*$", dockerfile)
    assert re.search(r'(?m)^\s+user:\s*["\']10001:0["\']\s*$', compose)
    assert "chown -R 10001:0 /app /data" in dockerfile
    assert "DATABASE_PATH=/data/devisia.sqlite" in dockerfile


def test_release_versions_are_synchronised():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    assert Config.VERSION == "0.4.1"
    assert 'version = "0.4.1"' in pyproject
    assert "ghcr.io/siivolabs/iaquote:0.4.1" in workflow