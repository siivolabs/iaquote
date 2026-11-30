from __future__ import annotations

"""Read the heterogeneous enriched catalogue without rewriting source JSON.

The enricher deliberately stores manufacturer labels as-is.  This module turns
those labels into a small canonical, read-only technical view used by filters
and validators.  ``manual_technical_json`` is inspected first, so a seller
correction always wins over an automatically enriched value.
"""

import json
import re
from typing import Iterable

from .catalog import normalize_key


def _row_value(row, name: str):
    if not row:
        return None
    try:
        return row[name] if name in row.keys() else None
    except (AttributeError, KeyError, TypeError):
        return row.get(name) if isinstance(row, dict) else None


def _as_dict(value) -> dict:
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _flatten(value: dict, prefix: str = "") -> Iterable[tuple[str, object]]:
    for key, item in (value or {}).items():
        path = normalize_key(f"{prefix} {key}".strip())
        if isinstance(item, dict):
            yield from _flatten(item, path)
        elif isinstance(item, list):
            for child in item:
                if isinstance(child, dict):
                    yield from _flatten(child, path)
                elif child not in (None, ""):
                    yield path, child
        elif item not in (None, ""):
            yield path, item


def _entries(row) -> list[tuple[str, object]]:
    # Manual values are intentionally first.  A canonical manual key such as
    # ``socket`` must override a differently-labelled enriched source key.
    manual = _as_dict(_row_value(row, "manual_technical_json"))
    base = _as_dict(_row_value(row, "technical_json"))
    return [*_flatten(manual), *_flatten(base)]


def _find(entries, *aliases: str):
    wanted = [normalize_key(alias) for alias in aliases]
    for key, value in entries:
        if key in wanted or any(key.endswith(f" {alias}") for alias in wanted):
            return value
    return None


def _find_all(entries, *aliases: str) -> list:
    wanted = [normalize_key(alias) for alias in aliases]
    return [
        value for key, value in entries
        if key in wanted or any(key.endswith(f" {alias}") for alias in wanted)
    ]


def _number(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:[.,]\d+)?", re.sub(r"\s+", " ", str(value or "")))
    return float(match.group(0).replace(",", ".")) if match else None


def _truth(value) -> bool | None:
    if isinstance(value, bool):
        return value
    text = normalize_key(str(value or "")).strip()
    if text in {"1", "true", "yes", "oui", "inclus", "incluse", "fourni", "fournie", "present", "presente", "requis"}:
        return True
    if text in {"0", "false", "no", "non", "absent", "absente", "aucun", "aucune", "n a", "na", "not applicable"}:
        return False
    return None


def _designation_text(row) -> str:
    return normalize_key(" ".join(str(_row_value(row, key) or "") for key in (
        "designation", "designation_snapshot", "category", "brand", "knowledge_text",
    )))


def _socket_tokens(values) -> set[str]:
    text = normalize_key(" ".join(str(value) for value in values if value not in (None, "")))
    tokens = re.findall(r"\b(?:am[2345]|fm[12]|lga\s*\d{3,4}|strx\d*|tr4)\b", text)
    return {re.sub(r"\s+", "", token) for token in tokens}


