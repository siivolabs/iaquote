import sqlite3

from app.db import init_database


def test_migration_is_additive_and_preserves_ids(tmp_path):
    path=tmp_path/'legacy.sqlite'
    con=sqlite3.connect(path)
    con.execute('CREATE TABLE products (code TEXT PRIMARY KEY, designation TEXT NOT NULL, category TEXT NOT NULL DEFAULT "")')
    con.execute('INSERT INTO products(code,designation,category) VALUES("HIST-42","Article historique","Legacy")')
    con.execute('CREATE TABLE legacy_quotes (id INTEGER PRIMARY KEY, payload TEXT)')
    con.execute('INSERT INTO legacy_quotes VALUES(987,"intact")'); con.commit(); con.close()
    init_database(str(path)); init_database(str(path))
    con=sqlite3.connect(path)
    assert con.execute('SELECT code,designation FROM products').fetchone()==('HIST-42','Article historique')
    assert con.execute('SELECT id,payload FROM legacy_quotes').fetchone()==(987,'intact')
    assert con.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0]=='12'
    assert con.execute("SELECT COUNT(*) FROM iaquote_schema_migrations WHERE version=12").fetchone()[0]==1
    assert con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='generation_events_v4'").fetchone()[0]==1
    run_columns={row[1] for row in con.execute('PRAGMA table_info("generation_runs_v4")')}
    assert {'prompt_chars','prompt_tokens','completion_tokens','model_calls'} <= run_columns
    qualification_columns={row[1] for row in con.execute('PRAGMA table_info("qualification_runs")')}
    assert {'not_applicable_items','identified_items'} <= qualification_columns
    product_columns={row[1] for row in con.execute('PRAGMA table_info("products")')}
    assert {'functional_family','identification_status','identification_source'} <= product_columns
    con.close()