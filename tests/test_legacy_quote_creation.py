from __future__ import annotations

import importlib.util
import json
import sqlite3

import pytest

from app import create_app
from app.db import connect, init_database
from app.services.proposals import create_quote, generate_proposal, get_proposal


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
        CREATE TABLE quote_requests_v4 (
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
        CREATE TABLE proposals_v4 (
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
            FOREIGN KEY(quote_id) REFERENCES quote_requests_v4(id)
        );
        CREATE TABLE proposal_lines_v4 (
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
            FOREIGN KEY(proposal_id) REFERENCES proposals_v4(id)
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
    con.execute(
        """INSERT INTO quote_requests_v4(
               id,client_name,needs,budget_ttc,constraints_text,status,selected_proposal_id,created_at,updated_at
           ) VALUES(7,'Client historique','Demande V0.4 intacte',500,'aucune','generated',11,?,?)""",
        (timestamp, timestamp),
    )
    con.execute(
        """INSERT INTO proposals_v4(
               id,quote_id,title,summary,total_ttc,revenue_ht,selected,created_at
           ) VALUES(11,7,'Proposition historique','Intacte',100,83.33,1,?)""",
        (timestamp,),
    )
    con.execute(
        """INSERT INTO proposal_lines_v4(
               id,proposal_id,product_code,designation,article_type,quantity,unit_sale_ttc,
               line_total_ttc,stock_shop,stock_central,position
           ) VALUES(21,11,'HIST-001','Produit historique 1','hardware',1,100,100,1,0,0)"""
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
    assert request_id == 8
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
    request_row = con.execute("SELECT * FROM quote_requests_v4 WHERE id=8").fetchone()
    assert request_row["client_name"] == "Mme Martin"
    assert request_row["needs"] == "PC pour Fortnite et Roblox"
    assert request_row["constraints_text"] == "processeur AMD"
    assert con.execute("SELECT title FROM proposals_v4 WHERE id=11").fetchone()[0] == "Proposition historique"
    assert con.execute("SELECT designation FROM proposal_lines_v4 WHERE id=21").fetchone()[0] == "Produit historique 1"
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
    assert con.execute("SELECT COUNT(*) FROM quote_requests_v4").fetchone()[0] == 2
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


def _seed_complete_amd_catalogue(con):
    rows = [
        ("CPU-AMD", "AMD Ryzen 5 7600", "Processeurs", "AMD", 229, 130, {"socket": "AM5"}),
        ("MB-AM5", "MSI B650M", "Carte mère", "MSI", 149, 90, {"socket": "AM5", "memory_type": "DDR5"}),
        ("RAM-32", "Kingston 32 Go DDR5", "Mémoire RAM", "Kingston", 89, 50, {"memory_type": "DDR5"}),
        ("SSD-1T", "Crucial SSD NVMe 1 To", "Stockage", "Crucial", 69, 38, {}),
        ("GPU-4060", "NVIDIA GeForce RTX 4060", "Carte graphique", "MSI", 329, 230, {"recommended_psu_w": 550}),
        ("PSU-650", "Corsair Alimentation 650 W", "Alimentation", "Corsair", 79, 48, {"wattage": 650}),
        ("CASE-M", "Boîtier micro ATX", "Boîtier", "Fox", 59, 30, {}),
    ]
    for code, designation, category, brand, sale, purchase, technical in rows:
        con.execute("""INSERT INTO products(
                code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,
                stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at,imported_at
            ) VALUES(?,?,?,'hardware',?,?,?,?,?,'active',?,1,'now','now','now')""",
            (code, designation, category, brand, sale, purchase, 2, 10, json.dumps(technical)))
    con.commit()
    return [row[0] for row in rows]


def _valid_answer(codes):
    return {
        "title": "PC gaming AMD équilibré",
        "summary": "Configuration complète et contrôlée.",
        "arguments": ["Processeur AMD demandé.", "Composants disponibles.", "Budget contrôlé."],
        "lines": [{"code": code, "quantity": 1} for code in codes],
    }


def test_full_historical_quote_to_proposal_preserves_relationships_and_snapshots(tmp_path, monkeypatch):
    path = str(tmp_path / "historical-full.sqlite")
    _create_historical_database(path)
    init_database(path)
    con = connect(path)
    codes = _seed_complete_amd_catalogue(con)
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: _valid_answer(codes))

    quote_id, request_id = create_quote(con, "Mme Martin", "PC Fortnite Roblox", 1200, "processeur AMD")
    proposal_id, meta = generate_proposal(
        con,
        {"OLLAMA_CORRECTION_ATTEMPTS": 2, "GENERATION_CANDIDATES_PER_ROLE": 18},
        quote_id,
        "PC Fortnite Roblox",
        1200,
        "processeur AMD",
        request_id=request_id,
    )
    con.commit()

    assert (quote_id, request_id, proposal_id) == (42, 8, 12)
    proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=12").fetchone()
    assert proposal["quote_id"] == 8  # Historical FK targets quote_requests_v4.id, not quotes.id.
    request_row = con.execute("SELECT * FROM quote_requests_v4 WHERE id=8").fetchone()
    assert request_row["selected_proposal_id"] == 12 and request_row["status"] == "generated"
    assert con.execute("SELECT title FROM proposals_v4 WHERE id=11").fetchone()[0] == "Proposition historique"
    assert con.execute("SELECT COUNT(*) FROM proposal_lines_v4 WHERE proposal_id=12").fetchone()[0] == 7
    snapshot = con.execute("SELECT * FROM proposal_lines_v4 WHERE proposal_id=12 ORDER BY position LIMIT 1").fetchone()
    assert snapshot["designation"] and snapshot["article_type"] == "hardware"
    assert snapshot["unit_sale_ttc"] > 0 and snapshot["technical_json"]
    quote, loaded, lines = get_proposal(con, 12)
    assert quote["needs"] == "PC Fortnite Roblox"
    assert loaded["ai_status"] == "ok" and meta["attempts"] == 1
    assert all(line["designation_snapshot"] and line["sale_price_ttc"] > 0 for line in lines)
    con.close()


@pytest.mark.skipif(importlib.util.find_spec("flask") is None, reason="Flask absent de l'environnement local minimal")
def test_http_generation_completes_on_exact_historical_schema(tmp_path, monkeypatch):
    path = str(tmp_path / "historical-http-full.sqlite")
    _create_historical_database(path)
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": path,
        "OLLAMA_MODEL": "qwen3:32b",
        "OLLAMA_CORRECTION_ATTEMPTS": 2,
        "GENERATION_CANDIDATES_PER_ROLE": 18,
    })
    con = connect(path)
    codes = _seed_complete_amd_catalogue(con)
    con.close()
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: _valid_answer(codes))

    class ImmediateThread:
        def __init__(self, target, args=(), kwargs=None, **unused):
            self.target = target
            self.args = args
            self.kwargs = kwargs or {}

        def start(self):
            self.target(*self.args, **self.kwargs)

    monkeypatch.setattr("app.routes.threading.Thread", ImmediateThread)
    client = app.test_client()
    response = client.post("/api/generations", json={
        "customer_name": "Mme Martin",
        "needs": "PC Fortnite Roblox",
        "budget_ttc": 1200,
        "constraints": "processeur AMD",
    })
    assert response.status_code == 202 and response.is_json
    queued = response.get_json()
    status = client.get(f"/api/generations/{queued['id']}")
    assert status.status_code == 200
    completed = status.get_json()
    assert completed["status"] == "completed" and completed["proposal_id"] == 12
    seller = client.get(completed["result_url"])
    assert seller.status_code == 200
    assert b"PC gaming AMD" in seller.data

    con = connect(path)
    assert con.execute("SELECT quote_id FROM proposals_v4 WHERE id=12").fetchone()[0] == 8
    assert con.execute("SELECT selected_proposal_id FROM quote_requests_v4 WHERE id=8").fetchone()[0] == 12
    con.close()