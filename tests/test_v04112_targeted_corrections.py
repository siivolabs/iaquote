from __future__ import annotations

import json

from app.db import connect
from app.services.normalization import normalized_technical
from app.services.proposals import (
    _gaming_ram_error,
    _preserve_unaffected_roles,
    _role,
    create_quote,
    generate_proposal,
    get_proposal,
)

COMPLETE_AMD = ["CPU-AMD", "MB-AM5", "RAM-32", "SSD-1T", "GPU-4060", "PSU-650", "CASE-M", "BUILD"]


def answer(codes: list[str]) -> dict:
    return {
        "title": "PC gaming AMD équilibré",
        "summary": "Configuration complète pour jouer en 1080p.",
        "arguments": [
            "Processeur AMD demandé et plateforme évolutive.",
            "Carte graphique adaptée à Fortnite et Roblox.",
            "Budget et disponibilité contrôlés.",
        ],
        "lines": [{"code": code, "quantity": 1} for code in codes],
    }


def _product(code: str, designation: str, category: str, technical: dict | None = None) -> dict:
    return {
        "code": code,
        "designation": designation,
        "category": category,
        "article_type": "hardware",
        "technical_json": json.dumps(technical or {}, ensure_ascii=False),
        "manual_technical_json": "{}",
        "sale_price_ttc": 50,
        "stock_shop": 1,
        "stock_central": 0,
    }


def test_micro_sd_with_generic_memory_category_is_storage():
    card = _product(
        "MICROSD",
        "Kingston Canvas Select Plus 128 Go microSDXC",
        "Mémoire",
        {"Capacité": "128 Go"},
    )

    assert _role(card) == "storage"


def test_gt120_height_is_extracted_from_compound_dimensions_value():
    cooler = _product(
        "GT120",
        "Fox Spirit Cold Snap GT120",
        "Ventilateur processeur",
        {"Dimensions": "Hauteur (ventilateur inclus) 150                            mm"},
    )

    assert normalized_technical(cooler)["cooler_height_mm"] == 150.0


def test_gaming_ram_floor_accepts_sixteen_gb_or_two_eight_gb_modules():
    eight = _product("RAM-8", "Kingston DDR4 8 Go", "Mémoire PC", {"Capacité": "8 Go"})
    sixteen = _product("RAM-16", "Kingsman DDR4 16 Go", "Mémoire PC", {"Capacité": "16 Go"})

    assert "16 Go minimum" in (_gaming_ram_error([{**eight, "quantity": 1}]) or "")
    assert _gaming_ram_error([{**eight, "quantity": 2}]) is None
    assert _gaming_ram_error([{**sixteen, "quantity": 1}]) is None


def test_targeted_merge_keeps_unrelated_ram_when_only_psu_may_change():
    ram_16 = _product("RAM-16", "DDR4 16 Go", "Mémoire PC")
    ram_8 = _product("RAM-8", "DDR4 8 Go", "Mémoire PC")
    psu_350 = _product("PSU-350", "Alimentation 350 W", "Alimentation")
    psu_650 = _product("PSU-650", "Alimentation 650 W", "Alimentation")
    candidates = [ram_16, ram_8, psu_350, psu_650]
    previous = {"title": "A", "summary": "", "arguments": [], "lines": [
        {"code": "RAM-16", "quantity": 1}, {"code": "PSU-350", "quantity": 1},
    ]}
    proposed = {"title": "B", "summary": "", "arguments": [], "lines": [
        {"code": "RAM-8", "quantity": 1}, {"code": "PSU-650", "quantity": 1},
    ]}

    merged = _preserve_unaffected_roles(previous, proposed, candidates, {"psu"})

    assert [line["code"] for line in merged["lines"]] == ["RAM-16", "PSU-650"]


def test_generation_locks_unrelated_components_and_traces_each_attempt(monkeypatch, app):
    con = connect(app.config["DATABASE_PATH"])
    con.execute(
        """INSERT INTO products(code,designation,category,article_type,brand,sale_price_ttc,
               purchase_price_ht,stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at)
           VALUES('RAM-8','Kingston DDR5 8 Go','Mémoire RAM','hardware','Kingston',49,28,2,10,
                  'active',?,1,'now','now')""",
        (json.dumps({"memory_type": "DDR5", "capacity_gb": 8}),),
    )
    con.execute(
        """INSERT INTO products(code,designation,category,article_type,brand,sale_price_ttc,
               purchase_price_ht,stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at)
           VALUES('PSU-350','Textorm Alimentation 350 W','Alimentation','hardware','Textorm',39,20,2,10,
                  'active',?,1,'now','now')""",
        (json.dumps({"wattage": 350}),),
    )
    con.commit()

    first = [code for code in COMPLETE_AMD if code != "PSU-650"] + ["PSU-350"]
    second = [code for code in COMPLETE_AMD if code not in {"RAM-32", "PSU-650"}] + ["RAM-8", "PSU-650"]
    replies = iter((answer(first), answer(second)))
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: next(replies))
    events: list[tuple[str, int, dict]] = []
    quote_id, _ = create_quote(con, "Client", "PC gaming Fortnite", 1200, "processeur AMD")

    proposal_id, meta = generate_proposal(
        con,
        app.config,
        quote_id,
        "PC gaming Fortnite",
        1200,
        "processeur AMD",
        progress=lambda stage, progress, detail: events.append((stage, progress, detail)),
    )
    con.commit()
    _, _, lines = get_proposal(con, proposal_id)
    con.close()

    selected_codes = {line["product_code"] for line in lines}
    assert meta["attempts"] == 2
    assert "RAM-32" in selected_codes
    assert "RAM-8" not in selected_codes
    assert "PSU-650" in selected_codes
    correction_trace = [detail for stage, _, detail in events if stage == "selection" and detail["attempt"] == 2][0]
    assert correction_trace["allowed_correction_roles"] == ["psu"]
    assert {item["code"] for item in correction_trace["model_selected_references"]} >= {"RAM-8", "PSU-650"}
    assert {item["code"] for item in correction_trace["selected_references"]} >= {"RAM-32", "PSU-650"}
