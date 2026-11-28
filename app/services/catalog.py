from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from typing import Any, Iterable

from ..db import utcnow

ARTICLE_TYPES = {"hardware", "software", "service", "pack"}
COMMERCIAL_STATUSES = {"active", "obsolete", "retired"}

CSV_ALIASES = {
    "code": ("code", "reference", "référence", "code article", "ref"),
    "family_code": ("family_code", "famille", "code famille"),
    "designation": ("designation", "désignation", "produit", "libelle", "libellé"),
    "category": ("category", "categorie", "catégorie", "famille produit"),
    "brand": ("brand", "marque"),
    "reference_type": ("reference_type", "type reference", "type référence"),
    "purchase_price_ht": ("purchase_price_ht", "prix achat ht", "cout achat ht", "coût achat ht", "pa ht"),
    "margin_ht": ("margin_ht", "marge ht", "marge"),
    "margin_rate": ("margin_rate", "taux marge", "taux de marge"),
    "crossed_price": ("crossed_price", "prix barre", "prix barré"),
    "sale_price_ttc": ("sale_price_ttc", "prix vente ttc", "prix ttc", "pv ttc", "prix"),
    "stock_central": ("stock_central", "stock central", "central"),
    "stock_shop": ("stock_shop", "stock boutique", "boutique", "stock magasin"),
    "orders_pending": ("orders_pending", "commandes en cours", "commande en cours"),
    "obsolete": ("obsolete", "obsolète", "obsolescence"),
    "sales_7d": ("sales_7d", "ventes 7j"),
    "sales_14d": ("sales_14d", "ventes 14j"),
    "sales_28d": ("sales_28d", "ventes 28j"),
    "representative": ("representative", "representant", "représentant"),
    "source_updated_at": ("source_updated_at", "date mise a jour", "date mise à jour"),
}


