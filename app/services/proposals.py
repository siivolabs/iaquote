from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from typing import Callable

from .catalog import effective_technical, normalize_key
from .compatibility import check as check_compatibility
from .ollama import OllamaError, generate_json
from .pricing import calculate
from ..db import utcnow


SYSTEM_PROMPT = """Tu es le moteur de sélection d'IAQuote. Tu construis une proposition à partir EXCLUSIVEMENT des codes du catalogue fourni.
Respecte impérativement la demande, les contraintes de marque et le budget TTC. Pour un PC, fournis une configuration réellement fonctionnelle et complète : processeur, carte mère compatible, mémoire, stockage, alimentation, boîtier et carte graphique lorsqu'elle est nécessaire à l'usage. N'ajoute ni écran ni périphérique sauf demande explicite. Exploite les caractéristiques et connaissances fournies. Un stock boutique positif signifie disponible immédiatement ; un stock central positif signifie potentiellement commandable. Ne choisis aucun article sans stock, sauf logiciel, prestation ou pack. Un pack remplace ses éléments inclus : ne facture jamais le pack et ses éléments séparément. Réponds uniquement en JSON avec title, summary, arguments (exactement 3 textes adaptés au client) et lines [{code, quantity}]. N'invente jamais un code, un prix, un stock ou une caractéristique."""


ROLE_TOKENS = [
    ("motherboard", ("carte mere", "motherboard", "mainboard")),
    ("gpu", ("carte graphique", "geforce", "radeon", " gpu ", "rtx ", "rx ")),
    ("cpu", ("processeur", " cpu ", "ryzen", "core i", "athlon")),
    ("ram", ("memoire", " ram ", "ddr4", "ddr5", "dimm")),
    ("storage", (" ssd ", "disque", "stockage", "nvme", "hdd")),
    ("psu", ("alimentation", "power supply", " psu ", "bloc alim")),
    ("case", ("boitier", "chassis", "tour pc")),
    ("cooler", ("ventirad", "watercooling", "refroidissement", "cooler", " aio ")),
    ("os", (" windows ", "systeme exploitation", "licence os")),
    ("assembly", ("montage", "assemblage", "installation")),
]


def _role(row: dict) -> str:
    text = f" {normalize_key(str(row.get('designation','')) + ' ' + str(row.get('category','')))} "
    for role, tokens in ROLE_TOKENS:
        if any(token in text for token in tokens):
            return role
    return str(row.get("article_type") or "other")


def _available(row: dict) -> bool:
    return row.get("article_type") in {"service", "software", "pack"} or float(row.get("stock_shop") or 0) > 0 or float(row.get("stock_central") or 0) > 0


def _request_profile(needs: str, constraints: str) -> dict:
    text = normalize_key(f"{needs} {constraints}")
    pc = any(token in f" {text} " for token in (" pc ", " ordinateur ", " gaming ", " config ", " tour ", " fortnite ", " roblox ", " dofus "))
    gaming = any(token in text for token in ("jeu", "gaming", "gamer", "fortnite", "roblox", "dofus", "minecraft"))
    dedicated_gpu = gaming and not any(token in text for token in ("sans carte graphique", "gpu integre", "graphique integre"))
    brand = "amd" if re.search(r"\bamd\b|\bryzen\b", text) else "intel" if re.search(r"\bintel\b|\bcore i", text) else None
    required = ["cpu", "motherboard", "ram", "storage", "psu", "case"] if pc else []
    if pc and dedicated_gpu:
        required.append("gpu")
    terms = {word for word in text.split() if len(word) >= 3}
    return {"text": text, "pc": pc, "gaming": gaming, "brand": brand, "required_roles": required, "terms": terms}


