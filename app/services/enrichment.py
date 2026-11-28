from __future__ import annotations

import json
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlparse

import requests

from ..db import transaction, utcnow

_worker_lock = threading.Lock()
_active_worker: threading.Thread | None = None


class NetworkSafetyStop(RuntimeError):
    def __init__(self, reason: str, message: str, retry_after: int | None = None):
        super().__init__(message); self.reason = reason; self.retry_after = retry_after


def _allowed_url(config: dict, code: str) -> str:
    template = config.get("ENRICHMENT_URL_TEMPLATE", "")
    if not template:
        raise ValueError("L'enrichissement externe n'est pas configuré.")
    url = template.format(code=quote(code, safe=""))
    parsed = urlparse(url)
    allowed = {x.strip().lower() for x in config.get("ENRICHMENT_ALLOWED_HOSTS", "").split(",") if x.strip()}
    if parsed.scheme != "https" or not parsed.hostname or parsed.hostname.lower() not in allowed:
        raise ValueError("La destination d'enrichissement n'est pas autorisée.")
    return url


def fetch_json(config: dict, code: str) -> dict:
    url = _allowed_url(config, code)
    try:
        response = requests.get(url, headers={"User-Agent": "IAQuote/0.4"}, timeout=(5, 20), allow_redirects=False)
    except (requests.Timeout, requests.ConnectionError, socket.error) as exc:
        raise NetworkSafetyStop("network_error", str(exc)) from exc
    if response.status_code == 404:
        return {"status": "not_found", "technical": {}}
    if response.status_code in {403, 429}:
        retry = response.headers.get("Retry-After")
        raise NetworkSafetyStop("rate_limited" if response.status_code == 429 else "access_refused", f"HTTP {response.status_code}", int(retry) if retry and retry.isdigit() else None)
    response.raise_for_status()
    data = response.json()
    technical = data.get("technical") or data.get("specifications") or data.get("data") or data
    if not isinstance(technical, dict):
        return {"status": "review", "technical": {}}
    return {"status": "verified", "technical": technical, "image_url": data.get("image_url", "")}


def create_job(con, codes: list[str]) -> int:
    now = utcnow()
    cur = con.execute("INSERT INTO enrichment_jobs(status,total,created_at,updated_at) VALUES('queued',?,?,?)", (len(codes), now, now))
    job_id = cur.lastrowid
    con.executemany("INSERT INTO enrichment_job_items(job_id,product_code,status) VALUES(?,?,'pending')", [(job_id, c) for c in codes])
    return job_id


def get_job(con, job_id: int | None = None):
    if job_id is None:
        return con.execute("SELECT * FROM enrichment_jobs ORDER BY id DESC LIMIT 1").fetchone()
    return con.execute("SELECT * FROM enrichment_jobs WHERE id=?", (job_id,)).fetchone()


def _refresh(con, job_id: int):
    counts = {r["status"]: r["n"] for r in con.execute("SELECT status,COUNT(*) n FROM enrichment_job_items WHERE job_id=? GROUP BY status", (job_id,))}
    total = sum(counts.values()); processed = sum(counts.get(k, 0) for k in ("verified", "review", "failed", "not_found"))
    final = total > 0 and processed >= total
    con.execute("""UPDATE enrichment_jobs SET total=?,processed=?,verified=?,review=?,failed=?,status=?,finished_at=CASE WHEN ? THEN ? ELSE finished_at END,updated_at=? WHERE id=?""",
                (total, processed, counts.get("verified", 0), counts.get("review", 0), counts.get("failed", 0) + counts.get("not_found", 0), "finished" if final else "running", int(final), utcnow(), utcnow(), job_id))


def run_job(job_id: int, path: str, config: dict):
    delay = float(config.get("ENRICHMENT_DELAY_SECONDS", 30)); limit = int(config.get("ENRICHMENT_BATCH_SIZE", 0)); count = 0
    with transaction(path) as con:
        con.execute("UPDATE enrichment_jobs SET status='running',started_at=COALESCE(started_at,?),updated_at=? WHERE id=? AND status IN ('queued','paused','blocked')", (utcnow(), utcnow(), job_id))
    while True:
        with transaction(path) as con:
            item = con.execute("SELECT product_code FROM enrichment_job_items WHERE job_id=? AND status IN ('pending','queued') ORDER BY product_code LIMIT 1", (job_id,)).fetchone()
            if not item: _refresh(con, job_id); break
            code = item["product_code"]
            con.execute("UPDATE enrichment_job_items SET status='running',attempts=attempts+1,started_at=? WHERE job_id=? AND product_code=?", (utcnow(), job_id, code))
        try:
            result = fetch_json(config, code); status = result["status"]; count += 1
            with transaction(path) as con:
                if status == "verified":
                    con.execute("UPDATE products SET technical_json=?,external_status='verified',technical_confidence='enriched',image_url=CASE WHEN image_url='' THEN ? ELSE image_url END,updated_at=? WHERE code=?", (json.dumps(result["technical"], ensure_ascii=False), result.get("image_url", ""), utcnow(), code))
                elif status == "not_found":
                    con.execute("UPDATE products SET external_status='not_found',updated_at=? WHERE code=?", (utcnow(), code))
                con.execute("UPDATE enrichment_job_items SET status=?,finished_at=?,processed_at=? WHERE job_id=? AND product_code=?", (status, utcnow(), utcnow(), job_id, code)); _refresh(con, job_id)
        except NetworkSafetyStop as exc:
            with transaction(path) as con:
                resume = (datetime.now(timezone.utc) + timedelta(seconds=exc.retry_after)).isoformat() if exc.retry_after else None
                con.execute("UPDATE enrichment_job_items SET status='pending',error=? WHERE job_id=? AND product_code=?", (str(exc), job_id, code))
                con.execute("UPDATE enrichment_jobs SET status='blocked',block_reason=?,block_message=?,resume_not_before=?,requests_in_run=?,updated_at=? WHERE id=?", (exc.reason, str(exc), resume, count, utcnow(), job_id))
            break
        except Exception as exc:
            count += 1
            with transaction(path) as con:
                con.execute("UPDATE products SET external_status='failed',updated_at=? WHERE code=?", (utcnow(), code))
                con.execute("UPDATE enrichment_job_items SET status='failed',error=?,finished_at=?,processed_at=? WHERE job_id=? AND product_code=?", (f"{type(exc).__name__}: {exc}"[:1000], utcnow(), utcnow(), job_id, code)); _refresh(con, job_id)
        with transaction(path) as con:
            pending = con.execute("SELECT COUNT(*) n FROM enrichment_job_items WHERE job_id=? AND status IN ('pending','queued')", (job_id,)).fetchone()["n"]
            if limit > 0 and count >= limit and pending:
                con.execute("UPDATE enrichment_jobs SET status='paused',block_reason='batch_limit',block_message=?,requests_in_run=?,updated_at=? WHERE id=?", (f"Lot de {limit} requêtes terminé.", count, utcnow(), job_id)); break
        if delay and pending: time.sleep(delay)


def start_job(job_id: int, path: str, config: dict):
    global _active_worker
    with _worker_lock:
        if _active_worker and _active_worker.is_alive(): return None
        _active_worker = threading.Thread(target=run_job, args=(job_id, path, dict(config)), daemon=True, name=f"enrichment-{job_id}")
        _active_worker.start(); return _active_worker
