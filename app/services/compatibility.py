from __future__ import annotations

import re
from math import ceil

from .catalog import effective_technical, normalize_key


def _flatten(tech: dict, prefix: str = ""):
    """Yield normalized leaf keys, including leaves nested by an enricher."""
    for key, value in (tech or {}).items():
        path = f"{prefix} {key}".strip()
        if isinstance(value, dict):
            yield from _flatten(value, path)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield from _flatten(item, path)
                elif item not in (None, ""):
                    yield normalize_key(path).replace(" ", "_"), item
        elif value not in (None, ""):
            yield normalize_key(path).replace(" ", "_"), value


def _value(tech: dict, *names):
    wanted = {normalize_key(name).replace(" ", "_") for name in names}
    flattened = list(_flatten(tech))
    for key, value in flattened:
        tail = key.rsplit("_", 1)[-1]
        if key in wanted or tail in wanted or any(key.endswith(f"_{name}") for name in wanted):
            return value
    return None


def _number(value):
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"\d+(?:[.,]\d+)?", str(value or ""))
    return float(match.group(0).replace(",", ".")) if match else None


def _row_text(row: dict | None) -> str:
    if not row:
        return ""
    parts = [str(row.get(name) or "") for name in ("designation", "designation_snapshot", "category", "brand", "knowledge_text")]
    for key, value in _flatten(effective_technical(row)):
        parts.extend((key, str(value)))
    return normalize_key(" ".join(parts))


def _power_value(row: dict | None, *names):
    if not row:
        return None
    return _number(_value(effective_technical(row), *names))


def psu_wattage(row: dict | None) -> float | None:
    """Read nominal PSU power from JSON, with a designation fallback."""
    value = _power_value(
        row,
        "wattage", "power_w", "puissance_w", "rated_power", "rated_power_w",
        "nominal_power", "nominal_power_w", "puissance_nominale",
    )
    if value:
        return value
    raw = " ".join(str((row or {}).get(name) or "") for name in ("designation", "designation_snapshot"))
    explicit = re.search(r"(?<!\d)([3-9]\d{2}|1\d{3})\s*(?:w|watts?)\b", raw, re.I)
    if explicit:
        return float(explicit.group(1))
    model = re.search(r"(?<!\d)([3-9]\d{2}|1\d{3})(?:\+|\b)", raw)
    return float(model.group(1)) if model else None


def memory_form_factor(row: dict | None) -> str | None:
    value = _value(
        effective_technical(row or {}),
        "memory_form_factor", "ram_form_factor", "form_factor", "format_memoire", "format_ram",
    )
    text = normalize_key(f"{value or ''} {_row_text(row)}")
    if re.search(r"\bso\s*dimm\b|\bsodimm\b|memoire portable|laptop memory", text):
        return "sodimm"
    if re.search(r"\bu\s*dimm\b|\budimm\b|\bdimm\b|memoire bureau|desktop memory", text):
        return "dimm"
    return None


def cooling_kind(row: dict | None) -> str | None:
    text = _row_text(row)
    if not text:
        return None
    if re.search(r"ventilateur (?:de )?boitier|case fan|chassis fan|\barctic p\d+\b|\b(?:80|92|120|140|200)\s*mm fan\b", text):
        return "case_fan"
    if re.search(r"watercool|ventirad|cpu cooler|refroidissement (?:cpu|processeur)|\baio\b|radiateur (?:cpu|processeur)", text):
        return "cpu_cooler"
    tech = effective_technical(row or {})
    if _value(tech, "supported_sockets", "cpu_socket", "socket_cpu", "cooling_capacity_w", "max_tdp_w"):
        return "cpu_cooler"
    if re.search(r"ventilateur|\bfan\b", text):
        return "case_fan"
    return None