def _candidate_score(row: dict, profile: dict, budget: float | None) -> float:
    role = _role(row)
    haystack = normalize_key(" ".join(str(row.get(k) or "") for k in ("designation", "category", "brand", "knowledge_text", "technical_json", "manual_technical_json")))
    score = min(float(row.get("stock_shop") or 0), 5) * 12 + min(float(row.get("stock_central") or 0), 5) * 3
    score += min(float(row.get("sales_28d") or 0), 100) * 0.2
    score += sum(6 for term in profile["terms"] if term in haystack)
    if role in profile["required_roles"]:
        score += 45
    if profile["brand"] and role == "cpu":
        score += 120 if profile["brand"] in haystack else -250
    price = float(row.get("sale_price_ttc") or row.get("price") or 0)
    if budget and price > budget:
        score -= 100
    if row.get("external_status") in {"verified", "found"}:
        score += 5
    return score


def _candidate_rows(con, needs: str = "", budget: float | None = None, constraints: str = "", limit_per_group: int = 18) -> list[dict]:
    rows = [dict(r) for r in con.execute("""SELECT * FROM products
        WHERE active=1 AND COALESCE(commercial_status,'active')!='retired'
        ORDER BY (COALESCE(stock_shop,0)>0) DESC, (COALESCE(stock_central,0)>0) DESC, COALESCE(sales_28d,0) DESC""")]
    rows = [row for row in rows if _available(row)]
    profile = _request_profile(needs, constraints)
    grouped: dict[str, list[tuple[float, dict]]] = defaultdict(list)
    for row in rows:
        grouped[_role(row)].append((_candidate_score(row, profile, budget), row))
    selected: list[dict] = []
    seen: set[str] = set()
    ordered_roles = profile["required_roles"] + [r for r in grouped if r not in profile["required_roles"]]
    for role in ordered_roles:
        ranked = sorted(grouped.get(role, []), key=lambda pair: (-pair[0], float(pair[1].get("sale_price_ttc") or pair[1].get("price") or 0)))
        for _, row in ranked[:limit_per_group]:
            if row["code"] not in seen:
                selected.append(row); seen.add(row["code"])
    # Include a small global relevance tail for accessories explicitly requested by the client.
    for _, row in sorted(((_candidate_score(r, profile, budget), r) for r in rows), key=lambda pair: -pair[0])[:30]:
        if row["code"] not in seen:
            selected.append(row); seen.add(row["code"])
    return selected[:220]


def _compact(row: dict) -> dict:
    return {
        "code": row["code"], "designation": row["designation"], "type": row.get("article_type"),
        "role": _role(row), "marque": row.get("brand") or "",
        "prix_ttc": row.get("sale_price_ttc") if row.get("sale_price_ttc") is not None else row.get("price") or 0,
        "cout_achat_ht": row.get("purchase_price_ht"), "stock_boutique": row.get("stock_shop") or 0,
        "stock_central": row.get("stock_central") or 0, "statut_commercial": row.get("commercial_status"),
        "fiche_externe": row.get("external_status"), "caracteristiques": effective_technical(_DictRow(row)),
        "connaissances": row.get("knowledge_text") or "",
    }


class _DictRow(dict):
    def keys(self):
        return super().keys()


def _table_info(con, table: str) -> list:
    """Return SQLite column metadata without assuming a specific IAQuote era."""
    return list(con.execute(f'PRAGMA table_info("{table}")'))


def _column_name(row) -> str:
    return row["name"] if hasattr(row, "keys") and "name" in row.keys() else row[1]


def _table_columns(con, table: str) -> set[str]:
    return {_column_name(row) for row in _table_info(con, table)}


def _insert_compatible(con, table: str, candidates: dict) -> int:
    """Insert only columns present in *table* and fail on unknown required fields.

    IAQuote has shipped two legitimate V0.4 layouts. Production databases use
    the original rich request/line snapshots, while clean V0.4.2 databases use
    a smaller schema linked to ``quotes``. Rebuilding either table would risk
    data and identifiers, so writes adapt to the schema already on disk.
    """
    info = _table_info(con, table)
    available = {_column_name(row) for row in info}
    values = {name: value for name, value in candidates.items() if name in available}
    unsupported_required = []
    for row in info:
        name = _column_name(row)
        notnull = row["notnull"] if hasattr(row, "keys") and "notnull" in row.keys() else row[3]
        default = row["dflt_value"] if hasattr(row, "keys") and "dflt_value" in row.keys() else row[4]
        primary_key = row["pk"] if hasattr(row, "keys") and "pk" in row.keys() else row[5]
        if notnull and default is None and not primary_key and name not in values:
            unsupported_required.append(name)
    if unsupported_required:
        raise RuntimeError(
            f"Schéma {table} incompatible : champs obligatoires non pris en charge : "
            + ", ".join(sorted(unsupported_required))
        )
    if not values:
        raise RuntimeError(f"Schéma {table} incompatible : aucune colonne insérable détectée")
    columns = ",".join(f'"{name}"' for name in values)
    placeholders = ",".join("?" for _ in values)
    return int(con.execute(
        f'INSERT INTO "{table}"({columns}) VALUES({placeholders})',
        tuple(values.values()),
    ).lastrowid)


