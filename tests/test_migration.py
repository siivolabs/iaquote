from __future__ import annotations

import sqlite3

from app.db import connect, init_database, table_columns


def test_v034_schema_is_migrated_without_data_loss(tmp_path):
    path = tmp_path / "legacy.sqlite"
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE products(code TEXT PRIMARY KEY,family_code TEXT,designation TEXT,category TEXT,brand TEXT,
      reference_type TEXT,purchase_price_ht REAL,margin_ht REAL,margin_rate REAL,crossed_price REAL,sale_price_ttc REAL,
      stock_central INTEGER,stock_shop INTEGER,orders_pending INTEGER,obsolete INTEGER,sales_7d INTEGER,sales_14d INTEGER,
      sales_28d INTEGER,representative TEXT,source_updated_at TEXT,imported_at TEXT,price REAL,stock INTEGER,active INTEGER,
      created_at TEXT,updated_at TEXT)""")
    con.execute("INSERT INTO products(code,designation,category,sale_price_ttc,stock_central,stock_shop,stock,active) VALUES('S0112006','Ryzen 7 5700X','Processeur',189.95,2889,0,2889,1)")
    con.commit(); con.close()
    init_database(str(path))
    con = connect(str(path)); row = con.execute("SELECT * FROM products WHERE code='S0112006'").fetchone()
    assert row["stock_shop"] == 0 and row["stock_central"] == 2889
    assert row["stock"] == 0
    assert row["sale_price_ttc"] == 189.95
    assert row["article_type"] == "hardware"
    assert {"technical_json", "knowledge_text", "commercial_status"}.issubset(table_columns(con, "products"))
    assert con.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0] == "6"


def test_v033_database_is_reused_with_enrichments_and_quotes(tmp_path):
    path = tmp_path / "legacy-v033.sqlite"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE products (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          code TEXT NOT NULL UNIQUE,
          designation TEXT NOT NULL,
          category TEXT DEFAULT '',
          price REAL DEFAULT 0,
          stock INTEGER DEFAULT 0,
          active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          sale_price_ttc REAL,
          purchase_price_ht REAL,
          stock_central INTEGER DEFAULT 0,
          stock_shop INTEGER DEFAULT 0,
          obsolete INTEGER DEFAULT 0
        );
        CREATE TABLE enrichments (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          product_code TEXT NOT NULL UNIQUE,
          source_url TEXT NOT NULL DEFAULT '',
          source_title TEXT,
          status TEXT NOT NULL DEFAULT 'review',
          confidence REAL NOT NULL DEFAULT 0,
          specs_json TEXT NOT NULL DEFAULT '{}',
          raw_summary TEXT,
          validation_note TEXT,
          error TEXT,
          checked_at TEXT,
          fetched_at TEXT,
          verified_at TEXT,
          updated_at TEXT NOT NULL,
          FOREIGN KEY(product_code) REFERENCES products(code)
        );
        CREATE TABLE enrichment_jobs (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          status TEXT NOT NULL DEFAULT 'pending', total INTEGER NOT NULL DEFAULT 0,
          processed INTEGER NOT NULL DEFAULT 0, verified INTEGER NOT NULL DEFAULT 0,
          review INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, updated_at TEXT NOT NULL
        );
        CREATE TABLE enrichment_job_items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          job_id INTEGER NOT NULL, product_code TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', error TEXT, attempts INTEGER NOT NULL DEFAULT 0,
          started_at TEXT, finished_at TEXT, UNIQUE(job_id, product_code)
        );
        CREATE TABLE quotes (
          id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT DEFAULT '',
          kind TEXT NOT NULL DEFAULT 'desktop', status TEXT NOT NULL DEFAULT 'draft',
          total REAL NOT NULL DEFAULT 0, items_json TEXT NOT NULL DEFAULT '[]',
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE iaquote_schema_migrations (
          version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL
        );
        """
    )
    timestamp = "2026-11-24T20:00:00+00:00"
    con.executemany(
        """INSERT INTO products
           (code,designation,category,price,stock,active,created_at,updated_at,
            sale_price_ttc,purchase_price_ht,stock_central,stock_shop,obsolete)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [
            ("CPU-OLD", "Processeur historique", "Processeur", 189.95, 2889, 1, timestamp, timestamp, 189.95, 128.30, 2889, 0, 0),
            ("WIN-11", "Licence Windows 11 Pro", "Logiciel", 199.95, 0, 1, timestamp, timestamp, 199.95, 120.0, 0, 0, 0),
            ("SERV-MONT", "Montage PC", "Prestation", 79.0, 0, 1, timestamp, timestamp, 79.0, None, 0, 0, 0),
        ],
    )
    con.execute(
        """INSERT INTO enrichments
           (product_code,status,confidence,specs_json,updated_at)
           VALUES('CPU-OLD','verified',0.97,'{"socket":"AM4","tdp":"65 W"}',?)""",
        (timestamp,),
    )
    con.execute(
        """INSERT INTO quotes(customer_name,kind,status,total,items_json,created_at,updated_at)
           VALUES('Client historique','desktop','draft',189.95,'[{"code":"CPU-OLD"}]',?,?)""",
        (timestamp, timestamp),
    )
    con.commit()
    con.close()

    init_database(str(path))
    init_database(str(path))  # L'idempotence est indispensable aux redémarrages Docker.

    con = connect(str(path))
    cpu = con.execute("SELECT * FROM products WHERE code='CPU-OLD'").fetchone()
    windows = con.execute("SELECT * FROM products WHERE code='WIN-11'").fetchone()
    service = con.execute("SELECT * FROM products WHERE code='SERV-MONT'").fetchone()

    assert cpu["stock_shop"] == 0 and cpu["stock_central"] == 2889 and cpu["stock"] == 0
    assert cpu["sale_price_ttc"] == 189.95 and cpu["purchase_price_ht"] == 128.30
    assert cpu["technical_json"] == '{"socket": "AM4", "tdp": "65 W"}'
    assert cpu["external_status"] == "verified"
    assert windows["article_type"] == "software"
    assert service["article_type"] == "service"
    assert con.execute("SELECT COUNT(*) FROM quotes").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM enrichments").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 3
    assert {"quote_requests_v4", "proposals_v4", "pack_items"}.issubset(
        {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    )
    assert con.execute("SELECT value FROM schema_meta WHERE key='app_version'").fetchone()[0] == "0.4.1"
