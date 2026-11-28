from __future__ import annotations

import re
import unicodedata
from typing import Any

from .catalog import effective_technical, normalize_key


def _flat(data: dict, prefix: str = "") -> dict[str, Any]:
    out = {}
    for key, value in data.items():
        name = normalize_key(f"{prefix} {key}").replace(" ", "_")
        if isinstance(value, dict):
            out.update(_flat(value, name))
        else:
            out[name] = value
    return out


def _find(data: dict, names: tuple[str, ...]):
    normalized = {normalize_key(k).replace(" ", "_"): v for k, v in data.items()}
    for name in names:
        target = normalize_key(name).replace(" ", "_")
        for key, value in normalized.items():
            if key == target or key.endswith("_" + target):
                return value
    return None


def _canon(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", "", text)


def _number(value: Any):
    if value is None:
        return None
    match = re.search(r"-?\d+(?:[.,]\d+)?", str(value))
    return float(match.group().replace(",", ".")) if match else None


def _role(row) -> str:
    text = normalize_key(f"{row['designation']} {row['category']}")
    aliases = [
        ("cpu", ("processeur", " cpu ", "ryzen", "core i")),
        ("motherboard", ("carte mere", "motherboard")),
        ("ram", ("memoire", "ram", "ddr4", "ddr5")),
        ("gpu", ("carte graphique", "geforce", "radeon", " gpu ")),
        ("psu", ("alimentation", "power supply", " psu ")),
        ("case", ("boitier", "case", "chassis")),
        ("cooler", ("ventirad", "watercooling", "refroidissement", "cooler", "aio")),
    ]
    padded = f" {text} "
    for role, tokens in aliases:
        if any(token in padded for token in tokens):
            return role
    return "other"


def check(rows: list) -> dict:
    by_role: dict[str, list[tuple[Any, dict]]] = {}
    for row in rows:
        by_role.setdefault(_role(row), []).append((row, _flat(effective_technical(row))))
    results = []

    def add(severity: str, rule: str, message: str):
        results.append({"severity": severity, "rule": rule, "message": message})

    cpu = (by_role.get("cpu") or [(None, {})])[0]
    board = (by_role.get("motherboard") or [(None, {})])[0]
    if cpu[0] and board[0]:
        a = _find(cpu[1], ("socket", "cpu_socket")); b = _find(board[1], ("socket", "cpu_socket", "supported_socket"))
        if a and b and _canon(a) != _canon(b):
            add("blocked", "cpu_socket", f"Sockets incompatibles : {a} / {b}.")
        elif not a or not b:
            add("warning", "cpu_socket", "Socket processeur/carte mère incomplet : vérification manuelle requise.")
        else:
            add("ok", "cpu_socket", f"Socket compatible : {a}.")
    ram = (by_role.get("ram") or [(None, {})])[0]
    if ram[0] and board[0]:
        a = _find(ram[1], ("memory_type", "type", "ram_type", "ddr")); b = _find(board[1], ("memory_type", "ram_type", "supported_memory", "ddr"))
        if a and b and _canon(a) not in _canon(b) and _canon(b) not in _canon(a):
            add("blocked", "memory_type", f"Mémoire incompatible : {a} / {b}.")
        elif not a or not b:
            add("warning", "memory_type", "Type de mémoire incomplet : vérification manuelle requise.")
        else:
            add("ok", "memory_type", f"Mémoire compatible : {a}.")
    gpu = (by_role.get("gpu") or [(None, {})])[0]
    case = (by_role.get("case") or [(None, {})])[0]
    if gpu[0] and case[0]:
        length = _number(_find(gpu[1], ("length_mm", "gpu_length_mm", "longueur_mm", "length")))
        maximum = _number(_find(case[1], ("max_gpu_length_mm", "gpu_max_length_mm", "longueur_gpu_max_mm")))
        if length is not None and maximum is not None and length > maximum:
            add("blocked", "gpu_length", f"Carte graphique trop longue : {length:g} mm > {maximum:g} mm.")
        elif length is None or maximum is None:
            add("warning", "gpu_length", "Dimensions GPU/boîtier incomplètes : vérification physique requise.")
        else:
            add("ok", "gpu_length", f"Longueur GPU compatible ({length:g}/{maximum:g} mm).")
    psu = (by_role.get("psu") or [(None, {})])[0]
    if gpu[0] and psu[0]:
        required = _number(_find(gpu[1], ("recommended_psu_w", "psu_recommended_w", "alimentation_recommandee_w")))
        supplied = _number(_find(psu[1], ("power_w", "wattage", "puissance_w")))
        if required is not None and supplied is not None and supplied < required:
            add("blocked", "psu_power", f"Alimentation insuffisante : {supplied:g} W < {required:g} W recommandés.")
        elif required is None or supplied is None:
            add("warning", "psu_power", "Puissance d'alimentation incomplète : vérification requise.")
        else:
            add("ok", "psu_power", f"Puissance d'alimentation cohérente ({supplied:g} W).")
    if not results:
        add("warning", "scope", "Aucune paire critique vérifiable dans cette proposition.")
    status = "blocked" if any(r["severity"] == "blocked" for r in results) else "warning" if any(r["severity"] == "warning" for r in results) else "ok"
    return {"status": status, "results": results}