def estimate_power(lines: list[dict], role_getter) -> dict:
    """Estimate real system draw and a safe nominal PSU size from catalogue data."""
    by_role: dict[str, dict] = {}
    for row in lines:
        by_role.setdefault(role_getter(row), row)
    cpu, gpu = by_role.get("cpu"), by_role.get("gpu")
    cpu_w = _power_value(
        cpu, "tdp", "tdp_w", "power_w", "base_power_w", "processor_base_power",
        "ppt_w", "consumption_w", "consommation_w", "consommation", "puissance_cpu",
        "thermal_design_power", "puissance_de_base",
    )
    gpu_w = _power_value(
        gpu, "tdp", "tdp_w", "tgp", "tgp_w", "tbp", "tbp_w", "board_power",
        "board_power_w", "total_board_power", "power_w", "consumption_w",
        "consommation_w", "consommation", "puissance_gpu", "graphics_card_power",
    )
    manufacturer = _power_value(
        gpu, "recommended_psu_w", "psu_required_w", "recommended_system_power_w",
        "recommended_power_supply", "alimentation_recommandee", "puissance_alimentation_recommandee",
    )

    other_w = 50.0 if cpu else 0.0
    complete = bool(cpu_w is not None and (gpu is None or gpu_w is not None))
    draw = (cpu_w or 0.0) + (gpu_w or 0.0) + other_w if complete else None
    peak = draw * 1.30 if draw is not None else None
    calculated = ceil(peak / 50.0) * 50.0 if peak else None
    if calculated is not None:
        calculated = max(calculated, 450.0 if gpu else 300.0)
    required = calculated if calculated is not None else manufacturer
    return {
        "cpu_w": cpu_w,
        "gpu_w": gpu_w,
        "other_w": other_w,
        "estimated_draw_w": draw,
        "peak_with_headroom_w": peak,
        "required_psu_w": required,
        "manufacturer_recommendation_w": manufacturer,
        "complete": complete,
    }


