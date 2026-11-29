from __future__ import annotations

import re
from math import ceil

from .catalog import effective_technical, normalize_key


def _value(tech: dict, *names):
    wanted = {normalize_key(name).replace(" ", "_") for name in names}
    for key, value in tech.items():
        normalized = normalize_key(str(key)).replace(" ", "_")
        if normalized in wanted and value not in (None, ""):
            return value
    return None


def _number(value):
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"\d+(?:[.,]\d+)?", str(value or ""))
    return float(match.group(0).replace(",", ".")) if match else None


def _power_value(row: dict | None, *names):
    if not row:
        return None
    return _number(_value(effective_technical(row), *names))


def estimate_power(lines: list[dict], role_getter) -> dict:
    """Estimate system draw and a safe nominal PSU size from catalogue data.

    CPU/GPU consumption is read from the effective technical JSON.  The
    manufacturer's PSU recommendation is retained separately: it is the safe
    fallback when real component consumption is missing, not a substitute for
    the actual draw when it is known.
    """
    by_role: dict[str, dict] = {}
    for row in lines:
        by_role.setdefault(role_getter(row), row)
    cpu, gpu = by_role.get("cpu"), by_role.get("gpu")
    cpu_w = _power_value(
        cpu, "tdp", "tdp_w", "power_w", "base_power_w",
        "processor_base_power", "ppt_w", "consumption_w", "consommation_w",
    )
    gpu_w = _power_value(
        gpu, "tdp", "tdp_w", "tgp", "tgp_w", "tbp", "tbp_w",
        "board_power", "board_power_w", "power_w", "consumption_w", "consommation_w",
    )
    manufacturer = _power_value(gpu, "recommended_psu_w", "psu_required_w", "recommended_system_power_w")

    # Motherboard, memory, storage, cooling, fans and conversion transients.
    # This 50 W allowance is deliberately conservative for a conventional
    # gaming desktop and is exposed in the returned diagnostic.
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

    gpu, case = by_role.get("gpu"), by_role.get("case")
    if gpu and case:
        length = _number(_value(effective_technical(gpu), "length_mm", "gpu_length", "longueur_mm"))
        maximum = _number(_value(effective_technical(case), "max_gpu_length_mm", "gpu_clearance", "longueur_gpu_max"))
        if length and maximum and length > maximum:
            issues.append({"severity": "error", "rule": "gpu_length", "message": f"Carte graphique trop longue ({length:g} mm > {maximum:g} mm)."})
        elif not (length and maximum):
            issues.append({"severity": "warning", "rule": "gpu_length", "message": "Dimensions GPU/boîtier incomplètes : vérification physique requise."})

    psu = by_role.get("psu")
    if psu:
        watt = _number(_value(effective_technical(psu), "wattage", "power_w", "puissance_w"))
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
