from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from .catalog import effective_technical, normalize_key
from .compatibility import check as check_compatibility
from .ollama import OllamaError, generate_json
from .pricing import calculate
from ..db import utcnow

SYSTEM_PROMPT = """Tu es le moteur de sélection d'IAQuote. Tu construis une proposition à partir EXCLUSIVEMENT des codes du catalogue fourni. Tu exploites la demande, le budget, les stocks distincts, les caractéristiques JSON et les connaissances complémentaires. Priorité: adéquation client, compatibilité, budget, puis rentabilité. Un stock boutique positif signifie disponible immédiatement; un stock central positif signifie seulement potentiellement commandable. Une fiche externe introuvable n'interdit pas un article en stock, mais toute compatibilité critique inconnue doit être signalée. Un pack remplace ses éléments inclus: ne facture jamais le pack et ses éléments séparément. Réponds uniquement en JSON avec title, summary, arguments (exactement 3 textes) et lines [{code, quantity}]. N'invente jamais un code, un prix, un stock ou une caractéristique."""


def _role(row: dict) -> str:
    text = f" {normalize_key(str(row.get('designation','')) + ' ' + str(row.get('category','')))} "
    groups = [
        ("cpu", (" processeur ", " cpu ", " ryzen ", " core i")),
        ("motherboard", (" carte mere ", " motherboard ")),
        ("ram", (" memoire ", " ram ", " ddr4 ", " ddr5 ")),
        ("gpu", (" carte graphique ", " geforce ", " radeon ", " gpu ")),
        ("storage", (" ssd ", " disque ", " stockage ", " nvme ")),
        ("psu", (" alimentation ", " power supply ", " psu ")),
        ("case", (" boitier ", " chassis ")),
        ("cooler", (" ventirad ", " watercooling ", " refroidissement ", " cooler ", " aio ")),
        ("os", (" windows ", " systeme exploitation ")),
    ]
    for role, tokens in groups:
        if any(token in text for token in tokens):
            return role
    return row.get("article_type", "other")


def _candidate_rows(con, limit_per_group: int = 10) -> list[dict]:
    rows = [dict(r) for r in con.execute(
        """SELECT * FROM products WHERE active=1 AND commercial_status!='retired'
           AND (article_type IN ('service','software','pack') OR stock_shop>0 OR stock_central>0)
           ORDER BY (stock_shop>0) DESC, (stock_central>0) DESC, sales_28d DESC, sale_price_ttc ASC"""
    )]
    grouped: dict[str, list] = defaultdict(list)
    for row in rows:
        role = _role(row)
        if len(grouped[role]) < limit_per_group:
            grouped[role].append(row)
    candidates = []
    for role_rows in grouped.values():
        candidates.extend(role_rows)
    return candidates[:160]


def _compact(row: dict) -> dict:
    return {
        "code": row["code"], "designation": row["designation"], "type": row["article_type"],
        "role": _role(row), "marque": row.get("brand") or "", "prix_ttc": row.get("sale_price_ttc") or row.get("price") or 0,
        "cout_achat_ht": row.get("purchase_price_ht"), "stock_boutique": row.get("stock_shop") or 0,
        "stock_central": row.get("stock_central") or 0, "statut_commercial": row.get("commercial_status"),
        "fiche_externe": row.get("external_status"), "caracteristiques": effective_technical(_DictRow(row)),
        "connaissances": row.get("knowledge_text") or "",
    }


class _DictRow(dict):
    def keys(self):
        return super().keys()


def _prompt(needs: str, budget: float | None, constraints: str, candidates: list[dict], variant: str = "main", parent: list[dict] | None = None) -> str:
    request = {"besoins": needs, "budget_ttc_max": budget, "contraintes": constraints, "variante_demandee": variant}
    if parent:
        request["proposition_source"] = [{"code": r["product_code"], "quantity": r["quantity"]} for r in parent]
    return json.dumps({"demande": request, "catalogue_candidat": [_compact(r) for r in candidates]}, ensure_ascii=False)


def _pick_cheapest(rows: list[dict], role: str, brand: str | None = None, contains: str | None = None):
    matches = [r for r in rows if _role(r) == role]
    if brand:
        matches = [r for r in matches if brand.lower() in (r.get("brand") or r.get("designation") or "").lower()]
    if contains:
        matches = [r for r in matches if contains.lower() in (r.get("designation") or "").lower()]
    return min(matches, key=lambda r: float(r.get("sale_price_ttc") or 0), default=None)


def _pick_priciest(rows: list[dict], role: str):
    matches = [r for r in rows if _role(r) == role]
    return max(matches, key=lambda r: float(r.get("sale_price_ttc") or 0), default=None)


