from __future__ import annotations

import json

import pytest

from app.db import connect
from app.services.ollama import OllamaError
from app.services.proposals import _candidate_rows, create_quote, generate_proposal, get_proposal


COMPLETE_AMD = ["CPU-AMD","MB-AM5","RAM-32","SSD-1T","GPU-4060","PSU-650","CASE-M","BUILD"]


def answer(codes):
    return {"title":"PC gaming AMD équilibré","summary":"Configuration complète pour jouer en 1080p.","arguments":["Processeur AMD demandé et plateforme évolutive.","Carte graphique adaptée à Fortnite et Roblox.","Budget et disponibilité contrôlés."],"lines":[{"code":c,"quantity":1} for c in codes]}


def test_preselection_prioritizes_requested_amd_cpu(app):
    con = connect(app.config["DATABASE_PATH"])
    rows = _candidate_rows(con, "PC Fortnite Roblox", 1200, "processeur AMD", 4)
    cpus = [r for r in rows if r["code"].startswith("CPU-")]
    assert cpus[0]["code"] == "CPU-AMD"
    assert {"cpu","motherboard","ram","storage","gpu","psu","case"}.issubset({__import__('app.services.proposals',fromlist=['_role'])._role(r) for r in rows})
    con.close()


def test_dofus_cpu_priority_keeps_reasonable_gpu_candidates(app):
    con = connect(app.config["DATABASE_PATH"])
    rows = _candidate_rows(con, "PC pour Dofus, priorité processeur", 850, "processeur AMD", 4)
    gpus = [r for r in rows if r["code"].startswith("GPU-")]
    assert gpus[0]["code"] == "GPU-ENTRY"
    assert gpus[0]["sale_price_ttc"] < gpus[-1]["sale_price_ttc"]
    con.close()


def test_complete_amd_pc_is_saved(monkeypatch, app):
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *a, **k: answer(COMPLETE_AMD))
    con = connect(app.config["DATABASE_PATH"])
    qid,_ = create_quote(con,"Client","PC pour Fortnite et Roblox",1200,"processeur AMD")
    pid, meta = generate_proposal(con, app.config, qid, "PC pour Fortnite et Roblox", 1200, "processeur AMD")
    con.commit()
    quote, proposal, lines = get_proposal(con,pid)
    assert proposal["ai_status"] == "ok" and len(lines) == 8
    assert proposal["total_ttc"] <= 1200 and proposal["gross_margin_ht"] is not None
    assert meta["attempts"] == 1
    con.close()


def test_invalid_first_answer_is_corrected(monkeypatch, app):
    calls=[]
    def fake(*args, **kwargs):
        calls.append(args[-1])
        return answer([c for c in COMPLETE_AMD if c != "PSU-650"] if len(calls)==1 else COMPLETE_AMD)
    monkeypatch.setattr("app.services.proposals.generate_json", fake)
    con=connect(app.config["DATABASE_PATH"]); qid,_=create_quote(con,"","PC gaming",1200,"AMD")
    pid,meta=generate_proposal(con,app.config,qid,"PC gaming",1200,"AMD"); con.commit()
    proposal=con.execute("SELECT * FROM proposals_v4 WHERE id=?",(pid,)).fetchone()
    assert meta["attempts"] == 2 and proposal["ai_status"] == "corrected"
    assert "Composant indispensable manquant : psu" in calls[1]
    con.close()


def test_ollama_unavailable_creates_no_proposal(monkeypatch, app):
    def offline(*a, **k): raise OllamaError("Ollama indisponible", "connection")
    monkeypatch.setattr("app.services.proposals.generate_json", offline)
    con=connect(app.config["DATABASE_PATH"]); qid,_=create_quote(con,"","PC gaming",1200,"AMD"); con.commit()
    with pytest.raises(OllamaError): generate_proposal(con,app.config,qid,"PC gaming",1200,"AMD")
    con.rollback()
    assert con.execute("SELECT COUNT(*) FROM proposals_v4 WHERE quote_id=?",(qid,)).fetchone()[0] == 0
    con.close()


def test_budget_violation_is_saved_for_seller_arbitration(monkeypatch, app):
    monkeypatch.setattr("app.services.proposals.generate_json", lambda *a, **k: answer(COMPLETE_AMD))
    con=connect(app.config["DATABASE_PATH"]); qid,_=create_quote(con,"","PC gaming",400,"AMD"); con.commit()
    pid, meta = generate_proposal(con,app.config,qid,"PC gaming",400,"AMD")
    con.commit()
    proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (pid,)).fetchone()
    compatibility = json.loads(proposal["compatibility_json"])
    assert proposal["compatibility_status"] == "warning"
    assert proposal["selected"] == 1
    assert not meta["validation_errors"]
    assert any(issue["rule"] == "budget_target_exceeded" for issue in compatibility)
    con.close()
