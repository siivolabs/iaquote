from __future__ import annotations

import importlib.util
import json
import sqlite3

import pytest

from app import create_app
from app.db import connect, init_database
from app.services.proposals import create_quote


def _create_historical_database(path: str) -> None:
    """Create the exact V0.3 quotes constraints that exposed the regression."""
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE products (
            code TEXT PRIMARY KEY,
            designation TEXT NOT NULL,
            category TEXT,
            purchase_price_ht REAL NOT NULL DEFAULT 0,
            sale_price_ttc REAL NOT NULL DEFAULT 0,
            stock_central INTEGER NOT NULL DEFAULT 0,
            stock_shop INTEGER NOT NULL DEFAULT 0,
            sales_28d INTEGER NOT NULL DEFAULT 0,
            imported_at TEXT NOT NULL
        );
        CREATE TABLE quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            client_need TEXT NOT NULL,
            budget_ttc REAL NOT NULL,
            strategy TEXT NOT NULL,
            quote_json TEXT NOT NULL,
            customer_name TEXT DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'desktop',
            status TEXT NOT NULL DEFAULT 'draft',
            total REAL NOT NULL DEFAULT 0,
            items_json TEXT NOT NULL DEFAULT '[]',
            ai_summary TEXT,
            updated_at TEXT
        );
        """
    )
    timestamp = "2026-11-22T20:00:00+00:00"
    con.executemany(
        """INSERT INTO products(
               code,designation,category,sale_price_ttc,stock_shop,imported_at
           ) VALUES(?,?,?,?,?,?)""",
        [
            (f"HIST-{number:03d}", f"Produit historique {number}", "Legacy", 100 + number, number % 4, timestamp)
            for number in range(1, 280)
        ],
    )
    con.execute(
        """INSERT INTO quotes(id,created_at,client_need,budget_ttc,strategy,quote_json)
           VALUES(41,?,?,?,?,?)""",
        (timestamp, "Besoin historique intact", 321.0, "desktop", '{"items": [{"code": "HIST-001"}]}'),
    )
    con.commit()
    con.close()


def test_create_quote_supports_historical_not_null_schema_and_preserves_rows(tmp_path):
    path = str(tmp_path / "historical.sqlite")
    _create_historical_database(path)

    # Guard the fixture itself: it reproduces the production failure caused by
    # the original three-column V0.4.2 INSERT.
    failing = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError, match="quotes.client_need"):
        failing.execute(
            "INSERT INTO quotes(customer_name,status,created_at) VALUES(?,?,?)",
            ("Mme Martin", "draft", "2026-11-29T00:00:00+00:00"),
        )
    failing.close()

    # Startup migration must remain additive and idempotent.
    init_database(path)
    init_database(path)
    con = connect(path)
    quote_id, request_id = create_quote(
        con,
        "Mme Martin",
        "PC pour Fortnite et Roblox",
        1200,
        "processeur AMD",
    )
    con.commit()

    assert quote_id == 42
    assert request_id == 1
    assert con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 279
    historical = con.execute("SELECT * FROM quotes WHERE id=41").fetchone()
    assert historical["client_need"] == "Besoin historique intact"
    assert historical["budget_ttc"] == 321.0
    created = con.execute("SELECT * FROM quotes WHERE id=42").fetchone()
    assert created["client_need"] == "PC pour Fortnite et Roblox"
    assert created["budget_ttc"] == 1200.0
    assert created["strategy"] == "desktop"
    snapshot = json.loads(created["quote_json"])
    assert snapshot["items"] == []
    assert snapshot["request"]["constraints"] == "processeur AMD"
    request_row = con.execute("SELECT * FROM quote_requests_v4 WHERE id=1").fetchone()
    assert request_row["quote_id"] == 42
    assert request_row["customer_name"] == "Mme Martin"
    assert request_row["needs"] == "PC pour Fortnite et Roblox"
    con.close()


@pytest.mark.skipif(importlib.util.find_spec("flask") is None, reason="Flask absent de l'environnement local minimal")
def test_post_generations_returns_json_on_historical_database(tmp_path, monkeypatch):
    path = str(tmp_path / "historical-api.sqlite")
    _create_historical_database(path)
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": path,
            "OLLAMA_MODEL": "qwen3:32b",
        }
    )

    class DeferredThread:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

        def start(self):
            # This regression concerns request persistence, before Ollama runs.
            return None

    monkeypatch.setattr("app.routes.threading.Thread", DeferredThread)
    response = app.test_client().post(
        "/api/generations",
        json={
            "customer_name": "Mme Martin",
            "needs": "PC pour Fortnite et Roblox",
            "budget_ttc": 1200,
            "constraints": "processeur AMD",
        },
    )

    assert response.status_code == 202
    assert response.is_json
    payload = response.get_json()
    assert payload["status"] == "queued"
    assert payload["quote_id"] == 42
    con = connect(path)
    assert con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 279
    assert con.execute("SELECT COUNT(*) FROM quotes").fetchone()[0] == 2
    assert con.execute("SELECT client_need FROM quotes WHERE id=42").fetchone()[0] == "PC pour Fortnite et Roblox"
    run = con.execute("SELECT * FROM generation_runs_v4 WHERE quote_id=42").fetchone()
    assert run["status"] == "queued" and run["progress"] == 2
    con.close()


def test_create_quote_keeps_fresh_v042_schema_unchanged(tmp_path):
    path = str(tmp_path / "fresh.sqlite")
    init_database(path)
    con = connect(path)
    before_columns = [tuple(row) for row in con.execute('PRAGMA table_info("quotes")')]
    quote_id, request_id = create_quote(con, "Client", "Besoin", None, "")
    con.commit()
    after_columns = [tuple(row) for row in con.execute('PRAGMA table_info("quotes")')]

    assert (quote_id, request_id) == (1, 1)
    assert before_columns == after_columns
    quote = con.execute("SELECT * FROM quotes WHERE id=1").fetchone()
    assert quote["customer_name"] == "Client" and quote["status"] == "draft"
    con.close()