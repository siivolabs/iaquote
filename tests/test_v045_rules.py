from __future__ import annotations

import json

from app.db import connect
from app.services.compatibility import check, estimate_power, psu_wattage
from app.services.proposals import _candidate_rows, _role, _validate_selection


BASE_OFFICE = ["CPU-AMD", "MB-AM5", "RAM-32", "SSD-1T", "PSU-650", "CASE-M"]
BASE_GAMING = [*BASE_OFFICE, "GPU-4060"]


def _answer(codes, arguments=None):
    return {
        "title": "Configuration contrôlée",
        "summary": "Configuration issue du catalogue.",
        "arguments": arguments or [
            "Plateforme adaptée à l'usage demandé.",
            "Stockage et budget contrôlés.",
            "Composants disponibles en stock.",
        ],
        "lines": [{"code": code, "quantity": 1} for code in codes],
    }


def _insert_product(con, code, designation, category, price, tech=None, knowledge=""):
    con.execute(
        """INSERT INTO products(
               code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,
               stock_shop,stock_central,commercial_status,technical_json,knowledge_text,active,created_at,updated_at
           ) VALUES(?,?,?,'hardware','Test',?,?,2,10,'active',?,?,1,'now','now')""",
        (code, designation, category, price, price / 2, json.dumps(tech or {}), knowledge),
    )


def _rows(con, codes):
    result = []
    for code in codes:
        row = dict(con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone())
        row["product_code"] = code
        row["quantity"] = 1
        result.append(row)
    return result


def test_desktop_preselection_excludes_sodimm_and_validation_rejects_it(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_product(con, "RAM-SODIMM", "G.Skill RipJaws SO-DIMM 2 x 8 Go DDR4", "Mémoire PC portable", 99, {"memory_type": "DDR4", "form_factor": "SO-DIMM"})
    con.commit()

    candidates = _candidate_rows(con, "PC gaming Fortnite", 1200, "processeur AMD", 10, 80)
    assert "RAM-SODIMM" not in {row["code"] for row in candidates}

    all_candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    codes = ["RAM-SODIMM" if code == "RAM-32" else code for code in BASE_GAMING]
    errors, _, compatibility = _validate_selection(con, _answer(codes), all_candidates, "PC gaming", 1200, "AMD")
    assert any("SO-DIMM" in error for error in errors)
    assert any(issue["rule"] == "memory_form_factor" and issue["severity"] == "error" for issue in compatibility)
    con.close()


def test_case_fan_is_not_treated_as_cpu_cooler(app):
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE products SET technical_json=? WHERE code='CPU-AMD'", (json.dumps({"socket": "AM5", "cooler_included": False}),))
    _insert_product(con, "FAN-P12", "Arctic P12 Silent 120 mm", "Ventilateur boîtier", 8, {"diameter_mm": 120})
    con.commit()
    lines = _rows(con, [*BASE_GAMING, "FAN-P12"])
    assert _role(next(row for row in lines if row["code"] == "FAN-P12")) == "case_fan"
    issues = check(lines, _role)
    assert any(issue["rule"] == "cpu_cooler_missing" and issue["severity"] == "error" for issue in issues)
    con.close()


def test_gaming_alternative_rejects_major_gpu_downgrade(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_product(con, "GPU-3050", "Gainward GeForce RTX 3050 Pegasus 6G", "Carte graphique", 350, {"tgp_w": 130})
    _insert_product(con, "GPU-1030", "MSI GeForce GT 1030 2G", "Carte graphique", 105, {"tdp_w": 30})
    con.commit()
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    parent_codes = ["GPU-3050" if code == "GPU-4060" else code for code in BASE_GAMING]
    chosen_codes = ["GPU-1030" if code == "GPU-4060" else code for code in BASE_GAMING]
    errors, _, _ = _validate_selection(
        con,
        _answer(chosen_codes),
        candidates,
        "PC gaming Fortnite et Roblox",
        1200,
        "processeur AMD ; variante économique",
        variant="economic",
        parent=_rows(con, parent_codes),
    )
    assert any("dégrade excessivement les performances" in error for error in errors)
    con.close()


def test_office_case_must_justify_large_avoidable_premium(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_product(con, "CASE-OFFICE", "Aerocool CS-110", "Boîtier", 35, {"max_gpu_length_mm": 300})
    _insert_product(con, "CASE-PREMIUM", "Fox Spirit FG1", "Boîtier", 80, {"max_gpu_length_mm": 320})
    con.commit()
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    codes = ["CASE-PREMIUM" if code == "CASE-M" else code for code in BASE_OFFICE]
    errors, _, _ = _validate_selection(con, _answer(codes), candidates, "PC bureautique polyvalent", 650, "silencieux")
    assert any("Boîtier bureautique mal positionné" in error and "Aerocool CS-110" in error for error in errors)
    con.close()


def test_power_engine_reads_nested_consumption_and_wattage_from_model_name(app):
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE products SET designation='Textorm TX650+', technical_json='{}' WHERE code='PSU-650'")
    con.execute("UPDATE products SET technical_json=? WHERE code='CPU-AMD'", (json.dumps({"energy": {"Thermal Design Power": "65 W"}}),))
    con.execute("UPDATE products SET technical_json=? WHERE code='GPU-4060'", (json.dumps({"power": {"Total Board Power": "130 W", "Alimentation recommandée": "550 W"}}),))
    con.commit()
    lines = _rows(con, BASE_GAMING)
    psu = next(row for row in lines if row["code"] == "PSU-650")
    assert psu_wattage(psu) == 650
    power = estimate_power(lines, _role)
    assert power["estimated_draw_w"] == 245
    assert power["required_psu_w"] == 450
    assert power["manufacturer_recommendation_w"] == 550
    con.close()