def check(lines: list[dict], role_getter) -> list[dict]:
    by_role = {}
    for row in lines:
        by_role.setdefault(role_getter(row), row)
    issues: list[dict] = []

    cpu, board = by_role.get("cpu"), by_role.get("motherboard")
    if cpu and board:
        cs = _value(effective_technical(cpu), "socket", "cpu_socket", "socket_cpu")
        bs = _value(effective_technical(board), "socket", "cpu_socket", "socket_cpu")
        if cs and bs and normalize_key(str(cs)) != normalize_key(str(bs)):
            issues.append({"severity": "error", "rule": "cpu_socket", "message": f"Sockets incompatibles : processeur {cs}, carte mère {bs}."})
        elif not (cs and bs):
            issues.append({"severity": "warning", "rule": "cpu_socket", "message": "Socket processeur/carte mère incomplet : vérification manuelle requise."})

    ram = by_role.get("ram")
    if board and ram:
        bt = _value(effective_technical(board), "memory_type", "ram_type", "type_memoire", "ddr")
        rt = _value(effective_technical(ram), "memory_type", "ram_type", "type_memoire", "ddr")
        if bt and rt and normalize_key(str(bt)) != normalize_key(str(rt)):
            issues.append({"severity": "error", "rule": "memory_type", "message": f"Mémoire incompatible : carte mère {bt}, mémoire {rt}."})
        elif not (bt and rt):
            issues.append({"severity": "warning", "rule": "memory_type", "message": "Type de mémoire incomplet : vérification manuelle requise."})
        ram_format = memory_form_factor(ram)
        board_format = memory_form_factor(board)
        if ram_format == "sodimm" and board_format != "sodimm":
            issues.append({"severity": "error", "rule": "memory_form_factor", "message": "Format mémoire incompatible : module SO-DIMM portable sélectionné pour une carte mère de bureau."})
        elif ram_format and board_format and ram_format != board_format:
            issues.append({"severity": "error", "rule": "memory_form_factor", "message": f"Formats mémoire incompatibles : carte mère {board_format.upper()}, mémoire {ram_format.upper()}."})
        elif not ram_format:
            issues.append({"severity": "warning", "rule": "memory_form_factor", "message": "Format DIMM/SO-DIMM de la mémoire inconnu : vérification requise."})

    gpu, case = by_role.get("gpu"), by_role.get("case")
    if gpu and case:
        length = _number(_value(effective_technical(gpu), "length_mm", "gpu_length", "longueur_mm"))
        maximum = _number(_value(effective_technical(case), "max_gpu_length_mm", "gpu_clearance", "longueur_gpu_max"))
        if length and maximum and length > maximum:
            issues.append({"severity": "error", "rule": "gpu_length", "message": f"Carte graphique trop longue ({length:g} mm > {maximum:g} mm)."})
        elif not (length and maximum):
            issues.append({"severity": "warning", "rule": "gpu_length", "message": "Dimensions GPU/boîtier incomplètes : vérification physique requise."})

    cooler = by_role.get("cooler")
    case_fan = by_role.get("case_fan")
    if cooler and cooling_kind(cooler) == "case_fan":
        issues.append({"severity": "error", "rule": "cpu_cooling_kind", "message": "Un ventilateur de boîtier ne peut pas remplacer un ventirad ou un watercooling CPU."})
    if cpu and cooler:
        cs = _value(effective_technical(cpu), "socket", "cpu_socket", "socket_cpu")
        supported = _value(effective_technical(cooler), "supported_sockets", "cpu_socket", "socket_cpu", "sockets")
        if cs and supported and normalize_key(str(cs)) not in normalize_key(str(supported)):
            issues.append({"severity": "error", "rule": "cooler_socket", "message": f"Refroidissement CPU incompatible : socket {cs} absent des sockets pris en charge ({supported})."})
        elif not supported:
            issues.append({"severity": "warning", "rule": "cooler_socket", "message": "Compatibilité socket du refroidissement CPU inconnue : vérification requise."})
    if cpu and not cooler:
        included = _value(effective_technical(cpu), "cooler_included", "included_cooler", "ventirad_inclus", "refroidissement_inclus")
        text = _row_text(cpu)
        known_included = included is True or normalize_key(str(included or "")) in {"oui", "yes", "true", "inclus"} or "wraith" in text
        known_absent = included is False or normalize_key(str(included or "")) in {"non", "no", "false", "absent"} or bool(re.search(r"\btray\b|sans ventirad", text))
        if known_absent:
            issues.append({"severity": "error", "rule": "cpu_cooler_missing", "message": "Refroidissement CPU indispensable manquant : le processeur est fourni sans ventirad."})
        elif not known_included:
            suffix = " sélectionné" if case_fan else ""
            issues.append({"severity": "warning", "rule": "cpu_cooler_unknown", "message": f"Refroidissement CPU non documenté : confirmer la présence d'un ventirad adapté. Un ventilateur de boîtier{suffix} ne le remplace pas."})

    psu = by_role.get("psu")
    if psu:
        watt = psu_wattage(psu)
        power = estimate_power(lines, role_getter)
        required = power["required_psu_w"]
        manufacturer = power["manufacturer_recommendation_w"]
        if watt and required and watt < required:
            source = "calculés avec réserve de 30 %" if power["complete"] else "recommandés par le fabricant"
            issues.append({"severity": "error", "rule": "psu_power", "message": f"Alimentation insuffisante ({watt:g} W < {required:g} W {source})."})
        elif not watt:
            issues.append({"severity": "warning", "rule": "psu_power", "message": "Puissance nominale de l'alimentation absente : vérification requise."})
        elif power["complete"]:
            if manufacturer and watt < manufacturer:
                issues.append({"severity": "warning", "rule": "psu_manufacturer", "message": f"Le calcul de consommation accepte {watt:g} W, sous la recommandation fabricant de {manufacturer:g} W : connectique, qualité et pics transitoires à confirmer."})
        elif gpu:
            issues.append({"severity": "warning", "rule": "psu_consumption", "message": "Consommation CPU/GPU incomplète : dimensionnement fondé sur la recommandation fabricant disponible."})
    return issues
