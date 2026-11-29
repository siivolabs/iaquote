from __future__ import annotations

import json

import pytest

from app import create_app
from app.db import connect


CATALOGUE = [
    ("CPU-AMD", "AMD Ryzen 5 7600", "Processeurs", "hardware", "AMD", 229, 130, 2, 20, {"socket":"AM5","integrated_graphics":True}),
    ("CPU-INTEL", "Intel Core i5 14400F", "Processeurs", "hardware", "Intel", 239, 145, 2, 20, {"socket":"LGA1700"}),
    ("MB-AM5", "MSI B650M Gaming WiFi", "Carte mère", "hardware", "MSI", 149, 90, 1, 10, {"socket":"AM5","memory_type":"DDR5"}),
    ("MB-INTEL", "ASUS B760M", "Carte mère", "hardware", "ASUS", 139, 85, 1, 10, {"socket":"LGA1700","memory_type":"DDR5"}),
    ("RAM-32", "Kingston 32 Go DDR5", "Mémoire RAM", "hardware", "Kingston", 89, 50, 2, 10, {"memory_type":"DDR5"}),
    ("SSD-1T", "Crucial SSD NVMe 1 To", "Stockage", "hardware", "Crucial", 69, 38, 2, 10, {}),
    ("GPU-4060", "NVIDIA GeForce RTX 4060", "Carte graphique", "hardware", "MSI", 329, 230, 1, 4, {"length_mm":240,"recommended_psu_w":550}),
    ("GPU-ENTRY", "AMD Radeon RX 6400", "Carte graphique", "hardware", "AMD", 149, 95, 1, 4, {"length_mm":180,"recommended_psu_w":450}),
    ("PSU-650", "Corsair Alimentation 650 W", "Alimentation", "hardware", "Corsair", 79, 48, 2, 10, {"wattage":650}),
    ("CASE-M", "Boîtier micro ATX Air", "Boîtier", "hardware", "Fox", 59, 30, 2, 10, {"max_gpu_length_mm":320}),
    ("BUILD", "Montage et installation", "Prestation", "service", "", 59, None, 0, 0, {}),
]


def seed(con):
    for code,name,cat,typ,brand,price,cost,shop,central,tech in CATALOGUE:
        con.execute("""INSERT INTO products(code,designation,category,article_type,brand,sale_price_ttc,purchase_price_ht,stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,'active',?,1,'now','now')""", (code,name,cat,typ,brand,price,cost,shop,central,json.dumps(tech)))
    con.commit()


@pytest.fixture()
def app(tmp_path):
    config = {"TESTING": True, "DATABASE_PATH": str(tmp_path/"test.sqlite"), "OLLAMA_CORRECTION_ATTEMPTS": 2,
              "GENERATION_CANDIDATES_PER_ROLE": 6, "GENERATION_MAX_CANDIDATES": 60,
              "GENERATION_BUDGET_TOLERANCE": 150, "GENERATION_KNOWLEDGE_CHARS": 120, "OLLAMA_MODEL": "qwen3:32b",
              "OLLAMA_BASE_URL": "http://127.0.0.1:11434", "OLLAMA_TIMEOUT_SECONDS": 1}
    try:
        app = create_app(config)
    except ModuleNotFoundError as exc:
        if exc.name != "flask": raise
        from app.db import init_database
        init_database(config["DATABASE_PATH"])
        app = type("CoreTestApp", (), {"config": config})()
    con = connect(app.config["DATABASE_PATH"]); seed(con); con.close()
    return app