def normalize_key(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def parse_number(value: Any, default: float | None = None) -> float | None:
    if value is None or str(value).strip() == "":
        return default
    text = str(value).strip().replace("\u202f", "").replace(" ", "").replace("€", "").replace("%", "")
    if text.count(",") == 1 and text.count(".") == 0:
        text = text.replace(",", ".")
    elif text.count(",") and text.count("."):
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return default


def parse_bool(value: Any) -> int:
    return 1 if normalize_key(str(value)) in {"1", "true", "oui", "yes", "obsolete", "obsolet"} else 0


def classify_article(designation: str, category: str = "", technical: dict | None = None) -> str:
    text = normalize_key(f"{designation} {category} {json.dumps(technical or {}, ensure_ascii=False)}")
    if any(token in text for token in ("pack ", "bundle", "forfait")):
        return "pack"
    if any(token in text for token in ("montage", "installation", "mise a jour", "diagnostic", "prestation", "main d oeuvre", "service")):
        return "service"
    if any(token in text for token in ("windows", "licence", "license", "antivirus", "office", "logiciel", "software")):
        return "software"
    return "hardware"


def effective_technical(row: Any) -> dict:
    def load(value):
        try:
            obj = json.loads(value or "{}")
            return obj if isinstance(obj, dict) else {}
        except (TypeError, ValueError):
            return {}
    base = load(row["technical_json"] if "technical_json" in row.keys() else "{}")
    manual = load(row["technical_manual_json"] if "technical_manual_json" in row.keys() else "{}")
    return deep_merge(base, manual)


def deep_merge(base: dict, override: dict) -> dict:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def get_product(con, code: str):
    return con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone()


def list_products(con, search: str = "", article_type: str = "", limit: int = 500):
    where, params = ["1=1"], []
    if search:
        where.append("(code LIKE ? OR designation LIKE ? OR category LIKE ? OR brand LIKE ?)")
        term = f"%{search}%"
        params.extend([term] * 4)
    if article_type in ARTICLE_TYPES:
        where.append("article_type=?")
        params.append(article_type)
    params.append(limit)
    return con.execute(
        f"SELECT * FROM products WHERE {' AND '.join(where)} ORDER BY designation COLLATE NOCASE LIMIT ?", params
    ).fetchall()


def save_product(con, data: dict, existing=None) -> str:
    code = str(data.get("code") or "").strip()
    if not code:
        raise ValueError("Le code article est obligatoire.")
    designation = str(data.get("designation") or "").strip()
    if not designation:
        raise ValueError("La désignation est obligatoire.")
    type_choice = str(data.get("article_type") or "auto")
    technical_manual = data.get("technical_manual_json", {})
    if isinstance(technical_manual, str):
        technical_manual = json.loads(technical_manual or "{}")
    if not isinstance(technical_manual, dict):
        raise ValueError("Les caractéristiques techniques doivent être un objet JSON.")
    if type_choice not in ARTICLE_TYPES:
        article_type, type_source = classify_article(designation, str(data.get("category") or ""), technical_manual), "automatic"
    else:
        article_type, type_source = type_choice, "manual"
    commercial = str(data.get("commercial_status") or "active")
    if commercial not in COMMERCIAL_STATUSES:
        commercial = "active"
    now = utcnow()
    values = {
        "code": code,
        "designation": designation,
        "family_code": str(data.get("family_code") or ""),
        "category": str(data.get("category") or ""),
        "brand": str(data.get("brand") or ""),
        "reference_type": str(data.get("reference_type") or ""),
        "purchase_price_ht": parse_number(data.get("purchase_price_ht")),
        "sale_price_ttc": parse_number(data.get("sale_price_ttc"), 0.0),
        "price": parse_number(data.get("sale_price_ttc"), 0.0),
        "stock_shop": int(parse_number(data.get("stock_shop"), 0) or 0),
        "stock_central": int(parse_number(data.get("stock_central"), 0) or 0),
        "stock": int(parse_number(data.get("stock_shop"), 0) or 0),
        "orders_pending": int(parse_number(data.get("orders_pending"), 0) or 0),
        "article_type": article_type,
        "type_source": type_source,
        "technical_manual_json": json.dumps(technical_manual, ensure_ascii=False, sort_keys=True),
        "knowledge_text": str(data.get("knowledge_text") or "").strip(),
        "commercial_status": commercial,
        "obsolete": 1 if commercial == "obsolete" else 0,
        "active": 0 if commercial == "retired" else 1,
        "enrichment_enabled": 1 if article_type == "hardware" and str(data.get("enrichment_enabled", "1")) not in {"0", "false"} else 0,
        "image_url": str(data.get("image_url") or "").strip(),
        "vat_rate": parse_number(data.get("vat_rate"), 20.0) or 0.0,
        "csv_managed": int(existing["csv_managed"]) if existing is not None else 0,
        "updated_at": now,
    }
    manual_fields = set()
    if existing is not None:
        try:
            manual_fields.update(json.loads(existing["manual_fields_json"] or "[]"))
        except ValueError:
            pass
    if str(data.get("protect_manual", "1")) not in {"0", "false"}:
        manual_fields.update(k for k in values if k not in {"updated_at", "csv_managed", "stock", "price", "obsolete", "active"})
    values["manual_fields_json"] = json.dumps(sorted(manual_fields), ensure_ascii=False)
    if existing is None:
        values["created_at"] = now
        columns = ",".join(values)
        marks = ",".join("?" for _ in values)
        con.execute(f"INSERT INTO products ({columns}) VALUES ({marks})", tuple(values.values()))
    else:
        assignments = ",".join(f"{k}=?" for k in values if k != "code")
        con.execute(f"UPDATE products SET {assignments} WHERE code=?", tuple(v for k, v in values.items() if k != "code") + (existing["code"],))
        if code != existing["code"]:
            raise ValueError("Le code article ne peut pas être modifié après création.")
    return code


def save_pack_items(con, pack_code: str, raw: str) -> None:
    con.execute("DELETE FROM pack_items WHERE pack_code=?", (pack_code,))
    if not raw.strip():
        return
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in re.split(r"[:;]", line, maxsplit=1)]
        item_code = parts[0]
        quantity = parse_number(parts[1], 1) if len(parts) > 1 else 1
        if item_code == pack_code:
            raise ValueError("Un pack ne peut pas se contenir lui-même.")
        if not get_product(con, item_code):
            raise ValueError(f"Article inclus inconnu : {item_code}")
        con.execute("INSERT INTO pack_items(pack_code,item_code,quantity) VALUES(?,?,?)", (pack_code, item_code, quantity or 1))


