from __future__ import annotations

import json

from app.db import connect
from app.services.compatibility import estimate_power
from app.services.proposals import (
    _candidate_rows,
    _role,
    _validate_selection,
    create_quote,
    generate_proposal,
    get_proposal,
)


BASE_COMMON = ["RAM-32", "SSD-1T", "GPU-4060", "PSU-650", "CASE-M", "BUILD"]
AMD_CODES = ["CPU-AMD", "MB-AM5", *BASE_COMMON]
INTEL_CODES = ["CPU-INTEL", "MB-INTEL", *BASE_COMMON]


def _answer(codes, title="PC gaming validé"):
    return {
        "title": title,
        "summary": "Configuration complète, cohérente et disponible.",
        "arguments": [
            "Plateforme adaptée à l'usage gaming.",
            "Stockage NVMe et budget contrôlés.",
            "Puissance électrique dimensionnée selon la configuration.",
        ],
        "lines": [{"code": code, "quantity": 1} for code in codes],
    }


def _insert_product(con, code, designation, category, brand, price, tech):
    con.execute(
        """INSERT INTO products(
               code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,
               stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at
           ) VALUES(?,?,?,'hardware',?,?,?,2,10,'active',?,1,'now','now')""",
        (code, designation, category, brand, price, price / 2, json.dumps(tech)),
    )


def test_intel_variant_overrides_amd_source_constraint_and_changes_platform(monkeypatch, app):
    con = connect(app.config["DATABASE_PATH"])
    quote_id, _ = create_quote(con, "Client", "PC gaming", 1200, "processeur AMD")

    replies = iter([_answer(AMD_CODES, "AMD source"), _answer(INTEL_CODES, "Intel alternative")])
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: next(replies))
    source_id, _ = generate_proposal(
        con, app.config, quote_id, "PC gaming", 1200, "processeur AMD"
    )
    variant_id, meta = generate_proposal(
        con,
        app.config,
        quote_id,
        "PC gaming",
        1200,
        "processeur AMD ; variante : processeur Intel",
        variant="intel",
        parent_id=source_id,
    )
    con.commit()

    _, proposal, lines = get_proposal(con, variant_id)
    codes = {line["product_code"] for line in lines}
    assert proposal["parent_id"] == source_id
    assert proposal["variant_type"] == "intel"
    assert {"CPU-INTEL", "MB-INTEL"} <= codes
    assert "CPU-AMD" not in codes and "MB-AM5" not in codes
    assert meta["attempts"] == 1
    con.close()


def test_identical_variant_is_rejected_before_persistence(app):
    con = connect(app.config["DATABASE_PATH"])
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    parent = []
    for code in AMD_CODES:
        row = dict(con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone())
        row["product_code"] = code
        row["quantity"] = 1
        parent.append(row)

    errors, _, _ = _validate_selection(
        con,
        _answer(AMD_CODES),
        candidates,
        "PC gaming",
        1200,
        "processeur AMD",
        variant="economic",
        parent=parent,
    )
    assert any("Variante identique" in error for error in errors)
    con.close()


def test_identical_variant_is_saved_but_explicitly_invalid(monkeypatch, app):
    con = connect(app.config["DATABASE_PATH"])
    quote_id, _ = create_quote(con, "Client", "PC gaming", 1200, "processeur AMD")
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: _answer(AMD_CODES))
    source_id, _ = generate_proposal(
        con, app.config, quote_id, "PC gaming", 1200, "processeur AMD"
    )
    con.commit()

    variant_id, meta = generate_proposal(
        con,
        app.config,
        quote_id,
        "PC gaming",
        1200,
        "processeur AMD ; variante plus économique",
        variant="economic",
        parent_id=source_id,
    )
    con.commit()
    variant = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (variant_id,)).fetchone()
    assert variant["compatibility_status"] == "error"
    assert variant["ai_status"] == "incomplete"
    assert any("Variante identique" in error for error in meta["validation_errors"])
    assert con.execute("SELECT COUNT(*) FROM proposals_v4").fetchone()[0] == 2
    con.close()


def test_gaming_preselection_removes_entry_tier_platform_and_sata(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_product(con, "CPU-R3", "AMD Ryzen 3 3200G", "Processeurs", "AMD", 75, {"socket": "AM4"})
    _insert_product(con, "MB-A520", "ASRock A520M-HVS", "Carte mère", "ASRock", 63, {"socket": "AM4", "memory_type": "DDR4"})
    _insert_product(con, "SSD-SATA", "Kingston A400 SSD SATA 240 Go", "Stockage", "Kingston", 35, {"interface": "SATA"})
    con.commit()

    rows = _candidate_rows(con, "PC gaming Fortnite", 1200, "processeur AMD", 10, 60)
    codes = {row["code"] for row in rows}
    assert "CPU-R3" not in codes
    assert "MB-A520" not in codes
    assert "SSD-SATA" not in codes
    assert {"CPU-AMD", "MB-AM5", "SSD-1T"} <= codes
    con.close()


def test_nvme_exception_remains_possible_when_explicitly_requested(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_product(con, "SSD-SATA", "Kingston A400 SSD SATA 240 Go", "Stockage", "Kingston", 35, {"interface": "SATA"})
    con.commit()
    rows = _candidate_rows(
        con,
        "Remplacement du disque d'un PC",
        150,
        "le client demande explicitement un SSD SATA",
        10,
        60,
    )
    assert "SSD-SATA" in {row["code"] for row in rows}
    con.close()


def test_power_sizing_accepts_500w_and_rejects_unjustified_650w(app):
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE products SET technical_json=? WHERE code='CPU-AMD'", (json.dumps({"socket": "AM5", "tdp_w": 65}),))
    con.execute("UPDATE products SET technical_json=? WHERE code='GPU-4060'", (json.dumps({"length_mm": 240, "tgp_w": 130, "recommended_psu_w": 550}),))
    _insert_product(con, "PSU-500", "be quiet! Alimentation 500 W 80 Plus", "Alimentation", "be quiet!", 59, {"wattage": 500, "efficiency": "80 Plus"})
    con.commit()
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]

    chosen_rows = [dict(con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone()) for code in AMD_CODES]
    power = estimate_power(chosen_rows, _role)
    assert power["estimated_draw_w"] == 245
    assert power["peak_with_headroom_w"] == 318.5
    assert power["required_psu_w"] == 450

    errors, _, _ = _validate_selection(
        con, _answer(AMD_CODES), candidates, "PC gaming", 1200, "processeur AMD"
    )
    assert any("surdimensionnée" in error and "500 W suffisent" in error for error in errors)

    codes_500 = ["PSU-500" if code == "PSU-650" else code for code in AMD_CODES]
    errors, _, compatibility = _validate_selection(
        con, _answer(codes_500), candidates, "PC gaming", 1200, "processeur AMD"
    )
    assert not errors
    assert not any(issue["severity"] == "error" for issue in compatibility)
    assert any(issue["rule"] == "psu_manufacturer" for issue in compatibility)
    con.close()