def _historical_request_schema(con) -> bool:
    """The original V0.4 schema links proposals to quote_requests_v4.id."""
    return "quote_id" not in _table_columns(con, "quote_requests_v4")


def _proposal_relation_id(con, quote_id: int | None, request_id: int | None) -> int:
    if not _historical_request_schema(con):
        if quote_id is None:
            raise RuntimeError("Le devis lié à la demande est introuvable.")
        return int(quote_id)
    if request_id is not None:
        return int(request_id)
    # Routes always pass request_id explicitly. This fallback preserves direct
    # service callers without assuming both sequences align in production.
    if quote_id is not None and con.execute(
        "SELECT 1 FROM quote_requests_v4 WHERE id=?", (quote_id,)
    ).fetchone():
        return int(quote_id)
    raise RuntimeError("L'identifiant de la demande historique est obligatoire.")


def _normalize_request(row) -> dict | None:
    if row is None:
        return None
    data = dict(row)
    data["_request_id"] = data.get("id")
    data["customer_name"] = data.get("customer_name", data.get("client_name", ""))
    data["client_name"] = data.get("client_name", data.get("customer_name", ""))
    data["constraints"] = data.get("constraints", data.get("constraints_text", ""))
    data["constraints_text"] = data.get("constraints_text", data.get("constraints", ""))
    return data


def get_request_for_relation(con, relation_id: int) -> dict | None:
    if _historical_request_schema(con):
        row = con.execute("SELECT * FROM quote_requests_v4 WHERE id=?", (relation_id,)).fetchone()
    else:
        row = con.execute(
            "SELECT * FROM quote_requests_v4 WHERE quote_id=? ORDER BY id DESC LIMIT 1",
            (relation_id,),
        ).fetchone()
    return _normalize_request(row)


def get_request_for_proposal(con, proposal) -> dict | None:
    return get_request_for_relation(con, int(proposal["quote_id"]))


def _mark_request_completed(con, relation_id: int, proposal_id: int) -> None:
    columns = _table_columns(con, "quote_requests_v4")
    updates: dict[str, object] = {}
    if "status" in columns:
        updates["status"] = "generated"
    if "selected_proposal_id" in columns:
        updates["selected_proposal_id"] = proposal_id
    if "updated_at" in columns:
        updates["updated_at"] = utcnow()
    if not updates:
        return
    assignments = ",".join(f'"{name}"=?' for name in updates)
    key_column = "id" if _historical_request_schema(con) else "quote_id"
    con.execute(
        f'UPDATE quote_requests_v4 SET {assignments} WHERE "{key_column}"=?',
        (*updates.values(), relation_id),
    )


def _prompt(needs: str, budget: float | None, constraints: str, candidates: list[dict], variant: str = "main", parent: list[dict] | None = None, errors: list[str] | None = None) -> str:
    request = {"besoins": needs, "budget_ttc_max": budget, "contraintes": constraints, "variante_demandee": variant}
    if parent:
        request["proposition_source"] = [{"code": r["product_code"], "quantity": r["quantity"]} for r in parent]
    payload = {"demande": request, "catalogue_candidat": [_compact(r) for r in candidates]}
    if errors:
        payload["correction_obligatoire"] = {"erreurs_precedentes": errors, "instruction": "Corrige toutes ces erreurs et renvoie un nouvel objet JSON complet."}
    return json.dumps(payload, ensure_ascii=False)


