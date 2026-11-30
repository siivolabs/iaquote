from __future__ import annotations

import json

from app.db import connect
from app.services.compatibility import check
from app.services.normalization import normalized_technical
from app.services.proposals import (
    _candidate_rows,
    _is_nvme,
    _role,
    create_quote,
    generate_proposal,
    get_proposal,
)


BASE_CODES = ["CPU-AMD", "MB-AM5", "RAM-32", "SSD-1T", "GPU-4060", "PSU-650", "CASE-M"]


def _insert_service(con, code, designation, category, price, article_type="service"):
    con.execute(
        """INSERT INTO products(code,designation,category,article_type,brand,sale_price_ttc,
        purchase_price_ht,stock_shop,stock_central,commercial_status,technical_json,active,created_at,updated_at)
        VALUES(?,?,?,?,?,?,NULL,0,0,'active','{}',1,'now','now')""",
        (code, designation, category, article_type, "", price),
    )


def test_v0481_known_service_codes_have_deterministic_roles():
    assert _role({"code": "106002", "designation": "Libellé libre", "category": "Prestation de service"}) == "assembly"
    assert _role({"code": "S1960012", "designation": "Mise à jour du BIOS / UEFI", "category": "Prestation de service"}) == "bios_update"
    assert _role({"code": "C03E0001", "designation": "Installation système", "category": "Prestation de service"}) == "os_install"


def test_v0481_checkbox_candidates_prefer_known_catalogue_references(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_service(con, "106002", "Montage PC sans système", "Prestation de service", 79)
    _insert_service(con, "S1960012", "Mise à jour du BIOS / UEFI", "Prestation de service", 39)
    _insert_service(con, "C03E0001", "Installation système", "Prestation de service", 49)
    con.commit()

    options = {"assembly": True, "bios_update": True, "os_install": True, "os_license": False}
    candidates = _candidate_rows(con, "PC gaming monté", 1200, "AMD", 6, 60, "main", options)
    codes = {row["code"] for row in candidates}

    assert {"106002", "S1960012", "C03E0001"} <= codes
    assert "BUILD" not in codes
    con.close()


def test_real_enriched_labels_are_normalized_without_rewriting_source():
    cpu = {
        "designation": "AMD Ryzen 5 5500",
        "category": "Processeur",
        "technical_json": json.dumps({
            "Support du processeur": "AMD AM4",
            "Contrôleur mémoire": "Contrôleur mémoire DDR4",
            "TDP": "65                            W",
            "Ventilateur fourni": "Non",
        }),
        "manual_technical_json": "{}",
    }
    storage = {
        "designation": "Kingston SSD A400 480 Go",
        "category": "Disque SSD",
        "technical_json": json.dumps({
            "Principales caractéristiques": "Interface avec l'ordinateur Serial ATA 6Gb/s (SATA Revision 3)",
            "Capacité": "480                            Go",
            "NVMe": "Non",
        }),
        "manual_technical_json": "{}",
    }
    gpu = {
        "designation": "Gainward GeForce RTX 3050 Pegasus 6G",
        "category": "Carte graphique",
        "technical_json": json.dumps({
            "Consommation": "70                            W",
            "Longueur": "162                            mm",
            "Epaisseur": "40                            mm",
        }),
        "manual_technical_json": "{}",
    }

    assert normalized_technical(cpu) == {
        "sockets": ["am4"], "socket": "am4", "memory_types": ["ddr4"],
        "memory_type": "ddr4", "tdp_w": 65.0, "cooler_included": False,
    }
    assert normalized_technical(storage)["storage_interface"] == "sata"
    assert normalized_technical(storage)["nvme"] is False
    assert normalized_technical(storage)["capacity_gb"] == 480
    assert _is_nvme(storage) is False
    assert normalized_technical(gpu)["power_w"] == 70
    assert normalized_technical(gpu)["length_mm"] == 162
    assert normalized_technical(gpu)["thickness_mm"] == 40


def test_normalized_french_labels_drive_compatibility_checks():
    lines = [
        {"role": "cpu", "designation": "Ryzen 5 5500", "technical_json": json.dumps({
            "Support du processeur": "AMD AM4", "Contrôleur mémoire": "DDR4",
            "TDP": "65 W", "Ventilateur fourni": "Non",
        })},
        {"role": "motherboard", "designation": "Carte mère B550", "technical_json": json.dumps({
            "Support du processeur": "AMD AM4", "Type de mémoire": "DDR4",
        })},
        {"role": "ram", "designation": "Mémoire DDR4", "technical_json": json.dumps({
            "Type de mémoire": "DDR4", "Format de mémoire": "DIMM 288 pins (DDR4)",
        })},
    ]
    issues = check(lines, lambda row: row["role"])
    rules = {issue["rule"] for issue in issues}
    assert "cpu_socket" not in rules
    assert "memory_type" not in rules
    assert "memory_form_factor" not in rules
    assert any(issue["rule"] == "cpu_cooler_missing" and issue["severity"] == "error" for issue in issues)


def test_explicit_service_choices_filter_candidates_and_persist(app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_service(con, "BIOS", "Mise à jour BIOS", "Prestation informatique", 29)
    _insert_service(con, "INSTALL", "Installation Windows", "Prestation informatique", 49)
    _insert_service(con, "LICENSE", "Licence Windows 11 Famille", "Logiciel", 129, "software")
    con.commit()
    options = {"assembly": True, "bios_update": False, "os_install": True, "os_license": False}
    candidates = _candidate_rows(con, "PC gaming monté sans licence", 1200, "AMD", 6, 60, "main", options)
    roles = {_role(row) for row in candidates}
    assert {"assembly", "os_install"} <= roles
    assert "bios_update" not in roles
    assert "os_license" not in roles

    _, request_id = create_quote(con, "Client", "PC gaming monté sans licence", 1200, "AMD", options)
    stored = con.execute("SELECT constraints FROM quote_requests_v4 WHERE id=?", (request_id,)).fetchone()[0]
    assert "[[IAQUOTE_SERVICES:assembly,os_install]]" in stored
    con.close()


def test_generation_injects_checked_services_and_excludes_unchecked(monkeypatch, app):
    con = connect(app.config["DATABASE_PATH"])
    _insert_service(con, "BIOS", "Mise à jour BIOS", "Prestation informatique", 29)
    _insert_service(con, "INSTALL", "Installation Windows", "Prestation informatique", 49)
    _insert_service(con, "LICENSE", "Licence Windows 11 Famille", "Logiciel", 129, "software")
    con.commit()
    options = {"assembly": True, "bios_update": False, "os_install": True, "os_license": False}
    qid, rid = create_quote(con, "Client", "PC gaming monté sans licence", 1200, "AMD", options)

    monkeypatch.setattr("app.services.proposals.generate_json", lambda *args, **kwargs: {
        "title": "Configuration V0.4.8",
        "summary": "Matériel sélectionné ; prestations appliquées par IAQuote.",
        "arguments": ["Équilibre gaming", "Stock disponible", "Budget respecté"],
        "lines": [{"code": code, "quantity": 1} for code in BASE_CODES] + [
            {"code": "BIOS", "quantity": 1}, {"code": "LICENSE", "quantity": 1},
        ],
    })
    proposal_id, _ = generate_proposal(
        con, app.config, qid, "PC gaming monté sans licence", 1200, "AMD",
        request_id=rid, service_options=options,
    )
    con.commit()
    _, _, lines = get_proposal(con, proposal_id)
    codes = {line["product_code"] for line in lines}
    assert {"BUILD", "INSTALL"} <= codes
    assert "BIOS" not in codes
    assert "LICENSE" not in codes
    con.close()