def _fallback_selection(candidates: list[dict], needs: str, budget: float | None, variant: str = "main", parent: list[dict] | None = None) -> dict:
    chosen: list[dict] = []
    if parent:
        by_code = {r["code"]: r for r in candidates}
        chosen = [by_code[p["product_code"]] for p in parent if p["product_code"] in by_code]
    if not chosen:
        for role in ("cpu", "motherboard", "ram", "gpu", "storage", "psu", "case", "cooler"):
            item = _pick_cheapest(candidates, role)
            if item:
                chosen.append(item)
        lower = normalize_key(needs)
        if any(x in lower for x in ("monte", "montage", "assemble", "pret a l emploi")):
            service = _pick_cheapest(candidates, "service")
            if service:
                chosen.append(service)
        if "windows" in lower:
            software = _pick_cheapest(candidates, "os")
            if software:
                chosen.append(software)
    if variant == "cheaper":
        chosen = [(_pick_cheapest(candidates, _role(item)) or item) for item in chosen]
    elif variant == "performance":
        chosen = [(_pick_priciest(candidates, _role(item)) or item) if _role(item) in {"cpu", "gpu", "ram", "storage"} else item for item in chosen]
    elif variant in {"amd", "intel"}:
        desired = variant
        previous_platform = [item for item in chosen if _role(item) in {"cpu", "motherboard"}]
        chosen = [item for item in chosen if _role(item) not in {"cpu", "motherboard"}]
        cpu = _pick_cheapest(candidates, "cpu", brand=desired)
        board = _pick_cheapest(candidates, "motherboard", brand=desired)
        if board is None:
            board = next((item for item in previous_platform if _role(item) == "motherboard"), None)
        if cpu: chosen.insert(0, cpu)
        if board: chosen.insert(1 if cpu else 0, board)
    elif variant == "watercooling":
        chosen = [item for item in chosen if _role(item) != "cooler"]
        cooler = _pick_cheapest(candidates, "cooler", contains="water") or _pick_cheapest(candidates, "cooler", contains="aio")
        if cooler: chosen.append(cooler)
    elif variant == "aircooling":
        chosen = [item for item in chosen if _role(item) != "cooler"]
        cooler = _pick_cheapest(candidates, "cooler", contains="ventirad")
        if cooler: chosen.append(cooler)
    dedup = []
    seen = set()
    for item in chosen:
        if item["code"] not in seen:
            dedup.append(item); seen.add(item["code"])
    if budget:
        while len(dedup) > 1 and sum(float(r.get("sale_price_ttc") or 0) for r in dedup) > budget:
            optional = next((r for r in reversed(dedup) if _role(r) in {"cooler", "service", "software"}), None)
            if optional is None: break
            dedup.remove(optional)
    label = {"main": "Proposition principale", "cheaper": "Alternative économique", "performance": "Alternative plus performante", "amd": "Alternative AMD", "intel": "Alternative Intel", "watercooling": "Alternative avec watercooling", "aircooling": "Alternative sans watercooling"}.get(variant, "Alternative personnalisée")
    return {
        "title": label,
        "summary": "Sélection déterministe produite sans réponse exploitable du modèle. Elle doit être contrôlée par le vendeur.",
        "arguments": ["Sélection issue du catalogue disponible", "Budget et disponibilités recalculés par IAQuote", "Compatibilités critiques contrôlées séparément"],
        "lines": [{"code": r["code"], "quantity": 1} for r in dedup],
    }


def _normalize_ai_output(data: dict, candidates: list[dict]) -> dict:
    valid = {row["code"] for row in candidates}
    lines = []
    for raw in data.get("lines") or []:
        code = str(raw.get("code") or "").strip()
        if code not in valid:
            continue
        try: qty = max(0.01, min(float(raw.get("quantity") or 1), 100))
        except (TypeError, ValueError): qty = 1
        lines.append({"code": code, "quantity": qty})
    if not lines:
        raise ValueError("Le modèle n'a sélectionné aucun code valide.")
    arguments = [str(x).strip() for x in (data.get("arguments") or []) if str(x).strip()][:3]
    while len(arguments) < 3:
        arguments.append("Proposition à confirmer avec le client.")
    return {"title": str(data.get("title") or "Proposition IA")[:160], "summary": str(data.get("summary") or "")[:2000], "arguments": arguments, "lines": lines}


def _remove_pack_duplicates(con, lines: list[dict]) -> tuple[list[dict], list[str]]:
    selected = {line["code"] for line in lines}
    included = {}
    for pack in list(selected):
        for row in con.execute("SELECT item_code,quantity FROM pack_items WHERE pack_code=?", (pack,)):
            included[row["item_code"]] = pack
    notes = []
    normalized = []
    seen = set()
    for line in lines:
        code = line["code"]
        if code in seen:
            continue
        seen.add(code)
        if code in included:
            notes.append(f"{code} retiré : déjà inclus dans le pack {included[code]}.")
            continue
        normalized.append(line)
    return normalized, notes


