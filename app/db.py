from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

try:
    from flask import current_app, g
except ImportError:  # Allows offline migration checks before runtime dependencies are installed.
    current_app = None
    class _LocalState:
        pass
    g = _LocalState()

SCHEMA_VERSION = 6

PRODUCT_COLUMNS: dict[str, str] = {
    "code": "TEXT PRIMARY KEY",
    "family_code": "TEXT DEFAULT ''",
    "designation": "TEXT NOT NULL DEFAULT ''",
    "category": "TEXT DEFAULT ''",
    "brand": "TEXT DEFAULT ''",
    "reference_type": "TEXT DEFAULT ''",
    "purchase_price_ht": "REAL",
    "margin_ht": "REAL",
    "margin_rate": "REAL",
    "crossed_price": "REAL",
    "sale_price_ttc": "REAL",
    "stock_central": "INTEGER NOT NULL DEFAULT 0",
    "stock_shop": "INTEGER NOT NULL DEFAULT 0",
    "orders_pending": "INTEGER NOT NULL DEFAULT 0",
    "obsolete": "INTEGER NOT NULL DEFAULT 0",
    "sales_7d": "INTEGER NOT NULL DEFAULT 0",
    "sales_14d": "INTEGER NOT NULL DEFAULT 0",
    "sales_28d": "INTEGER NOT NULL DEFAULT 0",
    "representative": "TEXT DEFAULT ''",
    "source_updated_at": "TEXT",
    "imported_at": "TEXT",
    "price": "REAL",
    "stock": "INTEGER NOT NULL DEFAULT 0",
    "active": "INTEGER NOT NULL DEFAULT 1",
    "created_at": "TEXT",
    "updated_at": "TEXT",
    "article_type": "TEXT NOT NULL DEFAULT 'hardware'",
    "type_source": "TEXT NOT NULL DEFAULT 'automatic'",
    "technical_json": "TEXT NOT NULL DEFAULT '{}'",
    "technical_manual_json": "TEXT NOT NULL DEFAULT '{}'",
    "knowledge_text": "TEXT NOT NULL DEFAULT ''",
    "commercial_status": "TEXT NOT NULL DEFAULT 'active'",
    "external_status": "TEXT NOT NULL DEFAULT 'unknown'",
    "technical_confidence": "TEXT NOT NULL DEFAULT 'unknown'",
    "enrichment_enabled": "INTEGER NOT NULL DEFAULT 1",
    "image_url": "TEXT NOT NULL DEFAULT ''",
    "manual_fields_json": "TEXT NOT NULL DEFAULT '[]'",
    "csv_managed": "INTEGER NOT NULL DEFAULT 1",
    "vat_rate": "REAL NOT NULL DEFAULT 20.0",
    "currency": "TEXT NOT NULL DEFAULT 'EUR'",
}


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    return con


def get_db() -> sqlite3.Connection:
    if current_app is None:
        raise RuntimeError("Flask doit être installé pour utiliser le contexte web.")
    if not hasattr(g, "db"):
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_error=None) -> None:
    con = getattr(g, "db", None)
    if con is not None:
        con.close()
        try:
            delattr(g, "db")
        except AttributeError:
            pass


@contextmanager
def transaction(path: str):
    con = connect(path)
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def table_columns(con: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}


