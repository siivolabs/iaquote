from __future__ import annotations

import json
import importlib.util

import pytest

from app.db import connect
from app.diagnostics.runner import run_diagnostics
from app.services.qualification import persist_qualification, qualify_catalog


def test_v0411_fixes_all_v049_known_defects():
    result = run_diagnostics(version="0.4.11.1")
    assert result["total"] == 40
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
