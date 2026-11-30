from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str) -> sqlite3.Connection:
    parent = Path(path).expanduser().resolve().parent
    parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA journal_mode=WAL")
    return con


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


def _columns(con: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in con.execute(f'PRAGMA table_info("{table}")')}


def _add_column(con: sqlite3.Connection, table: str, definition: str) -> None:
    name = definition.split()[0]
    if name not in _columns(con, table):
        con.execute(f'ALTER TABLE "{table}" ADD COLUMN {definition}')


SCHEMA = """
CREATE TABLE IF NOT EXISTS iaquote_schema_migrations (
  version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_meta (
  key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
  code TEXT PRIMARY KEY,
  designation TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT '',
  article_type TEXT NOT NULL DEFAULT 'hardware',
  brand TEXT,
  price REAL,
  sale_price_ttc REAL,
  purchase_price_ht REAL,
  stock_shop REAL NOT NULL DEFAULT 0,
  stock_central REAL NOT NULL DEFAULT 0,
  sales_28d REAL NOT NULL DEFAULT 0,
  commercial_status TEXT NOT NULL DEFAULT 'active',
  external_status TEXT,
  technical_json TEXT NOT NULL DEFAULT '{}',
  manual_technical_json TEXT NOT NULL DEFAULT '{}',
  normalized_technical_json TEXT NOT NULL DEFAULT '{}',
  qualification_status TEXT NOT NULL DEFAULT 'unqualified',
  qualification_issues_json TEXT NOT NULL DEFAULT '[]',
  qualification_confidence REAL,
  qualification_source_hash TEXT,
  qualified_at TEXT,
  functional_family TEXT,
  identification_status TEXT NOT NULL DEFAULT 'unidentified',
  identification_source TEXT,
  knowledge_text TEXT NOT NULL DEFAULT '',
  image_url TEXT,
  active INTEGER NOT NULL DEFAULT 1,
  type_manually_set INTEGER NOT NULL DEFAULT 0,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  customer_name TEXT,
  status TEXT NOT NULL DEFAULT 'draft',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quote_requests_v4 (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  quote_id INTEGER NOT NULL,
  customer_name TEXT,
  needs TEXT NOT NULL,
  budget_ttc REAL,
  constraints TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  FOREIGN KEY(quote_id) REFERENCES quotes(id)
);
CREATE TABLE IF NOT EXISTS proposals_v4 (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  quote_id INTEGER NOT NULL,
  parent_id INTEGER,
  variant_type TEXT NOT NULL DEFAULT 'main',
  title TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '',
  arguments_json TEXT NOT NULL DEFAULT '[]',
  total_ttc REAL,
  revenue_ht REAL,
  purchase_total_ht REAL,
  gross_margin_ht REAL,
  markup_rate REAL,
  margin_rate REAL,
  compatibility_status TEXT NOT NULL DEFAULT 'unknown',
  compatibility_json TEXT NOT NULL DEFAULT '[]',
  ai_status TEXT NOT NULL DEFAULT 'ok',
  selected INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  FOREIGN KEY(quote_id) REFERENCES quotes(id),
  FOREIGN KEY(parent_id) REFERENCES proposals_v4(id)
);
CREATE TABLE IF NOT EXISTS proposal_lines_v4 (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  proposal_id INTEGER NOT NULL,
  product_code TEXT NOT NULL,
  quantity REAL NOT NULL DEFAULT 1,
  designation_snapshot TEXT,
  sale_price_ttc REAL,
  purchase_price_ht REAL,
  line_total_ttc REAL,
  FOREIGN KEY(proposal_id) REFERENCES proposals_v4(id),
  FOREIGN KEY(product_code) REFERENCES products(code)
);
CREATE TABLE IF NOT EXISTS pack_items (
  pack_code TEXT NOT NULL,
  item_code TEXT NOT NULL,
  quantity REAL NOT NULL DEFAULT 1,
  PRIMARY KEY(pack_code,item_code)
);
CREATE TABLE IF NOT EXISTS enrichments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_code TEXT NOT NULL,
  status TEXT NOT NULL,
  confidence REAL,
  source_url TEXT,
  payload_json TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enrichment_jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL,
  total_items INTEGER NOT NULL DEFAULT 0,
  processed_items INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enrichment_job_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL,
  product_code TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  error TEXT,
  FOREIGN KEY(job_id) REFERENCES enrichment_jobs(id)
);
CREATE TABLE IF NOT EXISTS qualification_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL,
  total_items INTEGER NOT NULL DEFAULT 0,
  qualified_items INTEGER NOT NULL DEFAULT 0,
  review_items INTEGER NOT NULL DEFAULT 0,
  insufficient_items INTEGER NOT NULL DEFAULT 0,
  not_applicable_items INTEGER NOT NULL DEFAULT 0,
  identified_items INTEGER NOT NULL DEFAULT 0,
  error_items INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS generation_runs_v4 (
  id TEXT PRIMARY KEY,
  quote_id INTEGER,
  proposal_id INTEGER,
  status TEXT NOT NULL,
  stage TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0,
  model TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  candidate_count INTEGER NOT NULL DEFAULT 0,
  validation_errors_json TEXT NOT NULL DEFAULT '[]',
  error_type TEXT,
  error_message TEXT,
  duration_ms INTEGER,
  prompt_chars INTEGER NOT NULL DEFAULT 0,
  prompt_tokens INTEGER NOT NULL DEFAULT 0,
  completion_tokens INTEGER NOT NULL DEFAULT 0,
  model_calls INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(quote_id) REFERENCES quotes(id),
  FOREIGN KEY(proposal_id) REFERENCES proposals_v4(id)
);
CREATE TABLE IF NOT EXISTS generation_events_v4 (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT NOT NULL,
  stage TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0,
  level TEXT NOT NULL DEFAULT 'info',
  message TEXT NOT NULL,
  detail_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  FOREIGN KEY(run_id) REFERENCES generation_runs_v4(id) ON DELETE CASCADE
);
"""


