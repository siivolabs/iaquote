from __future__ import annotations

import json
import re
import unicodedata


def normalize_key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _json(value) -> dict:
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, ValueError):
        return {}


def effective_technical(row) -> dict:
    keys = set(row.keys())
    base = _json(row["technical_json"] if "technical_json" in keys else {})
    manual = _json(row["manual_technical_json"] if "manual_technical_json" in keys else {})
    result = dict(base)
    result.update({k: v for k, v in manual.items() if v not in (None, "")})
    return result