def _normalize_ai_output(data: dict, candidates: list[dict]) -> dict:
    valid = {row["code"] for row in candidates}
    lines, seen = [], set()
    for raw in data.get("lines") or []:
        if not isinstance(raw, dict):
            continue
        code = str(raw.get("code") or "").strip()
        if code not in valid or code in seen:
            continue
        seen.add(code)
        try:
            qty = max(0.01, min(float(raw.get("quantity") or 1), 100))
        except (TypeError, ValueError):
            qty = 1
        lines.append({"code": code, "quantity": qty})
    if not lines:
        raise ValueError("Le modèle n'a sélectionné aucun code valide.")
    arguments = [str(x).strip() for x in (data.get("arguments") or []) if str(x).strip()][:3]
    if len(arguments) != 3:
        raise ValueError("Le modèle doit fournir exactement trois arguments commerciaux.")
    return {"title": str(data.get("title") or "Proposition IA")[:160], "summary": str(data.get("summary") or "")[:2000], "arguments": arguments, "lines": lines}


def _remove_pack_duplicates(con, lines: list[dict]) -> tuple[list[dict], list[str]]:
    selected = {line["code"] for line in lines}
    included = {}
    for pack in list(selected):
        for row in con.execute("SELECT item_code,quantity FROM pack_items WHERE pack_code=?", (pack,)):
            included[row["item_code"]] = pack
    notes, normalized = [], []
    for line in lines:
        if line["code"] in included:
            notes.append(f"{line['code']} retiré : déjà inclus dans le pack {included[line['code']]}")
        else:
            normalized.append(line)
    return normalized, notes


def _validate_selection(con, selection: dict, candidates: list[dict], needs: str, budget: float | None, constraints: str) -> tuple[list[str], list[dict], list[dict]]:
    by_code = {row["code"]: row for row in candidates}
    normalized, _ = _remove_pack_duplicates(con, selection["lines"])
    chosen = []
    errors: list[str] = []
    for line in normalized:
        row = by_code.get(line["code"])
        if not row:
            errors.append(f"Code absent du catalogue candidat : {line['code']}")
            continue
        copy = dict(row); copy["quantity"] = line["quantity"]
        chosen.append(copy)
        if not _available(copy):
            errors.append(f"Article indisponible : {copy['code']}")
    profile = _request_profile(needs, constraints)
    roles = {_role(row) for row in chosen}
    for role in profile["required_roles"]:
        if role not in roles:
            errors.append(f"Composant indispensable manquant : {role}")
    if profile["brand"]:
        cpus = [row for row in chosen if _role(row) == "cpu"]
        if not cpus or profile["brand"] not in normalize_key(" ".join(str(cpus[0].get(k) or "") for k in ("brand", "designation"))):
            errors.append(f"Contrainte processeur {profile['brand'].upper()} non respectée")
    finance = calculate(chosen)
    if budget is not None and finance["total_ttc"] > float(budget) + 0.01:
        errors.append(f"Budget dépassé : {finance['total_ttc']:.2f} € TTC pour {float(budget):.2f} € maximum")
    compatibility = check_compatibility(chosen, _role)
    errors.extend(issue["message"] for issue in compatibility if issue["severity"] == "error")
    return errors, chosen, compatibility


