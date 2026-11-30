from __future__ import annotations

"""Sequential, fail-closed catalogue enrichment.

The remote endpoint is deliberately configuration-driven. IAQuote sends one
GET request at a time, accepts JSON only, and stops the whole job on network
refusal (403/429), connection errors, or an unapproved host.
"""

import json
import time
from urllib.parse import quote, urlparse

import requests

from ..db import connect, utcnow
from .qualification import persist_qualification


class EnrichmentConfigurationError(ValueError):
    pass


def _allowed_hosts(config) -> set[str]:
    return {
        item.strip().lower()
        for item in str(config.get("ENRICHMENT_ALLOWED_HOSTS") or "").split(",")
        if item.strip()
    }


def validate_configuration(config) -> None:
    template = str(config.get("ENRICHMENT_URL_TEMPLATE") or "").strip()
    if not template:
        raise EnrichmentConfigurationError("Aucune source d'enrichissement n'est configurée (ENRICHMENT_URL_TEMPLATE).")
    if "{code}" not in template and "{designation}" not in template:
        raise EnrichmentConfigurationError("Le modèle d'URL doit contenir {code} ou {designation}.")
    parsed = urlparse(template.replace("{code}", "test").replace("{designation}", "test"))
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise EnrichmentConfigurationError("Le modèle d'URL d'enrichissement est invalide.")
    allowed = _allowed_hosts(config)
    if not allowed or parsed.hostname.lower() not in allowed:
        raise EnrichmentConfigurationError("L'hôte d'enrichissement doit être explicitement autorisé dans ENRICHMENT_ALLOWED_HOSTS.")


def create_job(con, config) -> int:
    validate_configuration(config)
    limit = max(0, int(config.get("ENRICHMENT_BATCH_SIZE") or 0))
    sql = """SELECT code FROM products WHERE active=1
             AND COALESCE(external_status,'')!='verified'
             ORDER BY COALESCE(updated_at,created_at),code"""
    if limit:
        sql += f" LIMIT {limit:d}"
    codes = [row[0] for row in con.execute(sql)]
    now = utcnow()
    con.execute(
        "INSERT INTO enrichment_jobs(status,total_items,processed_items,created_at,updated_at) VALUES('queued',?,?,?,?)",
        (len(codes), 0, now, now),
    )
    job_id = int(con.execute("SELECT last_insert_rowid()").fetchone()[0])
    con.executemany(
        "INSERT INTO enrichment_job_items(job_id,product_code,status) VALUES(?,?,'pending')",
        [(job_id, code) for code in codes],
    )
    return job_id


def _technical_payload(payload: dict) -> dict:
    for key in ("technical_json", "technical", "specifications", "data"):
        value = payload.get(key)
        if isinstance(value, dict):
            return value
    return payload


def run_job(database_path: str, config: dict, job_id: int) -> None:
    con = connect(database_path)
    session = requests.Session()
    try:
        validate_configuration(config)
        template = str(config["ENRICHMENT_URL_TEMPLATE"])
        allowed = _allowed_hosts(config)
        delay = max(0.0, float(config.get("ENRICHMENT_DELAY_SECONDS") or 0))
        con.execute("UPDATE enrichment_jobs SET status='running',updated_at=? WHERE id=?", (utcnow(), job_id))
        con.commit()
        items = con.execute(
            """SELECT i.id,i.product_code,p.designation FROM enrichment_job_items i
               JOIN products p ON p.code=i.product_code WHERE i.job_id=? ORDER BY i.id""",
            (job_id,),
        ).fetchall()
        for index, item in enumerate(items, 1):
            url = template.format(code=quote(item["product_code"], safe=""), designation=quote(item["designation"], safe=""))
            parsed = urlparse(url)
            if parsed.hostname is None or parsed.hostname.lower() not in allowed:
                raise EnrichmentConfigurationError("La source calculée n'appartient pas à la liste des hôtes autorisés.")
            con.execute("UPDATE enrichment_job_items SET status='running',error=NULL WHERE id=?", (item["id"],))
            con.commit()
            try:
                response = session.get(url, timeout=(5, 20), headers={"Accept": "application/json", "User-Agent": "IAQuote/0.4.11.4"})
                if response.status_code in {403, 429}:
                    raise RuntimeError(f"Refus réseau HTTP {response.status_code}; tâche suspendue.")
                if response.status_code == 404:
                    con.execute("UPDATE enrichment_job_items SET status='not_found',error=? WHERE id=?", ("Aucune fiche distante trouvée.", item["id"]))
                    con.execute("UPDATE enrichment_jobs SET processed_items=?,updated_at=? WHERE id=?", (index, utcnow(), job_id))
                    con.commit()
                    continue
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise ValueError("La source n'a pas renvoyé un objet JSON.")
                technical = _technical_payload(payload)
                if not technical:
                    raise ValueError("La source n'a renvoyé aucune caractéristique technique.")
                now = utcnow()
                con.execute(
                    "UPDATE products SET technical_json=?,external_status='verified',updated_at=? WHERE code=?",
                    (json.dumps(technical, ensure_ascii=False), now, item["product_code"]),
                )
                con.execute(
                    """INSERT INTO enrichments(product_code,status,confidence,source_url,payload_json,created_at)
                       VALUES(?,'verified',?,?,?,?)""",
                    (item["product_code"], payload.get("confidence"), url, json.dumps(payload, ensure_ascii=False), now),
                )
                persist_qualification(con, item["product_code"])
                con.execute("UPDATE enrichment_job_items SET status='completed',error=NULL WHERE id=?", (item["id"],))
                con.execute("UPDATE enrichment_jobs SET processed_items=?,updated_at=? WHERE id=?", (index, now, job_id))
                con.commit()
            except (requests.ConnectionError, requests.Timeout) as exc:
                raise RuntimeError(f"Accès réseau indisponible; tâche suspendue : {exc}") from exc
            except (requests.HTTPError, ValueError, json.JSONDecodeError) as exc:
                con.execute("UPDATE enrichment_job_items SET status='error',error=? WHERE id=?", (str(exc)[:500], item["id"]))
                con.execute("UPDATE enrichment_jobs SET processed_items=?,updated_at=? WHERE id=?", (index, utcnow(), job_id))
                con.commit()
            if delay and index < len(items):
                time.sleep(delay)
        con.execute("UPDATE enrichment_jobs SET status='completed',updated_at=? WHERE id=?", (utcnow(), job_id))
        con.commit()
    except Exception as exc:
        con.rollback()
        con.execute("UPDATE enrichment_jobs SET status='suspended',updated_at=? WHERE id=?", (utcnow(), job_id))
        con.execute(
            """UPDATE enrichment_job_items SET status='suspended',error=?
               WHERE job_id=? AND status IN ('pending','running')""",
            (str(exc)[:500], job_id),
        )
        con.commit()
    finally:
        session.close()
        con.close()
