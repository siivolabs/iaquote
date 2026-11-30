from __future__ import annotations

import json

import pytest

from app.db import connect, init_database
from app.services.compatibility import check
from app.services.products import insert_compatible, update_compatible
from app.services.proposals import (
    _role,
    _validate_selection,
    _validation_status,
)


BASE = ["CPU-AMD", "MB-AM5", "RAM-32", "SSD-1T", "GPU-4060", "PSU-650", "CASE-M"]


def _answer(codes):
    return {
        "title": "Configuration V0.4.7",
        "summary": "Configuration contrôlée.",
        "arguments": [
            "Budget et prestations contrôlés.",
            "Plateforme adaptée à l'usage.",
            "Stockage NVMe et alimentation vérifiés.",
        ],
        "lines": [{"code": code, "quantity": 1} for code in codes],
    }


def _insert(con, code, designation, category, price, tech=None, article_type="hardware"):
    con.execute(
        """INSERT INTO products(
               code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,
               stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at
           ) VALUES(?,?,?,?, 'Test',?,?,2,10,'active',?,1,'now','now')""",
        (code, designation, category, article_type, price, None if article_type in {"service", "software"} else price / 2, json.dumps(tech or {})),
    )


def _rows(con, codes):
    rows = []
    for code in codes:
        row = dict(con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone())
        row["product_code"] = code
        row["quantity"] = 1
        rows.append(row)
    return rows


def test_historical_catalogue_create_update_preserves_imported_at_and_null_cost(tmp_path):
    path = tmp_path / "historical.sqlite"
    con = connect(str(path))
    con.execute(
        """CREATE TABLE products (
            code TEXT PRIMARY KEY,
            designation TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT '',
            article_type TEXT NOT NULL DEFAULT 'hardware',
            brand TEXT,
            sale_price_ttc REAL,
            purchase_price_ht REAL,
            stock_shop REAL NOT NULL DEFAULT 0,
            stock_central REAL NOT NULL DEFAULT 0,
            commercial_status TEXT NOT NULL DEFAULT 'active',
            technical_json TEXT NOT NULL DEFAULT '{}',
            knowledge_text TEXT NOT NULL DEFAULT '',
            image_url TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            type_manually_set INTEGER NOT NULL DEFAULT 0,
            created_at TEXT,
            updated_at TEXT,
            imported_at TEXT NOT NULL
        )"""
    )
    con.commit()
    con.close()

    init_database(str(path))
    service = {
        "code": "SRV-MONTAGE",
        "designation": "Montage PC complet",
        "category": "Prestation informatique",
        "article_type": "service",
        "sale_price_ttc": 79.90,
        "purchase_price_ht": None,
        "stock_shop": 0,
        "stock_central": 0,
        "commercial_status": "active",
        "technical_json": '{"primary_role":"assembly"}',
    }
    con = connect(str(path))
    insert_compatible(con, service)
    con.commit()
    created = con.execute("SELECT imported_at,purchase_price_ht FROM products WHERE code='SRV-MONTAGE'").fetchone()
    assert created["imported_at"] and created["purchase_price_ht"] is None
    imported_at = created["imported_at"]
    con.close()

    service["designation"] = "Montage PC complet atelier"
    con = connect(str(path))
    update_compatible(con, "SRV-MONTAGE", service)
    con.commit()
    updated = con.execute("SELECT designation,imported_at FROM products WHERE code='SRV-MONTAGE'").fetchone()
    assert updated["designation"] == "Montage PC complet atelier"
    assert updated["imported_at"] == imported_at
    con.close()

    for code, designation, article_type in (
        ("SW-W11", "Licence Windows 11", "software"),
        ("HW-SSD", "SSD NVMe 1 To", "hardware"),
    ):
        payload = {**service, "code": code, "designation": designation, "article_type": article_type}
        con = connect(str(path))
        insert_compatible(con, payload)
        con.commit()
        con.close()

    con = connect(str(path))
    with pytest.raises(ValueError, match="existe déjà"):
        insert_compatible(con, service)
    con.rollback()
    assert con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 3
    con.close()


def test_historical_catalogue_http_errors_are_rendered_not_500(tmp_path):
    pytest.importorskip("flask")
    from app import create_app

    path = tmp_path / "historical-http.sqlite"
    con = connect(str(path))
    con.execute("CREATE TABLE products(code TEXT PRIMARY KEY,designation TEXT NOT NULL,category TEXT NOT NULL DEFAULT '',imported_at TEXT NOT NULL)")
    con.commit()
    con.close()
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE_PATH": str(path)})
    client = app.test_client()
    payload = {
        "code": "SRV-MONTAGE", "designation": "Montage PC complet", "category": "Prestation",
        "article_type": "service", "sale_price_ttc": "79", "purchase_price_ht": "",
        "stock_shop": "0", "stock_central": "0", "commercial_status": "active", "technical_json": "{}",
    }
    assert client.post("/catalogue/nouveau", data=payload).status_code == 302
    assert client.post("/catalogue/nouveau", data=payload).status_code == 200
    assert client.post("/catalogue/nouveau", data={**payload, "code": "BAD", "technical_json": "[]"}).status_code == 200


