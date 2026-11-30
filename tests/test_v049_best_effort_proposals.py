from __future__ import annotations

import json

from app.db import connect
from app.services.proposals import create_quote, generate_proposal, get_proposal


BASE = ["CPU-AMD", "MB-AM5", "RAM-32", "SSD-1T", "GPU-4060", "PSU-650", "CASE-M", "BUILD"]


def answer(codes):
    return {
        "title": "Proposition best effort",
        "summary": "Résultat conservé pour arbitrage vendeur.",
        "arguments": [
            "Configuration techniquement prioritaire.",
            "Budget cible pris en compte sans plafond bloquant.",
            "Les alertes restantes sont présentées au vendeur.",
        ],
        "lines": [{"code": code, "quantity": 1} for code in codes],
    }


def test_unresolved_selection_is_saved_and_selected(monkeypatch, app):
    incomplete = [code for code in BASE if code != "PSU-650"]
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *a, **k: answer(incomplete))
    con = connect(app.config["DATABASE_PATH"])
    quote_id, _ = create_quote(con, "Client", "PC gaming", 1200, "AMD")

    proposal_id, meta = generate_proposal(con, app.config, quote_id, "PC gaming", 1200, "AMD")
    con.commit()
    proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (proposal_id,)).fetchone()
    issues = json.loads(proposal["compatibility_json"])

    assert proposal["compatibility_status"] == "error"
    assert proposal["ai_status"] == "incomplete"
    assert proposal["selected"] == 1
    assert any("psu" in error for error in meta["validation_errors"])
    assert any(issue["severity"] == "error" and "psu" in issue["message"] for issue in issues)
    con.close()


def test_last_usable_selection_survives_malformed_corrections(monkeypatch, app):
    calls = 0

    def fake(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return answer([code for code in BASE if code != "PSU-650"])
        return {"title": "réponse cassée", "arguments": [], "lines": []}

    monkeypatch.setattr("app.services.proposals.generate_json", fake)
    con = connect(app.config["DATABASE_PATH"])
    quote_id, _ = create_quote(con, "Client", "PC gaming", 1200, "AMD")

    proposal_id, meta = generate_proposal(con, app.config, quote_id, "PC gaming", 1200, "AMD")
    _, proposal, lines = get_proposal(con, proposal_id)

    assert calls == 3
    assert proposal["ai_status"] == "incomplete"
    assert {line["product_code"] for line in lines} == set(BASE) - {"PSU-650"}
    assert any("psu" in error for error in meta["validation_errors"])
    con.close()


def test_missing_cpu_cooler_is_repaired_from_catalogue(monkeypatch, app):
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *a, **k: answer(BASE))
    con = connect(app.config["DATABASE_PATH"])
    con.execute(
        "UPDATE products SET technical_json=? WHERE code='CPU-AMD'",
        (json.dumps({"socket": "AM5", "cooler_included": False, "tdp_w": 65}),),
    )
    con.execute(
        """INSERT INTO products(
            code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,
            stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,'active',?,1,'now','now')""",
        (
            "COOLER-AM5", "Arctic Freezer AM5", "Refroidissement CPU", "hardware", "Arctic",
            34.75, 20, 1, 10,
            json.dumps({"supported_sockets": ["AM4", "AM5"], "cooling_capacity_w": 150}),
        ),
    )
    con.commit()
    quote_id, _ = create_quote(con, "Client", "PC gaming", 1200, "AMD")

    proposal_id, meta = generate_proposal(con, app.config, quote_id, "PC gaming", 1200, "AMD")
    _, proposal, lines = get_proposal(con, proposal_id)

    assert "COOLER-AM5" in {line["product_code"] for line in lines}
    assert not any("Refroidissement CPU indispensable manquant" in error for error in meta["validation_errors"])
    assert proposal["compatibility_status"] in {"ok", "corrected", "warning"}
    con.close()


def test_missing_checked_service_no_longer_hides_the_quote(monkeypatch, app):
    hardware = [code for code in BASE if code != "BUILD"]
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *a, **k: answer(hardware))
    con = connect(app.config["DATABASE_PATH"])
    con.execute("DELETE FROM products WHERE code='BUILD'")
    con.commit()
    service_options = {"assembly": True, "bios_update": False, "os_install": False, "os_license": False}
    quote_id, _ = create_quote(con, "Client", "PC gaming monté", 1200, "AMD", service_options)

    proposal_id, meta = generate_proposal(
        con, app.config, quote_id, "PC gaming monté", 1200, "AMD", service_options=service_options,
    )
    _, proposal, _ = get_proposal(con, proposal_id)
    issues = json.loads(proposal["compatibility_json"])

    assert not meta["validation_errors"]
    assert proposal["compatibility_status"] == "warning"
    assert any(issue["rule"] == "service_unavailable_assembly" for issue in issues)
    con.close()
