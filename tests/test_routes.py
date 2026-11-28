from __future__ import annotations

from app.db import connect, utcnow
from .conftest import csrf


def test_health_and_catalog(client):
    assert client.get("/api/health").get_json() == {"database":"ok","status":"ok","version":"0.4.0"}
    assert client.get("/catalog").status_code == 200


def test_article_creation_form(client, app):
    token = csrf(client)
    response = client.post("/catalog/new", data={"csrf_token":token,"code":"WIN-PRO","designation":"Système Pro","article_type":"software","commercial_status":"active","sale_price_ttc":"199.99","stock_shop":"0","stock_central":"0","vat_rate":"20","technical_manual_json":'{"license":"digital"}',"knowledge_text":"Licence pour usage professionnel","protect_manual":"1"})
    assert response.status_code == 302
    con=connect(app.config["DATABASE_PATH"]); row=con.execute("SELECT * FROM products WHERE code='WIN-PRO'").fetchone()
    assert row["article_type"] == "software" and row["knowledge_text"]


def test_client_view_never_exposes_margin_or_purchase_cost(client, app):
    con=connect(app.config["DATABASE_PATH"]); now=utcnow()
    qid=con.execute("INSERT INTO quote_requests_v4(needs,status,created_at,updated_at) VALUES('usage','generated',?,?)",(now,now)).lastrowid
    pid=con.execute("""INSERT INTO proposals_v4(quote_id,title,arguments_json,total_ttc,revenue_ht,purchase_total_ht,gross_margin_ht,markup_rate,margin_rate,created_at)
      VALUES(?,?,?,?,?,?,?,?,?,?)""",(qid,"Proposition",'["A","B","C"]',120,100,70,30,30,42.86,now)).lastrowid
    con.execute("UPDATE quote_requests_v4 SET selected_proposal_id=? WHERE id=?",(pid,qid))
    con.execute("""INSERT INTO proposal_lines_v4(proposal_id,product_code,designation,article_type,quantity,unit_sale_ttc,unit_purchase_ht,line_total_ttc,line_purchase_ht)
      VALUES(?,?,?,?,?,?,?,?,?)""",(pid,"A1","Article","hardware",1,120,70,120,70)); con.commit()
    text=client.get(f"/proposals/{pid}/client").get_data(as_text=True)
    assert "120.00 € TTC" in text
    assert "Marge brute" not in text and "Coût d'achat" not in text and "70.00" not in text
