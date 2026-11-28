from __future__ import annotations

import json

from app.db import connect
from app.services.catalog import effective_technical, import_csv, save_product


def test_manual_values_survive_csv_import(app):
    con = connect(app.config["DATABASE_PATH"])
    code = save_product(con, {"code":"A-1","designation":"Article corrigé","article_type":"hardware","sale_price_ttc":"99.90","stock_shop":"2","technical_manual_json":'{"socket":"AM5"}',"knowledge_text":"Note interne","protect_manual":"1"})
    con.commit()
    csv_data = "Référence;Désignation;Prix TTC;Stock boutique\nA-1;Nom CSV;149,90;8\n".encode()
    stats = import_csv(con, csv_data); con.commit()
    row = con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone()
    assert stats["updated"] == 1
    assert row["designation"] == "Article corrigé"
    assert row["sale_price_ttc"] == 99.90
    assert row["stock_shop"] == 2
    assert row["knowledge_text"] == "Note interne"
    assert effective_technical(row)["socket"] == "AM5"


def test_automatic_classification_and_obsolete_are_independent(app):
    con = connect(app.config["DATABASE_PATH"])
    save_product(con, {"code":"SERV-1","designation":"Montage PC","article_type":"auto","commercial_status":"obsolete","sale_price_ttc":"79","technical_manual_json":"{}"})
    con.commit(); row = con.execute("SELECT * FROM products WHERE code='SERV-1'").fetchone()
    assert row["article_type"] == "service"
    assert row["commercial_status"] == "obsolete"
    assert row["external_status"] == "unknown"
