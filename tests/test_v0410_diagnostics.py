from __future__ import annotations

from pathlib import Path

import pytest

from app.diagnostics.catalog import CATEGORIES, KNOWN_DEFECTS
from app.diagnostics.runner import baseline_summary, run_diagnostics


def test_all_embedded_diagnostics_are_baseline_aware_and_isolated():
    result = run_diagnostics(version="0.4.11.2")
    assert result["ok"] is True
    assert result["total"] == 43
    assert result["counts"]["passed"] == 32
    assert result["counts"]["fixed"] == 11
    assert result["counts"]["known_defect"] == 0
    assert result["counts"]["failed"] == 0
    assert result["counts"]["error"] == 0
    assert result["isolation"] == {"database_writes": False, "network_calls": False, "ai_calls": False}
    assert {group["category"] for group in result["categories"]} == set(CATEGORIES)


def test_single_category_execution_is_whitelisted():
    result = run_diagnostics("classification", version="0.4.11.2")
    assert result["scope"] == "classification"
    assert len(result["categories"]) == 1
    assert result["categories"][0]["category"] == "classification"


def test_v049_baseline_is_complete_and_stable():
    baseline = baseline_summary()
    assert baseline["version"] == "0.4.9"
    assert baseline["known_defects"] == 11
    assert {item["id"] for item in baseline["items"]} == set(KNOWN_DEFECTS)
    assert {"CLS-001", "NORM-007", "COMP-009"} <= set(KNOWN_DEFECTS)


def test_diagnostic_pages_and_api(app):
    pytest.importorskip("flask")
    client = app.test_client()
    page = client.get("/admin/diagnostics")
    assert page.status_code == 200
    assert b"Diagnostics IAQuote" in page.data
    assert b"0.4.9" in page.data

    response = client.post("/api/admin/diagnostics", json={"category": "classification"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["version"] == "0.4.11.2"
    assert payload["counts"]["fixed"] == 2
    assert payload["counts"]["known_defect"] == 0
    assert payload["counts"]["failed"] == 0


def test_diagnostics_do_not_modify_the_application_database(app):
    database = Path(app.config["DATABASE_PATH"])
    before = database.read_bytes()
    result = run_diagnostics("services", version="0.4.11.2")
    after = database.read_bytes()
    assert result["ok"] is True
    assert after == before