def pack_items_text(con, code: str) -> str:
    return "\n".join(f"{r['item_code']}:{r['quantity']:g}" for r in con.execute("SELECT * FROM pack_items WHERE pack_code=? ORDER BY item_code", (code,)))


def _map_headers(fieldnames: Iterable[str]) -> dict[str, str]:
    normalized = {normalize_key(name): name for name in fieldnames if name}
    mapped = {}
    for target, aliases in CSV_ALIASES.items():
        for alias in aliases:
            original = normalized.get(normalize_key(alias))
            if original:
                mapped[target] = original
                break
    return mapped


def import_csv(con, content: bytes) -> dict:
    text = content.decode("utf-8-sig", errors="replace")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";"
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    mapping = _map_headers(reader.fieldnames or [])
    if "code" not in mapping or "designation" not in mapping:
        raise ValueError("Le CSV doit contenir au minimum une référence et une désignation.")
    stats = {"created": 0, "updated": 0, "skipped": 0, "errors": []}
    numeric = {"purchase_price_ht", "margin_ht", "margin_rate", "crossed_price", "sale_price_ttc", "stock_central", "stock_shop", "orders_pending", "sales_7d", "sales_14d", "sales_28d"}
    now = utcnow()
    for number, source in enumerate(reader, start=2):
        code = str(source.get(mapping["code"], "")).strip()
        designation = str(source.get(mapping["designation"], "")).strip()
        if not code or not designation:
            stats["skipped"] += 1
            continue
        existing = get_product(con, code)
        manual = set()
        if existing:
            try:
                manual = set(json.loads(existing["manual_fields_json"] or "[]"))
            except ValueError:
                pass
        values = {}
        for target, source_name in mapping.items():
            if target in manual:
                continue
            raw = source.get(source_name)
            if target in numeric:
                parsed = parse_number(raw)
                if parsed is not None:
                    values[target] = int(parsed) if target.startswith("stock_") or target in {"orders_pending", "sales_7d", "sales_14d", "sales_28d"} else parsed
            elif target == "obsolete":
                values[target] = parse_bool(raw)
            else:
                values[target] = str(raw or "").strip()
        values.update({"code": code, "imported_at": now, "csv_managed": 1, "updated_at": now})
        if not existing:
            values["designation"] = values.get("designation", designation)
        if "stock_shop" in values:
            values["stock"] = values["stock_shop"]
        if "sale_price_ttc" in values:
            values["price"] = values["sale_price_ttc"]
        if "obsolete" in values:
            values["commercial_status"] = "obsolete" if values["obsolete"] else "active"
        try:
            if existing:
                assignments = ",".join(f"{k}=?" for k in values if k != "code")
                con.execute(f"UPDATE products SET {assignments} WHERE code=?", tuple(v for k, v in values.items() if k != "code") + (code,))
                stats["updated"] += 1
            else:
                values.update({
                    "article_type": classify_article(designation, values.get("category", "")), "type_source": "automatic",
                    "created_at": now, "technical_json": "{}", "technical_manual_json": "{}", "knowledge_text": "",
                    "manual_fields_json": "[]", "external_status": "unknown", "technical_confidence": "unknown",
                    "enrichment_enabled": 1, "commercial_status": values.get("commercial_status", "active"),
                })
                columns = ",".join(values)
                con.execute(f"INSERT INTO products ({columns}) VALUES ({','.join('?' for _ in values)})", tuple(values.values()))
                stats["created"] += 1
        except Exception as exc:
            stats["errors"].append(f"Ligne {number}: {exc}")
    return stats