def _load_products(con, line_specs: list[dict]) -> tuple[list[dict], list]:
    lines, rows = [], []
    for position, spec in enumerate(line_specs, start=1):
        row = con.execute("SELECT * FROM products WHERE code=?", (spec["code"],)).fetchone()
        if not row:
            continue
        qty = float(spec.get("quantity") or 1)
        sale = float(row["sale_price_ttc"] or row["price"] or 0)
        purchase = row["purchase_price_ht"]
        # A service created manually commonly has no supplier purchase price:
        # its direct purchase cost is therefore zero, not an unknown product
        # cost.  Keeping ``None`` here made the whole proposal's financials
        # indeterminate in offline/fallback mode as soon as assembly was
        # selected.  Hardware, software and packs deliberately retain ``None``
        # when their purchase cost is unknown so pricing.calculate() can still
        # report incomplete cost data for those articles.
        if purchase is None and row["article_type"] == "service":
            purchase = 0.0
        line_purchase = round(float(purchase) * qty, 2) if purchase is not None else None
        lines.append({
            "product_code": row["code"], "designation": row["designation"], "article_type": row["article_type"],
            "quantity": qty, "unit_sale_ttc": sale, "unit_purchase_ht": purchase, "vat_rate": float(row["vat_rate"] or 20),
            "line_total_ttc": round(sale * qty, 2), "line_purchase_ht": line_purchase,
            "stock_shop": int(row["stock_shop"] or 0), "stock_central": int(row["stock_central"] or 0),
            "included_by_pack": None, "position": position,
            "technical_json": json.dumps(effective_technical(row), ensure_ascii=False), "knowledge_text": row["knowledge_text"] or "",
            "image_url": row["image_url"] or "",
        })
        rows.append(row)
    return lines, rows


def create_quote_and_proposal(con, config: dict, client_name: str, needs: str, budget: float | None, constraints: str) -> tuple[int, int]:
    now = utcnow()
    cur = con.execute("INSERT INTO quote_requests_v4(client_name,needs,budget_ttc,constraints_text,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)", (client_name, needs, budget, constraints, "generated", now, now))
    quote_id = cur.lastrowid
    proposal_id = generate_proposal(con, config, quote_id, needs, budget, constraints, "main")
    con.execute("UPDATE proposals_v4 SET selected=1 WHERE id=?", (proposal_id,))
    con.execute("UPDATE quote_requests_v4 SET selected_proposal_id=? WHERE id=?", (proposal_id, quote_id))
    return quote_id, proposal_id


def generate_proposal(con, config: dict, quote_id: int, needs: str, budget: float | None, constraints: str, variant: str, parent_id: int | None = None, custom_instruction: str = "") -> int:
    candidates = _candidate_rows(con)
    if not candidates:
        raise ValueError("Le catalogue ne contient aucun article disponible.")
    parent = [dict(r) for r in con.execute("SELECT * FROM proposal_lines_v4 WHERE proposal_id=? ORDER BY position", (parent_id,))] if parent_id else None
    requested = custom_instruction or variant
    ai_status = "qwen3"
    try:
        data = generate_json(config, SYSTEM_PROMPT, _prompt(needs, budget, constraints, candidates, requested, parent))
        selection = _normalize_ai_output(data, candidates)
    except (OllamaError, ValueError, KeyError, TypeError):
        selection = _fallback_selection(candidates, needs, budget, variant, parent)
        ai_status = "fallback"
    line_specs, pack_notes = _remove_pack_duplicates(con, selection["lines"])
    lines, rows = _load_products(con, line_specs)
    if not lines:
        raise ValueError("Aucune ligne exploitable n'a été produite.")
    financials = calculate(lines)
    compatibility = check_compatibility(rows)
    if pack_notes:
        compatibility["results"].extend({"severity": "ok", "rule": "pack_dedup", "message": note} for note in pack_notes)
    now = utcnow()
    cur = con.execute(
        """INSERT INTO proposals_v4(quote_id,parent_id,variant_type,title,summary,arguments_json,total_ttc,revenue_ht,
           purchase_total_ht,gross_margin_ht,markup_rate,margin_rate,compatibility_status,compatibility_json,ai_status,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (quote_id, parent_id, variant, selection["title"], selection["summary"], json.dumps(selection["arguments"], ensure_ascii=False),
         financials["total_ttc"], financials["revenue_ht"], financials["purchase_total_ht"], financials["gross_margin_ht"],
         financials["markup_rate"], financials["margin_rate"], compatibility["status"], json.dumps(compatibility["results"], ensure_ascii=False), ai_status, now),
    )
    proposal_id = cur.lastrowid
    for line in lines:
        columns = ",".join(line)
        con.execute(f"INSERT INTO proposal_lines_v4(proposal_id,{columns}) VALUES(?,{','.join('?' for _ in line)})", (proposal_id, *line.values()))
    return proposal_id


def get_proposal(con, proposal_id: int):
    proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (proposal_id,)).fetchone()
    if not proposal:
        return None
    quote = con.execute("SELECT * FROM quote_requests_v4 WHERE id=?", (proposal["quote_id"],)).fetchone()
    lines = con.execute("SELECT * FROM proposal_lines_v4 WHERE proposal_id=? ORDER BY position", (proposal_id,)).fetchall()
    return quote, proposal, lines
