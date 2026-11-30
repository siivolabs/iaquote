from __future__ import annotations

import json

from app.db import connect
from app.services.compatibility import cooling_kind
from app.services.proposals import _candidate_rows, _role


def _insert(con, code, designation, category, tech=None, manual=None):
    con.execute(
        """INSERT INTO products(
               code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,
               stock_shop,stock_central,commercial_status,technical_json,manual_technical_json,
               knowledge_text,active,created_at,updated_at
           ) VALUES(?,?,?,'hardware','Test',199,100,2,10,'active',?,?, '',1,'now','now')""",
        (code, designation, category, json.dumps(tech or {}), json.dumps(manual or {})),
    )


def test_primary_identity_wins_over_enriched_cooling_terms(app):
    con = connect(app.config["DATABASE_PATH"])
    products = [
        ("CPU-5500", "AMD Ryzen 5 5500 (3.6 GHz / 4.2 GHz)", "Processeurs", {"fan": "Wraith Stealth", "cooler_included": True}, "cpu"),
        ("CPU-3200G", "AMD Ryzen 3 3200G Wraith Stealth Edition", "Processeurs", {"fan": "Wraith Stealth"}, "cpu"),
        ("CPU-I5", "Intel Core i5-12400F", "Processeurs", {"cooling": {"fan": "included"}}, "cpu"),
        ("GPU-3050-FAN", "Gainward GeForce RTX 3050 Pegasus 6G", "Carte graphique", {"fans": 1}, "gpu"),
        ("FAN-P12", "Arctic P12 Silent 120 mm", "Ventilateur boîtier", {"diameter_mm": 120}, "case_fan"),
        ("COOLER-F36", "Arctic Freezer 36 CPU Cooler", "Refroidissement CPU", {"supported_sockets": ["AM4", "AM5"]}, "cooler"),
    ]
    for code, designation, category, tech, _ in products:
        _insert(con, code, designation, category, tech)
    con.commit()

    for code, _, _, _, expected in products:
        row = dict(con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone())
        assert _role(row) == expected

    # Reproduce the V0.4.5 trigger: technical inference alone sees the bundled
    # Wraith fan, but it is no longer allowed to replace the primary identity.
    ryzen = dict(con.execute("SELECT * FROM products WHERE code='CPU-5500'").fetchone())
    assert cooling_kind(ryzen) == "case_fan"
    assert _role(ryzen) == "cpu"
    con.close()


def test_gaming_amd_pool_contains_real_cpu_and_keeps_tier_filter(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert(con, "CPU-5500", "AMD Ryzen 5 5500", "Processeurs", {"fan": "Wraith Stealth"})
    _insert(con, "CPU-3200G", "AMD Ryzen 3 3200G Wraith Stealth Edition", "Processeurs", {"fan": "Wraith Stealth"})
    con.commit()

    candidates = _candidate_rows(
        con,
        "PC pour Fortnite et Roblox, joueur de 12 ans, jeu en 1080p",
        1200,
        "CPU AMD obligatoire",
        10,
        80,
    )
    codes = {row["code"] for row in candidates}
    assert "CPU-5500" in codes
    assert "CPU-3200G" not in codes
    assert any(_role(row) == "cpu" for row in candidates)
    con.close()


def test_manual_primary_role_override_is_safe_and_schema_free(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert(
        con,
        "AMBIGUOUS-1",
        "Référence atelier spéciale",
        "Divers",
        {"fan": "120 mm"},
        {"primary_role": "cpu"},
    )
    _insert(
        con,
        "AMBIGUOUS-2",
        "Référence atelier spéciale 2",
        "Divers",
        {"fan": "120 mm"},
        {"primary_role": "not-a-real-role"},
    )
    con.commit()
    good = dict(con.execute("SELECT * FROM products WHERE code='AMBIGUOUS-1'").fetchone())
    unsafe = dict(con.execute("SELECT * FROM products WHERE code='AMBIGUOUS-2'").fetchone())
    assert _role(good) == "cpu"
    assert _role(unsafe) == "case_fan"
    con.close()