def normalized_technical(row) -> dict:
    """Return canonical values derived from source JSON, without persisting them."""
    entries = _entries(row)
    designation = _designation_text(row)
    result: dict[str, object] = {}

    socket_values = _find_all(
        entries,
        "socket", "cpu socket", "socket cpu", "socket processeur",
        "support du processeur", "support processeur", "sockets compatibles",
        "supported sockets", "socket s",
    )
    sockets = _socket_tokens(socket_values)
    if sockets:
        result["sockets"] = sorted(sockets)
        result["socket"] = sorted(sockets)[0] if len(sockets) == 1 else None

    memory_values = _find_all(
        entries,
        "memory type", "supported memory", "supported memory types", "ram type",
        "type memoire", "type de memoire", "controleur memoire",
        "frequence s memoire", "norme memoire", "ddr",
    )
    memory_text = normalize_key(" ".join(str(value) for value in memory_values))
    memory_types = sorted(set(re.findall(r"\bddr[345]\b", memory_text)))
    if memory_types:
        result["memory_types"] = memory_types
        result["memory_type"] = memory_types[0] if len(memory_types) == 1 else None

    form_value = _find(
        entries,
        "memory form factor", "ram form factor", "format memoire", "format de memoire",
        "format ram", "type de module",
    )
    form_text = normalize_key(f"{form_value or ''} {designation}")
    if re.search(r"\bso\s*dimm\b|\bsodimm\b|memoire portable", form_text):
        result["memory_form_factor"] = "sodimm"
    elif re.search(r"\bu\s*dimm\b|\budimm\b|\bdimm\b|memoire pc|ordinateur de bureau", form_text):
        result["memory_form_factor"] = "dimm"

    tdp = _number(_find(entries, "tdp", "tdp w", "thermal design power", "processor base power", "puissance de base"))
    if tdp is not None:
        result["tdp_w"] = tdp

    supplied = _find(
        entries,
        "cooler included", "included cooler", "ventirad inclus", "refroidissement inclus",
        "ventilateur fourni", "ventilateur inclus",
    )
    supplied_truth = _truth(supplied)
    if supplied_truth is not None:
        result["cooler_included"] = supplied_truth

    nvme_raw = _find(entries, "nvme", "compatible nvme")
    nvme = _truth(nvme_raw)
    interface_values = _find_all(
        entries,
        "storage interface", "interface", "interface avec l ordinateur",
        "principales caracteristiques", "bus", "format m 2",
    )
    interface_text = normalize_key(" ".join(str(value) for value in interface_values))
    if nvme is None:
        if re.search(r"\bnvme\b", interface_text):
            nvme = True
        elif re.search(r"\bserial ata\b|\bsata\b", interface_text):
            nvme = False
    if nvme is not None:
        result["nvme"] = nvme
    if nvme is True:
        result["storage_interface"] = "nvme"
    elif re.search(r"\bserial ata\b|\bsata\b", interface_text):
        result["storage_interface"] = "sata"
    elif re.search(r"\bpcie\b|\bpci express\b", interface_text):
        result["storage_interface"] = "pcie"

    capacity = _number(_find(entries, "capacity gb", "capacite", "capacite stockage"))
    if capacity is not None:
        result["capacity_gb"] = capacity

    power = _number(_find(
        entries,
        "power w", "consumption w", "consommation w", "consommation",
        "board power", "total board power", "tgp", "tbp", "puissance gpu",
    ))
    if power is not None:
        result["power_w"] = power

    recommended_psu = _number(_find(
        entries,
        "recommended psu w", "psu required w", "recommended system power w",
        "recommended power supply", "alimentation recommandee", "puissance alimentation recommandee",
    ))
    if recommended_psu is not None:
        result["recommended_psu_w"] = recommended_psu

    wattage = _number(_find(
        entries,
        "wattage", "rated power", "rated power w", "nominal power", "nominal power w",
        "puissance nominale", "puissance w",
    ))
    if wattage is not None:
        result["wattage_w"] = wattage

    length = _number(_find(entries, "length mm", "gpu length", "longueur", "longueur carte graphique"))
    if length is not None:
        result["length_mm"] = length
    thickness = _number(_find(entries, "thickness mm", "epaisseur", "largeur slots"))
    if thickness is not None:
        result["thickness_mm"] = thickness
    max_gpu = _number(_find(
        entries,
        "max gpu length mm", "gpu clearance", "longueur gpu max",
        "longueur maximale carte graphique", "longueur carte graphique maximale",
    ))
    if max_gpu is not None:
        result["max_gpu_length_mm"] = max_gpu
    cooler_height = _number(_find(entries, "height mm", "cooler height mm", "hauteur ventirad"))
    if cooler_height is not None:
        result["cooler_height_mm"] = cooler_height
    max_cooler = _number(_find(
        entries,
        "max cpu cooler height mm", "cooler clearance mm", "hauteur ventirad max",
        "hauteur maximale ventirad",
    ))
    if max_cooler is not None:
        result["max_cpu_cooler_height_mm"] = max_cooler
    cooling_capacity = _number(_find(entries, "cooling capacity w", "max tdp w", "tdp support", "tdp max"))
    if cooling_capacity is not None:
        result["cooling_capacity_w"] = cooling_capacity

    chipset = _find(entries, "chipset", "chipset carte mere", "compatibilite chipset carte mere")
    if chipset not in (None, ""):
        result["chipset"] = re.sub(r"\s+", " ", str(chipset)).strip()

    graphics = _find(entries, "integrated graphics", "chipset graphique", "partie graphique integree")
    if graphics not in (None, ""):
        graphics_text = normalize_key(str(graphics))
        result["integrated_graphics"] = graphics_text not in {"aucun", "aucune", "non", "no", "absent"}

    power_connectors = _find(entries, "power connectors", "required power connectors", "connecteur s alimentation", "connecteurs alimentation")
    if power_connectors not in (None, ""):
        result["power_connectors"] = re.sub(r"\s+", " ", str(power_connectors)).strip()
    pcie_connectors = _find(entries, "pcie connectors", "gpu connectors", "connecteurs pcie")
    if pcie_connectors not in (None, ""):
        result["pcie_connectors"] = re.sub(r"\s+", " ", str(pcie_connectors)).strip()

    generation = _find(entries, "cpu generation", "processor generation", "generation processeur", "plateforme proc")
    if generation not in (None, ""):
        result["cpu_generation"] = normalize_key(str(generation))

    return {key: value for key, value in result.items() if value not in (None, "", [], {})}
