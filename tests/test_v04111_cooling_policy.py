from __future__ import annotations

import json

from app.services.compatibility import check
from app.services.proposals import SYSTEM_PROMPT, _repair_cpu_cooling


def _row(code: str, role: str, designation: str, technical: dict, price: float = 0) -> dict:
    return {
        "code": code,
        "role": role,
        "designation": designation,
        "category": role,
        "article_type": "hardware",
        "technical_json": json.dumps(technical),
        "sale_price_ttc": price,
        "stock_shop": 1,
        "stock_central": 0,
    }


def _role(row: dict) -> str:
    return row["role"]


def test_missing_thermal_capacity_is_not_a_warning_or_error():
    lines = [
        _row("CPU", "cpu", "Ryzen 5 5500", {"socket": "AM4", "tdp_w": 65, "cooler_included": False}),
        _row("COOLER", "cooler", "Arctic Freezer 36-S", {"supported_sockets": ["AM4"]}),
    ]

    issues = check(lines, _role)

    assert not any(issue["rule"] == "cooler_capacity" for issue in issues)


def test_explicit_insufficient_thermal_capacity_remains_blocking():
    lines = [
        _row("CPU", "cpu", "CPU 105 W", {"socket": "AM5", "tdp_w": 105, "cooler_included": False}),
        _row("COOLER", "cooler", "Ventirad limité", {"supported_sockets": ["AM5"], "max_tdp_w": 65}),
    ]

    issues = check(lines, _role)

    assert any(issue["rule"] == "cooler_capacity" and issue["severity"] == "error" for issue in issues)


def test_cooling_repair_prefers_documented_physical_compatibility_before_price():
    cpu = _row("CPU", "cpu", "Ryzen 5 5500", {"socket": "AM4", "tdp_w": 65, "cooler_included": False})
    uncertain = _row("CHEAP", "cooler", "Ventirad sans socket documenté", {}, 20)
    verified = _row("VERIFIED", "cooler", "Ventirad AM4", {"supported_sockets": ["AM4"]}, 30)
    selection = {"title": "Test", "summary": "", "arguments": [], "lines": [{"code": "CPU", "quantity": 1}]}
    compatibility = check([cpu], _role)

    repaired = _repair_cpu_cooling(selection, [cpu], [cpu, uncertain, verified], compatibility)

    assert repaired is not None
    assert repaired["lines"][-1]["code"] == "VERIFIED"


def test_qwen_policy_uses_physical_fit_and_never_invents_thermal_power():
    prompt = SYSTEM_PROMPT.lower()

    assert "socket et l'encombrement" in prompt
    assert "silence recherché et le budget" in prompt
    assert "sans inventer de puissance de dissipation" in prompt