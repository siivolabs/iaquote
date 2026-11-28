import json
from dataclasses import dataclass

import requests

from app.db import transaction, utcnow
from app.enrichment import (
    catalog_stats, create_bulk_job, direct_search_url, extract_specs, fetch_direct, get_bulk_job,
    recover_interrupted_jobs, resume_bulk_job, run_bulk_job, save_enrichment, title_match_score,
    title_matches,
)


def test_direct_url_encodes_code(monkeypatch):
    monkeypatch.setenv("CATALOG_SEARCH_BASE_URL", "https://catalog.example/search/{code}")
    assert direct_search_url("A B/1") == "https://catalog.example/search/A%20B%2F1"


def test_direct_url_without_placeholder():
    assert direct_search_url("ABC", "https://catalog.example/search") == "https://catalog.example/search/ABC"


def test_title_validation():
    ok, score = title_matches("Intel Core Ultra 5 225 (3.3 GHz)", "Intel Core Ultra 5 225 - Processeur")
    assert ok and score >= 0.58
    assert title_match_score("Intel Core Ultra 5", "Câble audio Jack") < 0.2


def test_extract_table_and_definition_specs():
    html = "<table><tr><th>Socket</th><td>AM5</td></tr></table><dl><dt>Mémoire</dt><dd>DDR5</dd></dl>"
    assert extract_specs(html) == {"Socket": "AM5", "Mémoire": "DDR5"}


def test_fetch_direct_uses_article_code_redirect_and_extracts_specs(monkeypatch):
    monkeypatch.setenv("CATALOG_SEARCH_BASE_URL", "https://catalog.example/recherche/{code}")

    @dataclass
    class FakeResponse:
        url: str = "https://catalog.example/fiche/intel-core-ultra-5-225"
        text: str = """<html><head><title>Intel Core Ultra 5 225 - Processeur</title></head>
            <body><table><tr><th>Socket</th><td>LGA1851</td></tr></table></body></html>"""

        def raise_for_status(self):
            return None

    class FakeSession:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            return FakeResponse()

    session = FakeSession()
    result = fetch_direct("S0111966", "Intel Core Ultra 5 225", session=session)

    assert session.calls[0][0] == "https://catalog.example/recherche/S0111966"
    assert session.calls[0][1]["allow_redirects"] is True
    assert result["status"] == "verified"
    assert result["source_url"].endswith("/fiche/intel-core-ultra-5-225")
    assert result["specs"] == {"Socket": "LGA1851"}


def test_save_preverified_without_source_url(app):
    save_enrichment("NO-URL", {"designation": "Seed", "status": "verified", "specs": {"x": 1}}, app.config["DATABASE_PATH"])
    with transaction(app.config["DATABASE_PATH"]) as con:
        row = con.execute("SELECT source_url,status,fetched_at FROM enrichments WHERE product_code='NO-URL'").fetchone()
    assert row["source_url"] == "" and row["status"] == "verified" and row["fetched_at"]


def test_bootstrap_preverified_is_visible(app):
    stats = catalog_stats(app.config["DATABASE_PATH"])
    assert stats == {"total": 4, "verified": 4, "review": 0, "failed": 0, "remaining": 0}


def test_no_empty_job_is_created(app):
    assert create_bulk_job(db_path=app.config["DATABASE_PATH"], retry_failed=False) is None


def test_create_job_for_new_product(app):
    now = utcnow()
    with transaction(app.config["DATABASE_PATH"]) as con:
        con.execute("INSERT INTO products(code,designation,created_at,updated_at) VALUES('PENDING','Pending',?,?)", (now, now))
    job_id = create_bulk_job(["PENDING"], app.config["DATABASE_PATH"])
    job = get_bulk_job(job_id, app.config["DATABASE_PATH"])
    assert job["total"] == 1 and job["status"] == "pending"


def test_bulk_worker_continues_after_one_product_failure(app):
    now = utcnow()
    with transaction(app.config["DATABASE_PATH"]) as con:
        con.execute("INSERT INTO products(code,designation,created_at,updated_at) VALUES('FAIL','Bad',?,?)", (now, now))
        con.execute("INSERT INTO products(code,designation,created_at,updated_at) VALUES('GOOD','Good',?,?)", (now, now))
    job_id = create_bulk_job(["FAIL", "GOOD"], app.config["DATABASE_PATH"])
    def fetcher(code, designation):
        if code == "FAIL":
            raise RuntimeError("network")
        return {"status": "verified", "source_url": "https://x/fiche/1", "source_title": designation, "confidence": 1, "specs": {}}
    job = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=fetcher, delay=0)
    assert job["processed"] == 2 and job["verified"] == 1 and job["failed"] == 1


def test_recover_interrupted_job(app):
    now = utcnow()
    with transaction(app.config["DATABASE_PATH"]) as con:
        con.execute("INSERT INTO products(code,designation,created_at,updated_at) VALUES('RECOVER','Recover',?,?)", (now, now))
    job_id = create_bulk_job(["RECOVER"], app.config["DATABASE_PATH"])
    with transaction(app.config["DATABASE_PATH"]) as con:
        con.execute("UPDATE enrichment_jobs SET status='running' WHERE id=?", (job_id,))
        con.execute("UPDATE enrichment_job_items SET status='running' WHERE job_id=?", (job_id,))
    assert recover_interrupted_jobs(app.config["DATABASE_PATH"]) == 1
    recovered = get_bulk_job(job_id, app.config["DATABASE_PATH"])
    assert recovered["status"] == "paused"
    assert recovered["block_reason"] == "restart_recovery"
    assert recovered["items"][0]["status"] == "pending"


