from __future__ import annotations

import json
from functools import wraps


def diagnostic(identifier: str, expected: str, component: str):
    """Attach stable, UI-facing metadata to a unittest method."""
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            return function(*args, **kwargs)
        wrapped.diagnostic_meta = {
            "id": identifier,
            "expected": expected,
            "component": component,
        }
        return wrapped
    return decorate


def row(designation: str, category: str, technical: dict | None = None, **extra) -> dict:
    value = {
        "designation": designation,
        "category": category,
        "technical_json": json.dumps(technical or {}, ensure_ascii=False),
        "manual_technical_json": "{}",
    }
    value.update(extra)
    return value


def roles(rows: list[dict]) -> dict[int, str]:
    return {id(item): str(item.get("role") or "") for item in rows}