def _insert_proposal(con, relation_id: int, variant: str, parent_id: int | None, selection: dict, chosen: list[dict], compatibility: list[dict], attempts: int) -> int:
    finance = calculate(chosen)
    status = "error" if any(x["severity"] == "error" for x in compatibility) else "warning" if compatibility else "ok"
    proposal_id = _insert_compatible(con, "proposals_v4", {
        "quote_id": relation_id,
        "parent_id": parent_id,
        "variant_type": variant,
        "title": selection["title"],
        "summary": selection["summary"],
        "arguments_json": json.dumps(selection["arguments"], ensure_ascii=False),
        "total_ttc": finance["total_ttc"],
        "revenue_ht": finance["revenue_ht"],
        "purchase_total_ht": finance["purchase_total_ht"],
        "gross_margin_ht": finance["gross_margin_ht"],
        "markup_rate": finance["markup_rate"],
        "margin_rate": finance["margin_rate"],
        "compatibility_status": status,
        "compatibility_json": json.dumps(compatibility, ensure_ascii=False),
        "ai_status": "ok" if attempts == 1 else "corrected",
        "selected": 1 if variant == "main" else 0,
        "created_at": utcnow(),
    })
    for position, row in enumerate(chosen):
        price = row.get("sale_price_ttc") if row.get("sale_price_ttc") is not None else row.get("price") or 0
        quantity = float(row["quantity"])
        purchase = row.get("purchase_price_ht")
        line_purchase = round(float(purchase) * quantity, 2) if purchase is not None else None
        _insert_compatible(con, "proposal_lines_v4", {
            "proposal_id": proposal_id,
            "product_code": row["code"],
            "quantity": quantity,
            # Compact V0.4.2 names.
            "designation_snapshot": row["designation"],
            "sale_price_ttc": price,
            "purchase_price_ht": purchase,
            # Original V0.4 production snapshot names.
            "designation": row["designation"],
            "article_type": row.get("article_type") or "hardware",
            "unit_sale_ttc": price,
            "unit_purchase_ht": purchase,
            "vat_rate": float(row.get("vat_rate") or 20),
            "line_total_ttc": round(float(price) * quantity, 2),
            "line_purchase_ht": line_purchase,
            "stock_shop": int(float(row.get("stock_shop") or 0)),
            "stock_central": int(float(row.get("stock_central") or 0)),
            "included_by_pack": None,
            "position": position,
            "technical_json": json.dumps(effective_technical(_DictRow(row)), ensure_ascii=False),
            "knowledge_text": row.get("knowledge_text") or "",
            "image_url": row.get("image_url") or "",
        })
    return proposal_id


def create_quote(con, customer_name: str, needs: str, budget: float | None, constraints: str) -> tuple[int, int]:
    now = utcnow()
    # The quotes table predates the V0.4 proposal tables.  Real V0.3 databases
    # retain four NOT NULL columns (client_need, budget_ttc, strategy and
    # quote_json), while a new V0.4 installation has the smaller schema from
    # app.db.SCHEMA.  CREATE TABLE IF NOT EXISTS deliberately does not rebuild
    # the historical table, so every new write must adapt to the columns that
    # are actually present.
    request_snapshot = json.dumps(
        {
            "items": [],
            "request": {
                "customer_name": customer_name,
                "client_need": needs,
                "budget_ttc": budget,
                "constraints": constraints,
            },
        },
        ensure_ascii=False,
    )
    candidates = {
        # Current V0.4 columns.
        "customer_name": customer_name,
        "kind": "desktop",
        "status": "draft",
        "total": 0.0,
        "items_json": "[]",
        "ai_summary": None,
        "created_at": now,
        "updated_at": now,
        # Required columns kept by genuine V0.3.0/V0.3.1 databases.
        "client_need": needs or customer_name or "Devis IAQuote",
        "budget_ttc": float(budget) if budget is not None else 0.0,
        "strategy": "desktop",
        "quote_json": request_snapshot,
    }
    qid = _insert_compatible(con, "quotes", candidates)
    rid = _insert_compatible(con, "quote_requests_v4", {
        # Compact V0.4.2 layout.
        "quote_id": qid,
        "customer_name": customer_name,
        "constraints": constraints,
        # Original V0.4 production layout.
        "client_name": customer_name,
        "constraints_text": constraints,
        "status": "generating",
        "selected_proposal_id": None,
        # Shared fields.
        "needs": needs,
        "budget_ttc": budget,
        "created_at": now,
        "updated_at": now,
    })
    return qid, rid


