from __future__ import annotations

import json

from app.db import connect, utcnow
from app.services.catalog import save_pack_items, save_product
from app.services.proposals import create_quote_and_proposal, generate_proposal, get_proposal


def add(con, code, name, category, price, purchase=10, kind="hardware", stock=2, knowledge=""):
    save_product(con, {"code":code,"designation":name,"category":category,"article_type":kind,"sale_price_ttc":str(price),"purchase_price_ht":str(purchase),"stock_shop":str(stock),"stock_central":"0","technical_manual_json":"{}","knowledge_text":knowledge})


def seed(con):
    add(con,"CPU1","Processeur AMD","Processeur",100,60)
    add(con,"MB1","Carte mère AMD","Carte mère",80,45)
    add(con,"RAM1","Mémoire DDR5","Mémoire",50,25)
    add(con,"GPU1","Carte graphique","Carte graphique",200,130)
    add(con,"SSD1","SSD NVMe","Stockage",60,30)
    add(con,"PSU1","Alimentation 650W","Alimentation",70,40)
    add(con,"CASE1","Boîtier","Boîtier",60,35)
    add(con,"SERV1","Montage PC","Prestation",79,None,"service",0)
    add(con,"PACK1","Pack prêt à utiliser","Pack",69,20,"pack",0)
    save_pack_items(con,"PACK1","SERV1:1")
    con.commit()


def test_fallback_proposal_is_saved_with_financials(app, monkeypatch):
    con = connect(app.config["DATABASE_PATH"]); seed(con)
    import app.services.proposals as proposals
    monkeypatch.setattr(proposals, "generate_json", lambda *a, **k: (_ for _ in ()).throw(proposals.OllamaError("offline")))
    qid, pid = create_quote_and_proposal(con, app.config, "", "PC assemblé", 800, "silencieux")
    con.commit(); quote, proposal, lines = get_proposal(con, pid)
    assert quote["id"] == qid and proposal["ai_status"] == "fallback"
    assert proposal["total_ttc"] > 0 and len(lines) >= 5
    assert proposal["gross_margin_ht"] is not None
    service_lines = [line for line in lines if line["article_type"] == "service"]
    assert service_lines and service_lines[0]["unit_purchase_ht"] == 0
    assert service_lines[0]["line_purchase_ht"] == 0


def test_pack_and_included_service_are_never_double_billed(app, monkeypatch):
    con = connect(app.config["DATABASE_PATH"]); seed(con)
    import app.services.proposals as proposals
    monkeypatch.setattr(proposals, "generate_json", lambda *a, **k: {"title":"Test","summary":"","arguments":["a","b","c"],"lines":[{"code":"PACK1","quantity":1},{"code":"SERV1","quantity":1}]})
    now=utcnow(); qid=con.execute("INSERT INTO quote_requests_v4(needs,status,created_at,updated_at) VALUES('test','draft',?,?)",(now,now)).lastrowid
    pid=generate_proposal(con,app.config,qid,"test",None,"","main"); con.commit()
    codes=[r[0] for r in con.execute("SELECT product_code FROM proposal_lines_v4 WHERE proposal_id=?",(pid,))]
    assert codes == ["PACK1"]
