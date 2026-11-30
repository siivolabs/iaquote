from __future__ import annotations

import json
import importlib.util

import pytest

from app.db import connect
from app.diagnostics.runner import run_diagnostics
from app.services.qualification import persist_qualification, qualify_catalog, qualify_product


def test_v0411_fixes_all_v049_known_defects():
    result = run_diagnostics(version="0.4.11.3")
    assert result["total"] == 46
    assert result["counts"]["fixed"] == 11
    assert result["counts"]["known_defect"] == 0
    assert result["counts"]["failed"] == 0
    assert result["counts"]["error"] == 0


def test_catalogue_qualification_persists_separate_traceable_json(app):
    con = connect(app.config["DATABASE_PATH"])
    before = con.execute("SELECT technical_json FROM products WHERE code='CPU-AMD'").fetchone()[0]
    result = qualify_catalog(con)
    con.commit()
    row = con.execute(
        """SELECT technical_json,normalized_technical_json,qualification_status,
                  qualification_source_hash,qualified_at FROM products WHERE code='CPU-AMD'"""
    ).fetchone()
    run = con.execute("SELECT * FROM qualification_runs WHERE id=?", (result["run_id"],)).fetchone()
    con.close()

    assert row["technical_json"] == before
    assert json.loads(row["normalized_technical_json"])["socket"] == "am5"
    assert row["qualification_status"] in {"qualified", "needs_review"}
    assert len(row["qualification_source_hash"]) == 64
    assert row["qualified_at"]
    assert run["status"] == "completed"
    assert run["total_items"] == result["total"]
    assert run["not_applicable_items"] == result["not_applicable"]
    assert result["not_applicable"] >= 1


def test_manual_value_wins_and_product_save_requalifies(app):
    con = connect(app.config["DATABASE_PATH"])
    con.execute(
        "UPDATE products SET manual_technical_json=? WHERE code='CPU-AMD'",
        (json.dumps({"socket": "LGA1700"}),),
    )
    persisted = persist_qualification(con, "CPU-AMD")
    con.commit()
    assert persisted.normalized["socket"] == "lga1700"
    con.close()


def _catalogue_row(designation: str, category: str, technical: dict, **extra) -> dict:
    return {
        "code": extra.pop("code", "TEST"),
        "designation": designation,
        "category": category,
        "article_type": extra.pop("article_type", "hardware"),
        "technical_json": json.dumps(technical, ensure_ascii=False),
        "manual_technical_json": json.dumps(extra.pop("manual", {}), ensure_ascii=False),
        **extra,
    }


def test_v04113_uses_family_specific_qualification_rules():
    ram = qualify_product(_catalogue_row(
        "Kingston 8 Go DDR4 3200 MHz CL22 1Rx16",
        "Mémoire PC",
        {"Type de mémoire": "DDR4", "Format de mémoire": "DIMM", "Capacité": "8 Go", "Ventilateur fourni": "Non"},
    ))
    memory_card = qualify_product(_catalogue_row(
        "Kingston Canvas Select Plus SDCS3/64GB",
        "Carte mémoire",
        {"Capacité": "64 Go"},
    ))
    external = qualify_product(_catalogue_row(
        "Kingston XS2000 1 To",
        "Disque dur externe",
        {"Capacité": "1 To", "Epaisseur": "13,5 mm"},
    ))

    assert ram.role == "ram"
    assert ram.status == "qualified"
    assert ram.normalized == {
        "capacity_gb": 8.0,
        "memory_form_factor": "dimm",
        "memory_type": "ddr4",
        "memory_types": ["ddr4"],
    }
    assert memory_card.role == "removable_storage"
    assert memory_card.status == "qualified"
    assert memory_card.normalized == {"capacity_gb": 64.0}
    assert external.role == "external_storage"
    assert external.status == "qualified"
    assert external.normalized["capacity_gb"] == 1000.0


def test_v04113_power_adapter_is_not_a_psu_and_is_not_applicable():
    adapter = qualify_product(_catalogue_row(
        "Nedis Adaptateur d'alimentation Molex vers 2x SATA",
        "Alimentation",
        {"Interface": "SATA"},
    ))
    assert adapter.role == "power_accessory"
    assert adapter.status == "not_applicable"
    assert adapter.confidence == 1.0
    assert adapter.normalized == {}
    assert adapter.issues == []


def test_v04113_keeps_manual_values_while_pruning_automatic_cross_family_fields():
    adapter = qualify_product(_catalogue_row(
        "Adaptateur Molex vers SATA",
        "Alimentation",
        {"Interface": "SATA", "Puissance": "500 W"},
        manual={"storage_interface": "sata"},
    ))
    assert adapter.normalized == {"nvme": False, "storage_interface": "sata"}


@pytest.mark.skipif(importlib.util.find_spec("flask") is None, reason="Flask absent de l'environnement local minimal")
def test_admin_navigation_qualification_and_diagnostic_exports(app):
    client = app.test_client()
    quote = client.get("/devis/nouveau")
    assert b"Tableau de bord" not in quote.data
    assert b"Administration" in quote.data
    assert b"Qualification du catalogue" in quote.data

    response = client.post("/admin/qualification", data={})
    assert response.status_code == 302
    page = client.get("/admin/qualification")
    assert page.status_code == 200
    assert b"Qualification du catalogue" in page.data

    exported_json = client.get("/admin/diagnostics/export?format=json&category=classification")
    assert exported_json.status_code == 200
    assert exported_json.mimetype == "application/json"
    assert exported_json.get_json()["counts"]["fixed"] == 2

    exported_csv = client.get("/admin/diagnostics/export?format=csv&category=services")
    assert exported_csv.status_code == 200
    assert exported_csv.mimetype == "text/csv"
    assert b"version,categorie,id,statut" in exported_csv.data


@pytest.mark.skipif(importlib.util.find_spec("flask") is None, reason="Flask absent de l'environnement local minimal")
def test_enrichment_button_is_visible_and_fails_closed_without_configuration(app):
    client = app.test_client()
    page = client.get("/enrichissement")
    assert b"Enrichir les articles manquants" in page.data
    response = client.post("/enrichissement/lancer")
    assert response.status_code == 302
    follow = client.get("/enrichissement")
    assert b"Aucune source d&#39;enrichissement n&#39;est configur" in follow.data
    con = connect(app.config["DATABASE_PATH"])
    assert con.execute("SELECT COUNT(*) FROM enrichment_jobs").fetchone()[0] == 0
    con.close()