def generate_proposal(con, config: dict, quote_id: int | None, needs: str, budget: float | None, constraints: str, variant: str = "main", parent_id: int | None = None, progress: Callable[[str, int, dict], None] | None = None, request_id: int | None = None) -> tuple[int, dict]:
    started = time.monotonic()
    notify = progress or (lambda stage, pct, meta: None)
    notify("analyse", 12, {})
    candidates = _candidate_rows(con, needs, budget, constraints, int(config.get("GENERATION_CANDIDATES_PER_ROLE", 18)))
    if not candidates:
        raise ValueError("Aucun article disponible ne correspond au catalogue exploitable.")
    profile = _request_profile(needs, constraints)
    missing_pool = [role for role in profile["required_roles"] if not any(_role(row) == role for row in candidates)]
    if missing_pool:
        raise ValueError("Le catalogue disponible ne contient pas les composants requis : " + ", ".join(missing_pool))
    notify("preselection", 30, {"candidate_count": len(candidates)})
    parent = [dict(r) for r in con.execute("SELECT * FROM proposal_lines_v4 WHERE proposal_id=?", (parent_id,))] if parent_id else None
    errors: list[str] = []
    max_attempts = 1 + int(config.get("OLLAMA_CORRECTION_ATTEMPTS", 2))
    for attempt in range(1, max_attempts + 1):
        notify("generation" if attempt == 1 else "correction", 35 + min(attempt, 3) * 15, {"attempt": attempt, "errors": errors})
        data = generate_json(config, SYSTEM_PROMPT, _prompt(needs, budget, constraints, candidates, variant, parent, errors))
        try:
            selection = _normalize_ai_output(data, candidates)
        except (ValueError, KeyError, TypeError) as exc:
            errors = [str(exc)]
            continue
        notify("validation", 78, {"attempt": attempt})
        errors, chosen, compatibility = _validate_selection(con, selection, candidates, needs, budget, constraints)
        if errors:
            if attempt < max_attempts:
                continue
            raise ValueError("Proposition invalide après correction : " + " | ".join(errors))
        notify("enregistrement", 92, {"attempt": attempt})
        relation_id = _proposal_relation_id(con, quote_id, request_id)
        proposal_id = _insert_proposal(con, relation_id, variant, parent_id, selection, chosen, compatibility, attempt)
        if quote_id is not None and "status" in _table_columns(con, "quotes"):
            con.execute("UPDATE quotes SET status='proposed' WHERE id=?", (quote_id,))
        _mark_request_completed(con, relation_id, proposal_id)
        result = {"proposal_id": proposal_id, "attempts": attempt, "candidate_count": len(candidates), "duration_ms": int((time.monotonic()-started)*1000), "validation_errors": [], "compatibility": compatibility}
        notify("termine", 100, result)
        return proposal_id, result
    raise ValueError("Le modèle n'a produit aucune proposition exploitable après correction.")


def get_proposal(con, proposal_id: int):
    proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (proposal_id,)).fetchone()
    if not proposal:
        return None, None, []
    relation_id = int(proposal["quote_id"])
    request_row = get_request_for_relation(con, relation_id)
    if _historical_request_schema(con):
        quote = request_row
    else:
        raw_quote = con.execute("SELECT * FROM quotes WHERE id=?", (relation_id,)).fetchone()
        quote = dict(raw_quote) if raw_quote else request_row
    line_columns = _table_columns(con, "proposal_lines_v4")
    order = "position,id" if "position" in line_columns else "id"
    raw_lines = con.execute(
        f"SELECT * FROM proposal_lines_v4 WHERE proposal_id=? ORDER BY {order}",
        (proposal_id,),
    ).fetchall()
    lines = []
    for raw in raw_lines:
        line = dict(raw)
        product = con.execute("SELECT * FROM products WHERE code=?", (line["product_code"],)).fetchone()
        product_data = dict(product) if product else {}
        line["designation_snapshot"] = line.get("designation_snapshot") or line.get("designation") or product_data.get("designation") or ""
        line["sale_price_ttc"] = line.get("sale_price_ttc") if "sale_price_ttc" in line else line.get("unit_sale_ttc")
        line["purchase_price_ht"] = line.get("purchase_price_ht") if "purchase_price_ht" in line else line.get("unit_purchase_ht")
        for name in ("article_type", "brand", "stock_shop", "stock_central", "category", "technical_json", "manual_technical_json"):
            if line.get(name) is None:
                line[name] = product_data.get(name)
        lines.append(line)
    return quote, proposal, lines