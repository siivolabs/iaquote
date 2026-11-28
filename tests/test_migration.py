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
