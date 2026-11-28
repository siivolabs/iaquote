from __future__ import annotations

import re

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
        gpu_power = _number(_value(effective_technical(gpu), "recommended_psu_w", "psu_required_w")) if gpu else None
        if watt and gpu_power and watt < gpu_power:
            issues.append({"severity": "error", "rule": "psu_power", "message": f"Alimentation insuffisante ({watt:g} W < {gpu_power:g} W recommandé)."})
        elif gpu and not (watt and gpu_power):
            issues.append({"severity": "warning", "rule": "psu_power", "message": "Puissance d'alimentation incomplète : vérification requise."})
    return issues