def _new_products(app, *codes):
    now = utcnow()
    with transaction(app.config["DATABASE_PATH"]) as con:
        for code in codes:
            con.execute(
                "INSERT INTO products(code,designation,created_at,updated_at) VALUES(?,?,?,?)",
                (code, f"Produit {code}", now, now),
            )


def _http_error(status, retry_after=None):
    response = requests.Response()
    response.status_code = status
    response.url = "https://catalog.example/recherche/TEST"
    if retry_after is not None:
        response.headers["Retry-After"] = str(retry_after)
    return requests.HTTPError(f"{status} remote response", response=response)


def test_first_403_opens_circuit_and_preserves_all_items_pending(app):
    _new_products(app, "A-403", "B-NOT-CALLED")
    job_id = create_bulk_job(["A-403", "B-NOT-CALLED"], app.config["DATABASE_PATH"])
    calls = []

    def fetcher(code, _designation):
        calls.append(code)
        raise _http_error(403)

    job = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=fetcher, delay=0, batch_size=0)
    assert calls == ["A-403"]
    assert job["status"] == "blocked" and job["block_reason"] == "forbidden"
    assert job["processed"] == 0 and job["requests_in_run"] == 1
    assert {item["status"] for item in job["items"]} == {"pending"}
    with transaction(app.config["DATABASE_PATH"]) as con:
        assert con.execute("SELECT 1 FROM enrichments WHERE product_code='A-403'").fetchone() is None


def test_connection_error_opens_circuit_without_cascading_failures(app):
    _new_products(app, "A-CONNECTION", "B-SAFE")
    job_id = create_bulk_job(["A-CONNECTION", "B-SAFE"], app.config["DATABASE_PATH"])
    calls = []

    def fetcher(code, _designation):
        calls.append(code)
        raise requests.ConnectionError("connection refused")

    job = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=fetcher, delay=0, batch_size=0)
    assert calls == ["A-CONNECTION"]
    assert job["status"] == "blocked" and job["block_reason"] == "connection_error"
    assert job["failed"] == 0 and job["processed"] == 0


def test_429_persists_retry_after_and_refuses_early_resume(app):
    _new_products(app, "RATE-LIMITED")
    job_id = create_bulk_job(["RATE-LIMITED"], app.config["DATABASE_PATH"])

    def fetcher(_code, _designation):
        raise _http_error(429, retry_after=120)

    job = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=fetcher, delay=0, batch_size=0)
    assert job["status"] == "blocked" and job["block_reason"] == "rate_limited"
    assert job["resume_not_before"] and job["can_resume"] is False
    try:
        resume_bulk_job(job_id, app.config["DATABASE_PATH"])
    except ValueError as exc:
        assert "Retry-After" in str(exc)
    else:
        raise AssertionError("An early resume must be refused")


def test_prudent_batch_requires_manual_resume(app):
    _new_products(app, "BATCH-1", "BATCH-2")
    job_id = create_bulk_job(["BATCH-1", "BATCH-2"], app.config["DATABASE_PATH"])
    calls = []

    def fetcher(code, designation):
        calls.append(code)
        return {"status": "verified", "source_url": f"https://x/fiche/{code}",
                "source_title": designation, "confidence": 1, "specs": {}}

    paused = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=fetcher, delay=0, batch_size=1)
    assert len(calls) == 1
    assert paused["status"] == "paused" and paused["block_reason"] == "batch_limit"
    assert paused["processed"] == 1 and paused["can_resume"] is True

    resumed = resume_bulk_job(job_id, app.config["DATABASE_PATH"])
    assert resumed["status"] == "pending"
    finished = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=fetcher, delay=0, batch_size=1)
    assert finished["status"] == "finished" and finished["verified"] == 2


def test_blocked_job_cannot_run_without_resume(app):
    _new_products(app, "BLOCKED")
    job_id = create_bulk_job(["BLOCKED"], app.config["DATABASE_PATH"])

    def forbidden(_code, _designation):
        raise _http_error(403)

    blocked = run_bulk_job(job_id, app.config["DATABASE_PATH"], fetcher=forbidden, delay=0, batch_size=0)
    calls = []
    unchanged = run_bulk_job(
        job_id,
        app.config["DATABASE_PATH"],
        fetcher=lambda code, designation: calls.append((code, designation)),
        delay=0,
        batch_size=0,
    )
    assert blocked["status"] == unchanged["status"] == "blocked"
    assert calls == []


def test_manual_enrichment_api(client):
    response = client.post("/api/enrich/manual", json={"code": "MANUAL", "designation": "Manual", "status": "verified", "specs": {"a": "b"}})
    assert response.status_code == 201


def test_current_job_api_contains_catalog(client):
    body = client.get("/api/enrich/jobs/current").get_json()
    assert body["catalog"]["total"] == 4


def test_controlled_resume_api(client, app):
    _new_products(app, "API-RESUME")
    job_id = create_bulk_job(["API-RESUME"], app.config["DATABASE_PATH"])
    with transaction(app.config["DATABASE_PATH"]) as con:
        con.execute(
            """UPDATE enrichment_jobs
               SET status='blocked', block_reason='forbidden', blocked_at=?,
                   last_error='HTTPError: 403 Forbidden' WHERE id=?""",
            (utcnow(), job_id),
        )
    response = client.post(f"/api/enrich/jobs/{job_id}/resume")
    assert response.status_code == 200
    body = response.get_json()
    assert body["ok"] is True and body["job"]["status"] == "pending"
