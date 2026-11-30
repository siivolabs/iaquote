from __future__ import annotations

"""Persist a traceable canonical view without altering enriched source data."""

import hashlib
import json
from dataclasses import dataclass

from ..db import utcnow
from .normalization import normalized_technical


@dataclass(frozen=True)
class Qualification:
    normalized: dict
    status: str
    confidence: float
    issues: list[dict]
    source_hash: str
    role: str


def _as_dict(value) -> dict:
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _row_dict(row) -> dict:
    if isinstance(row, dict):
        return dict(row)
    return {key: row[key] for key in row.keys()}


def qualification_source_hash(row) -> str:
    data = _row_dict(row)
    source = {
        key: data.get(key)
        for key in (
            "code", "designation", "category", "article_type", "brand",
            "technical_json", "manual_technical_json",
        )
    }
    raw = json.dumps(source, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


_REQUIRED_ANY = {
    "cpu": (("socket", "sockets"), ("tdp_w", "cooler_included")),
    "motherboard": (("socket", "sockets"), ("memory_type", "memory_types")),
    "ram": (("memory_type", "memory_types"), ("capacity_gb", "memory_form_factor")),
    "storage": (("storage_interface", "nvme"), ("capacity_gb",)),
    "removable_storage": (("capacity_gb",),),
    "external_storage": (("capacity_gb",),),
    "gpu": (("length_mm", "power_w", "recommended_psu_w"),),
    "psu": (("wattage_w",),),
    "case": (("max_gpu_length_mm", "max_cpu_cooler_height_mm"),),
    "cooler": (("socket", "sockets", "cooling_capacity_w", "cooler_height_mm"),),
}

_NON_APPLICABLE_ROLES = {"accessory", "power_accessory"}

_ROLE_ALLOWED_FIELDS = {
    "ram": {"memory_type", "memory_types", "memory_form_factor", "capacity_gb"},
    "storage": {"storage_interface", "nvme", "capacity_gb", "length_mm", "thickness_mm"},
    "removable_storage": {"capacity_gb"},
    "external_storage": {"storage_interface", "nvme", "capacity_gb", "length_mm", "thickness_mm"},
    "power_accessory": {"power_connectors", "pcie_connectors"},
}


def _primary_role(data: dict) -> str:
    # Delayed import avoids a normalization/proposal import cycle.
    from .proposals import _role, functional_family

    try:
        role = _role(data)
        family = functional_family(data)
        if role == "storage" and family in {"removable_storage", "external_storage", "storage"}:
            return family
        if role == "accessory" and family == "power_accessory":
            return family
        return role
    except Exception:
        return str(data.get("article_type") or "other")


def _role_appropriate_normalized(data: dict, role: str, normalized: dict) -> dict:
    """Remove automatic fields that do not describe the article's function.

    The enriched source is never rewritten. Canonical values explicitly
    supplied by a seller remain preserved even when they fall outside the
    automatic family allow-list.
    """
    allowed = _ROLE_ALLOWED_FIELDS.get(role)
    if allowed is None:
        return normalized
    manual_only = {
        **data,
        "technical_json": "{}",
        "normalized_technical_json": "{}",
    }
    manual_keys = set(normalized_technical(manual_only))
    return {
        key: value
        for key, value in normalized.items()
        if key in allowed or key in manual_keys
    }


def qualify_product(row) -> Qualification:
    data = _row_dict(row)
    role = _primary_role(data)
    normalized = normalized_technical({**data, "normalized_technical_json": "{}"})
    normalized = _role_appropriate_normalized(data, role, normalized)
    manual = _as_dict(data.get("manual_technical_json"))
    issues: list[dict] = []

    sockets = normalized.get("sockets") or []
    if len(sockets) > 1 and not any(key in manual for key in ("socket", "sockets", "supported_sockets")):
        issues.append({
            "severity": "warning", "code": "ambiguous_socket",
            "message": "Plusieurs sockets sont présents dans les données source ; une validation vendeur est nécessaire.",
        })
    memory_types = normalized.get("memory_types") or []
    if len(memory_types) > 1 and not any(key in manual for key in ("memory_type", "memory_types", "supported_memory")):
        issues.append({
            "severity": "warning", "code": "ambiguous_memory",
            "message": "Plusieurs générations de mémoire sont présentes ; une validation vendeur est nécessaire.",
        })

    if str(data.get("article_type") or "hardware") in {"service", "software", "pack"} or role in _NON_APPLICABLE_ROLES:
        status, confidence = "not_applicable", 1.0
    elif not normalized:
        status, confidence = "insufficient", 0.0
        issues.append({
            "severity": "warning", "code": "insufficient_data",
            "message": "Aucune caractéristique canonique fiable n'a pu être extraite.",
        })
    else:
        missing_groups = []
        for aliases in _REQUIRED_ANY.get(role, ()):
            if not any(normalized.get(alias) not in (None, "", [], {}) for alias in aliases):
                missing_groups.append(" / ".join(aliases))
        if missing_groups:
            issues.append({
                "severity": "warning", "code": "missing_role_fields",
                "message": "Informations utiles manquantes pour %s : %s." % (role, ", ".join(missing_groups)),
            })
        status = "needs_review" if issues else "qualified"
        confidence = 0.6 if issues else 1.0

    return Qualification(
        normalized=normalized,
        status=status,
        confidence=confidence,
        issues=issues,
        source_hash=qualification_source_hash(data),
        role=role,
    )


def persist_qualification(con, code: str) -> Qualification:
    row = con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone()
    if not row:
        raise ValueError(f"Article introuvable : {code}")
    result = qualify_product(row)
    con.execute(
        """UPDATE products
           SET normalized_technical_json=?,qualification_status=?,qualification_issues_json=?,
               qualification_confidence=?,qualification_source_hash=?,qualified_at=?
           WHERE code=?""",
        (
            json.dumps(result.normalized, ensure_ascii=False, sort_keys=True),
            result.status,
            json.dumps(result.issues, ensure_ascii=False),
            result.confidence,
            result.source_hash,
            utcnow(),
            code,
        ),
    )
    return result


def qualify_catalog(con, *, only_unqualified: bool = False) -> dict:
    now = utcnow()
    con.execute(
        """INSERT INTO qualification_runs(status,total_items,qualified_items,review_items,
                                           insufficient_items,not_applicable_items,error_items,created_at,updated_at)
           VALUES('running',0,0,0,0,0,0,?,?)""",
        (now, now),
    )
    run_id = int(con.execute("SELECT last_insert_rowid()").fetchone()[0])
    query = "SELECT code FROM products WHERE active=1"
    if only_unqualified:
        query += " AND COALESCE(qualification_status,'unqualified')='unqualified'"
    codes = [row[0] for row in con.execute(query + " ORDER BY code")]
    counts = {"qualified": 0, "needs_review": 0, "insufficient": 0, "not_applicable": 0, "error": 0}
    for code in codes:
        try:
            result = persist_qualification(con, code)
            counts[result.status] = counts.get(result.status, 0) + 1
        except Exception as exc:
            counts["error"] += 1
            con.execute(
                """UPDATE products SET qualification_status='error',qualification_issues_json=?,
                       qualification_confidence=0,qualified_at=? WHERE code=?""",
                (json.dumps([{"severity": "error", "code": "qualification_error", "message": str(exc)[:500]}], ensure_ascii=False), utcnow(), code),
            )
    con.execute(
        """UPDATE qualification_runs SET status='completed',total_items=?,qualified_items=?,
               review_items=?,insufficient_items=?,not_applicable_items=?,error_items=?,updated_at=? WHERE id=?""",
        (len(codes), counts["qualified"], counts["needs_review"], counts["insufficient"], counts["not_applicable"], counts["error"], utcnow(), run_id),
    )
    return {"run_id": run_id, "total": len(codes), **counts}


def qualification_stats(con) -> dict:
    rows = con.execute(
        """SELECT COALESCE(qualification_status,'unqualified') AS status,COUNT(*) AS count
           FROM products WHERE active=1 GROUP BY COALESCE(qualification_status,'unqualified')"""
    ).fetchall()
    result = {"qualified": 0, "needs_review": 0, "insufficient": 0, "not_applicable": 0, "error": 0, "unqualified": 0}
    for row in rows:
        result[row["status"]] = int(row["count"])
    result["total"] = sum(result.values())
    return result