def test_deterministic_platform_memory_cooling_and_psu_connector_errors(app):
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE products SET technical_json=? WHERE code='RAM-32'", (json.dumps({"memory_type": "DDR4", "form_factor": "DIMM"}),))
    con.execute("UPDATE products SET technical_json=? WHERE code='CPU-AMD'", (json.dumps({"socket": "AM5", "tdp_w": 105, "cooler_included": False}),))
    con.execute("UPDATE products SET technical_json=? WHERE code='GPU-4060'", (json.dumps({"length_mm": 240, "tgp_w": 130, "power_connectors": "1 x 12VHPWR"}),))
    con.execute("UPDATE products SET technical_json=? WHERE code='PSU-650'", (json.dumps({"wattage": 650, "pcie_connectors": "2 x 8 pin"}),))
    _insert(con, "COOLER-WEAK", "Petit ventirad AM4", "Refroidissement CPU", 25, {"supported_sockets": "AM4", "max_tdp_w": 65})
    con.commit()
    issues = check(_rows(con, [*BASE, "COOLER-WEAK"]), _role)
    rules = {issue["rule"] for issue in issues if issue["severity"] == "error"}
    assert {"memory_type", "cooler_socket", "cooler_capacity", "psu_connectors"} <= rules
    con.close()


def test_required_services_are_budgeted_and_bios_service_is_conditional(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert(con, "OS-INSTALL", "Installation Windows", "Prestation informatique", 49, {}, "service")
    _insert(con, "OS-LICENSE", "Licence Windows 11 Famille", "Logiciel", 129, {}, "software")
    _insert(con, "BIOS-UPDATE", "Mise à jour BIOS", "Prestation informatique", 29, {}, "service")
    con.execute("UPDATE products SET technical_json=? WHERE code='MB-AM5'", (json.dumps({"socket": "AM5", "memory_type": "DDR5", "bios_update_required": True}),))
    con.commit()
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    needs = "PC gaming complet assemblé, prêt à utiliser avec Windows"

    complete = [*BASE, "BUILD", "OS-INSTALL", "OS-LICENSE", "BIOS-UPDATE"]
    errors, chosen, _ = _validate_selection(con, _answer(complete), candidates, needs, 1400, "AMD")
    assert not any("Prestation indispensable" in error or "BIOS" in error for error in errors)
    assert sum(float(row.get("sale_price_ttc") or 0) for row in chosen if _role(row) in {"assembly", "os_install", "os_license", "bios_update"}) > 0

    missing = [code for code in complete if code not in {"BUILD", "BIOS-UPDATE"}]
    errors, _, _ = _validate_selection(con, _answer(missing), candidates, needs, 1400, "AMD")
    assert any("Prestation indispensable manquante : assembly" in error for error in errors)
    assert any("Mise à jour BIOS requise" in error for error in errors)
    con.close()


def test_unavailable_required_service_marks_for_review_instead_of_disappearing(app):
    con = connect(app.config["DATABASE_PATH"])
    candidates = [dict(row) for row in con.execute("SELECT * FROM products WHERE code!='BUILD'")]
    codes = [code for code in BASE if code != "BUILD"]
    errors, _, compatibility = _validate_selection(
        con,
        _answer(codes),
        candidates,
        "PC gaming assemblé",
        1200,
        "AMD",
    )
    assert not any("Prestation indispensable manquante" in error for error in errors)
    assert any(issue["rule"] == "service_unavailable_assembly" and issue["severity"] == "warning" for issue in compatibility)
    assert _validation_status(compatibility) == "warning"
    con.close()


def test_gaming_platform_cannot_consume_budget_at_the_expense_of_gpu(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert(con, "CPU-EXPENSIVE", "AMD Ryzen 5 7600X", "Processeurs", 300, {"socket": "AM5", "cooler_included": True})
    _insert(con, "MB-EXPENSIVE", "Carte mère B850 AM5 DDR5", "Carte mère", 240, {"socket": "AM5", "memory_type": "DDR5"})
    _insert(con, "RAM-EXPENSIVE", "32 Go DDR5 DIMM", "Mémoire RAM", 150, {"memory_type": "DDR5", "form_factor": "DIMM"})
    _insert(con, "GPU-3050", "GeForce RTX 3050 6 Go", "Carte graphique", 350, {"length_mm": 220, "tgp_w": 130})
    con.commit()
    candidates = [dict(row) for row in con.execute("SELECT * FROM products")]
    codes = ["CPU-EXPENSIVE", "MB-EXPENSIVE", "RAM-EXPENSIVE", "SSD-1T", "GPU-3050", "PSU-650", "CASE-M"]
    errors, _, _ = _validate_selection(con, _answer(codes), candidates, "PC gaming Fortnite", 1200, "AMD")
    assert any("Répartition gaming déséquilibrée" in error for error in errors)
    con.close()


def test_validation_statuses_are_honest_and_corrected_requires_clean_result():
    warning = [{"severity": "warning", "rule": "unknown", "message": "À vérifier"}]
    error = [{"severity": "error", "rule": "bad", "message": "Incompatible"}]
    assert _validation_status([]) == "ok"
    assert _validation_status(warning) == "warning"
    assert _validation_status(error) == "error"
    assert _validation_status([], corrected=True) == "corrected"
    assert _validation_status(warning, corrected=True) == "warning"