def init_database(path: str) -> None:
    with transaction(path) as con:
        con.executescript(SCHEMA)
        # Add only missing columns when an intact 0.3/0.4 database is reused.
        product_columns = [
            "article_type TEXT NOT NULL DEFAULT 'hardware'", "brand TEXT", "price REAL",
            "sale_price_ttc REAL", "purchase_price_ht REAL", "stock_shop REAL NOT NULL DEFAULT 0",
            "stock_central REAL NOT NULL DEFAULT 0", "sales_28d REAL NOT NULL DEFAULT 0",
            "commercial_status TEXT NOT NULL DEFAULT 'active'", "external_status TEXT",
            "technical_json TEXT NOT NULL DEFAULT '{}'", "manual_technical_json TEXT NOT NULL DEFAULT '{}'",
            "normalized_technical_json TEXT NOT NULL DEFAULT '{}'", "qualification_status TEXT NOT NULL DEFAULT 'unqualified'",
            "qualification_issues_json TEXT NOT NULL DEFAULT '[]'", "qualification_confidence REAL",
            "qualification_source_hash TEXT", "qualified_at TEXT", "functional_family TEXT",
            "identification_status TEXT NOT NULL DEFAULT 'unidentified'", "identification_source TEXT",
            "knowledge_text TEXT NOT NULL DEFAULT ''", "image_url TEXT", "active INTEGER NOT NULL DEFAULT 1",
            "type_manually_set INTEGER NOT NULL DEFAULT 0", "created_at TEXT", "updated_at TEXT",
        ]
        for definition in product_columns:
            _add_column(con, "products", definition)
        for definition in (
            "prompt_chars INTEGER NOT NULL DEFAULT 0",
            "prompt_tokens INTEGER NOT NULL DEFAULT 0",
            "completion_tokens INTEGER NOT NULL DEFAULT 0",
            "model_calls INTEGER NOT NULL DEFAULT 0",
        ):
            _add_column(con, "generation_runs_v4", definition)
        _add_column(con, "qualification_runs", "not_applicable_items INTEGER NOT NULL DEFAULT 0")
        _add_column(con, "qualification_runs", "identified_items INTEGER NOT NULL DEFAULT 0")
        con.execute("CREATE INDEX IF NOT EXISTS idx_products_active ON products(active,commercial_status)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_products_qualification ON products(active,qualification_status)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_proposals_quote ON proposals_v4(quote_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_generation_created ON generation_runs_v4(created_at)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_generation_events_run ON generation_events_v4(run_id,id)")
        con.execute("INSERT OR IGNORE INTO iaquote_schema_migrations(version,applied_at) VALUES(8,?)", (utcnow(),))
        con.execute("INSERT OR IGNORE INTO iaquote_schema_migrations(version,applied_at) VALUES(9,?)", (utcnow(),))
        con.execute("INSERT OR IGNORE INTO iaquote_schema_migrations(version,applied_at) VALUES(10,?)", (utcnow(),))
        con.execute("INSERT OR IGNORE INTO iaquote_schema_migrations(version,applied_at) VALUES(11,?)", (utcnow(),))
        con.execute("INSERT OR IGNORE INTO iaquote_schema_migrations(version,applied_at) VALUES(12,?)", (utcnow(),))
        con.execute("INSERT OR REPLACE INTO schema_meta(key,value) VALUES('schema_version','12')")


def health(path: str) -> str:
    con = connect(path)
    try:
        return con.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        con.close()