def _ensure_columns(con: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    existing = table_columns(con, table)
    for name, declaration in columns.items():
        if name not in existing:
            con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {declaration}')


def _safe_json(value, default):
    try:
        parsed = json.loads(value or "")
        return parsed
    except (TypeError, ValueError):
        return default


def _classify_existing(designation: str, category: str) -> str:
    text = f"{designation} {category}".lower()
    if any(x in text for x in ("pack ", "bundle", "forfait")):
        return "pack"
    if any(x in text for x in ("montage", "installation", "mise à jour", "mise a jour", "diagnostic", "prestation", "service")):
        return "service"
    if any(x in text for x in ("windows", "licence", "license", "antivirus", "office", "logiciel", "software")):
        return "software"
    return "hardware"


def _migrate_existing_enrichment(con: sqlite3.Connection) -> None:
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in ("product_enrichments", "enrichments", "product_specs"):
        if table not in tables:
            continue
        cols = table_columns(con, table)
        code_col = next((x for x in ("product_code", "code", "article_code") if x in cols), None)
        json_col = next((x for x in ("technical_json", "data_json", "specs_json", "payload", "data") if x in cols), None)
        status_col = next((x for x in ("status", "enrichment_status") if x in cols), None)
        if not code_col or not json_col:
            continue
        query = f'SELECT "{code_col}", "{json_col}"' + (f', "{status_col}"' if status_col else "") + f' FROM "{table}"'
        for row in con.execute(query):
            payload = _safe_json(row[1], {})
            if isinstance(payload, dict) and payload:
                status = str(row[2]) if status_col else "verified"
                con.execute(
                    """UPDATE products SET technical_json=CASE WHEN technical_json IN ('','{}') THEN ? ELSE technical_json END,
                       external_status=CASE WHEN external_status='unknown' THEN ? ELSE external_status END,
                       technical_confidence=CASE WHEN technical_confidence='unknown' THEN 'enriched' ELSE technical_confidence END
                       WHERE code=?""",
                    (json.dumps(payload, ensure_ascii=False), status, row[0]),
                )


def init_database(path: str) -> None:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    with transaction(path) as con:
        con.execute("CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS products (code TEXT PRIMARY KEY, designation TEXT NOT NULL DEFAULT '')")
        product_columns_before = table_columns(con, "products")
        article_type_was_missing = "article_type" not in product_columns_before
        _ensure_columns(con, "products", PRODUCT_COLUMNS)
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS pack_items (
              pack_code TEXT NOT NULL,
              item_code TEXT NOT NULL,
              quantity REAL NOT NULL DEFAULT 1,
              PRIMARY KEY(pack_code,item_code),
              FOREIGN KEY(pack_code) REFERENCES products(code) ON DELETE CASCADE,
              FOREIGN KEY(item_code) REFERENCES products(code) ON DELETE RESTRICT
            );
            CREATE TABLE IF NOT EXISTS quote_requests_v4 (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              client_name TEXT NOT NULL DEFAULT '',
              needs TEXT NOT NULL,
              budget_ttc REAL,
              constraints_text TEXT NOT NULL DEFAULT '',
              status TEXT NOT NULL DEFAULT 'draft',
              selected_proposal_id INTEGER,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS proposals_v4 (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              quote_id INTEGER NOT NULL,
              parent_id INTEGER,
              variant_type TEXT NOT NULL DEFAULT 'main',
              title TEXT NOT NULL,
              summary TEXT NOT NULL DEFAULT '',
              arguments_json TEXT NOT NULL DEFAULT '[]',
              total_ttc REAL NOT NULL DEFAULT 0,
              revenue_ht REAL NOT NULL DEFAULT 0,
              purchase_total_ht REAL,
              gross_margin_ht REAL,
              markup_rate REAL,
              margin_rate REAL,
              compatibility_status TEXT NOT NULL DEFAULT 'warning',
              compatibility_json TEXT NOT NULL DEFAULT '[]',
              ai_status TEXT NOT NULL DEFAULT 'fallback',
              selected INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              FOREIGN KEY(quote_id) REFERENCES quote_requests_v4(id) ON DELETE CASCADE,
              FOREIGN KEY(parent_id) REFERENCES proposals_v4(id) ON DELETE SET NULL
            );
            CREATE TABLE IF NOT EXISTS proposal_lines_v4 (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              proposal_id INTEGER NOT NULL,
              product_code TEXT NOT NULL,
              designation TEXT NOT NULL,
              article_type TEXT NOT NULL,
              quantity REAL NOT NULL DEFAULT 1,
              unit_sale_ttc REAL NOT NULL DEFAULT 0,
              unit_purchase_ht REAL,
              vat_rate REAL NOT NULL DEFAULT 20,
              line_total_ttc REAL NOT NULL DEFAULT 0,
              line_purchase_ht REAL,
              stock_shop INTEGER NOT NULL DEFAULT 0,
              stock_central INTEGER NOT NULL DEFAULT 0,
              included_by_pack TEXT,
              position INTEGER NOT NULL DEFAULT 0,
              technical_json TEXT NOT NULL DEFAULT '{}',
              knowledge_text TEXT NOT NULL DEFAULT '',
              image_url TEXT NOT NULL DEFAULT '',
              FOREIGN KEY(proposal_id) REFERENCES proposals_v4(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS enrichment_jobs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              status TEXT NOT NULL DEFAULT 'queued',
              total INTEGER NOT NULL DEFAULT 0,
              processed INTEGER NOT NULL DEFAULT 0,
              verified INTEGER NOT NULL DEFAULT 0,
              review INTEGER NOT NULL DEFAULT 0,
              failed INTEGER NOT NULL DEFAULT 0,
              block_reason TEXT,
              block_message TEXT,
              resume_not_before TEXT,
              requests_in_run INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              started_at TEXT,
              finished_at TEXT,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS enrichment_job_items (
              job_id INTEGER NOT NULL,
              product_code TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'pending',
              attempts INTEGER NOT NULL DEFAULT 0,
              error TEXT,
              started_at TEXT,
              finished_at TEXT,
              processed_at TEXT,
              PRIMARY KEY(job_id,product_code),
              FOREIGN KEY(job_id) REFERENCES enrichment_jobs(id) ON DELETE CASCADE,
              FOREIGN KEY(product_code) REFERENCES products(code) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_products_designation ON products(designation);
            CREATE INDEX IF NOT EXISTS idx_products_type ON products(article_type);
            CREATE INDEX IF NOT EXISTS idx_proposals_quote ON proposals_v4(quote_id);
            CREATE INDEX IF NOT EXISTS idx_lines_proposal ON proposal_lines_v4(proposal_id);
            """
        )
        _ensure_columns(con, "enrichment_jobs", {
            "total": "INTEGER NOT NULL DEFAULT 0", "processed": "INTEGER NOT NULL DEFAULT 0",
            "verified": "INTEGER NOT NULL DEFAULT 0", "review": "INTEGER NOT NULL DEFAULT 0",
            "failed": "INTEGER NOT NULL DEFAULT 0", "block_reason": "TEXT", "block_message": "TEXT",
            "resume_not_before": "TEXT", "requests_in_run": "INTEGER NOT NULL DEFAULT 0",
            "created_at": "TEXT", "started_at": "TEXT", "finished_at": "TEXT", "updated_at": "TEXT",
        })
        _ensure_columns(con, "enrichment_job_items", {
            "status": "TEXT NOT NULL DEFAULT 'pending'", "attempts": "INTEGER NOT NULL DEFAULT 0",
            "error": "TEXT", "started_at": "TEXT", "finished_at": "TEXT", "processed_at": "TEXT",
        })
        now = utcnow()
        rows = con.execute(
            "SELECT code,designation,category,obsolete,article_type,type_source,commercial_status,created_at FROM products"
        ).fetchall()
        for row in rows:
            # Les colonnes ajoutées à une base 0.3.x reçoivent la valeur par défaut
            # « hardware ». Reclasser uniquement pendant la migration qui crée
            # cette colonne permet de reconnaître les logiciels et prestations
            # historiques sans réinterpréter les choix d'une base 0.4.x.
            article_type = (
                _classify_existing(row["designation"], row["category"])
                if article_type_was_missing
                else (row["article_type"] or _classify_existing(row["designation"], row["category"]))
            )
            commercial = "obsolete" if row["obsolete"] else (row["commercial_status"] or "active")
            con.execute(
                """UPDATE products SET article_type=?, commercial_status=?, created_at=COALESCE(created_at,?),
                   updated_at=COALESCE(updated_at,?), stock=COALESCE(stock_shop,0),
                   price=COALESCE(sale_price_ttc,price,0), sale_price_ttc=COALESCE(sale_price_ttc,price,0)
                   WHERE code=?""",
                (article_type, commercial, now, now, row["code"]),
            )
        _migrate_existing_enrichment(con)
        con.execute("INSERT OR REPLACE INTO schema_meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
        con.execute("INSERT OR REPLACE INTO schema_meta(key,value) VALUES('app_version','0.4.1')")
