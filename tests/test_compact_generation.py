from __future__ import annotations

import json

from app.db import connect
from app.services.ollama import generate_json
from app.services.proposals import (
    _prompt,
    _validate_selection,
    create_quote,
    generate_proposal,
)


COMPLETE_AMD = ["CPU-AMD", "MB-AM5", "RAM-32", "SSD-1T", "GPU-4060", "PSU-650", "CASE-M", "BUILD"]


def _answer(arguments=None):
    return {
        "title": "PC gaming AMD équilibré",
        "summary": "Configuration cohérente pour Fortnite et Roblox.",
        "arguments": arguments or [
            "Le budget supplémentaire apporte une carte graphique mieux adaptée à Fortnite.",
            "Le processeur AMD répond à la contrainte.",
            "Les composants sont disponibles et compatibles.",
        ],
        "lines": [{"code": code, "quantity": 1} for code in COMPLETE_AMD],
    }


def test_prompt_keeps_only_decision_data_and_stays_bounded():
    candidates = []
    for index in range(60):
        candidates.append({
            "code": f"CPU-{index:03d}",
            "designation": f"AMD Ryzen {index} " + "D" * 400,
            "category": "Processeurs",
            "article_type": "hardware",
            "brand": "AMD",
            "sale_price_ttc": 100 + index,
            "stock_shop": 1,
            "stock_central": 5,
            "technical_json": json.dumps({
                "socket": "AM5",
                "cores": 6,
                "marketing_description": "TECHNICAL_BULK_SHOULD_NOT_LEAK_" + "X" * 5000,
            }),
            "manual_technical_json": "{}",
            "knowledge_text": "NOTE_METIER " + "K" * 5000,
        })

    prompt = _prompt("PC Fortnite Roblox", 1200, "processeur AMD", candidates)
    payload = json.loads(prompt)

    assert len(prompt) < 40000
    assert "TECHNICAL_BULK_SHOULD_NOT_LEAK" not in prompt
    assert len(payload["catalogue_compact"]) == 60
    assert payload["demande"]["budget_cible_ttc"] == 1200
    assert payload["demande"]["plafond_commercial_ttc"] is None
    assert payload["demande"]["budget_est_un_objectif_non_bloquant"] is True
    assert "gpu" in payload["demande"]["fonctions_indispensables"]
    assert payload["demande"]["priorites_usage"] == [
        "Fortnite/Unreal Engine : impact GPU prioritaire",
        "Roblox : équilibre CPU et fluidité",
    ]


def test_correction_prompt_preserves_valid_choices_and_targets_errors():
    candidate = {
        "code": "CPU-AMD", "designation": "AMD Ryzen 5", "category": "Processeur",
        "article_type": "hardware", "brand": "AMD", "sale_price_ttc": 200,
        "stock_shop": 1, "stock_central": 0, "technical_json": '{"socket":"AM5"}',
        "manual_technical_json": "{}", "knowledge_text": "",
    }
    previous = _answer()
    prompt = json.loads(_prompt(
        "PC gaming", 1200, "AMD", [candidate], errors=["Alimentation manquante"], previous=previous,
    ))
    correction = prompt["correction_ciblee"]
    assert correction["selection_precedente"] == previous["lines"]
    assert "remplace seulement" in correction["instruction"]


def test_budget_overrun_is_a_visible_non_blocking_warning(app):
    con = connect(app.config["DATABASE_PATH"])
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    justified = _answer()
    errors, chosen, _ = _validate_selection(con, justified, candidates, "PC gaming", 950, "AMD", 150)
    assert not errors
    assert sum(float(row["sale_price_ttc"]) for row in chosen) == 1062

    unjustified = _answer(["Choix performant.", "Plateforme cohérente.", "Stock disponible."])
    errors, _, compatibility = _validate_selection(con, unjustified, candidates, "PC gaming", 950, "AMD", 150)
    assert not errors
    assert any(issue["rule"] == "budget_target_exceeded" for issue in compatibility)
    con.close()


def test_generation_returns_native_ollama_telemetry(monkeypatch, app):
    answer = _answer()
    answer["_ollama_meta"] = {"prompt_tokens": 2345, "completion_tokens": 321, "duration_ms": 1200}
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: answer)
    con = connect(app.config["DATABASE_PATH"])
    quote_id, _ = create_quote(con, "Client", "PC Fortnite Roblox", 1200, "AMD")
    _, result = generate_proposal(con, app.config, quote_id, "PC Fortnite Roblox", 1200, "AMD")
    assert result["prompt_tokens"] == 2345
    assert result["completion_tokens"] == 321
    assert result["model_calls"] == 1
    assert 0 < result["prompt_chars"] < 15000
    con.close()


def test_ollama_adapter_exposes_response_counters(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "message": {"content": '{"title":"x","lines":[]}'},
                "prompt_eval_count": 123,
                "eval_count": 45,
                "done_reason": "stop",
            }

    monkeypatch.setattr("app.services.ollama.requests.post", lambda *args, **kwargs: Response())
    result = generate_json({
        "OLLAMA_BASE_URL": "http://ollama", "OLLAMA_MODEL": "qwen3:32b", "OLLAMA_TIMEOUT_SECONDS": 1,
    }, "system", "prompt")
    assert result["_ollama_meta"]["prompt_tokens"] == 123
    assert result["_ollama_meta"]["completion_tokens"] == 45
    assert result["_ollama_meta"]["done_reason"] == "stop"