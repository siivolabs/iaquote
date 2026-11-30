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


def _source_entries(row) -> tuple[list[tuple[str, object]], list[tuple[str, object]]]:
    """Return manual and enriched entries separately.

    Keeping the sources separate is important: a canonical seller correction
    must replace an enriched alias, not merely be concatenated with it.
    """
    manual = _as_dict(_row_value(row, "manual_technical_json"))
    base = _as_dict(_row_value(row, "technical_json"))
    return list(_flatten(manual)), list(_flatten(base))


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
    result = {re.sub(r"\s+", "", token) for token in tokens}
    # Manufacturer sheets frequently write "Intel 1700" rather than LGA1700.
    for number in re.findall(r"\b(?:intel|socket|support(?: du)? processeur)\s*(\d{3,4})\b", text):
        result.add(f"lga{number}")
    return result


def _capacity_gb(value) -> float | None:
    number = _number(value)
    if number is None:
        return None
    text = normalize_key(str(value or ""))
    if re.search(r"\b(?:to|tb)\b", text):
        return number * 1000.0
    if re.search(r"\b(?:mo|mb)\b", text):
        return number / 1000.0
    return number


def normalized_technical(row) -> dict:
    """Return canonical values derived from source JSON, without persisting them."""
    manual_entries, base_entries = _source_entries(row)
    entries = [*manual_entries, *base_entries]
    designation = _designation_text(row)
    # A persisted qualification is a cache and a compatibility source. Fresh
    # deterministic values always override it, so product edits remain safe.
    result: dict[str, object] = dict(_as_dict(_row_value(row, "normalized_technical_json")))

    def pick(*aliases: str):
        manual_value = _find(manual_entries, *aliases)
        return manual_value if manual_value is not None else _find(base_entries, *aliases)

    def pick_all(*aliases: str) -> list:
        manual_values = _find_all(manual_entries, *aliases)
        return manual_values if manual_values else _find_all(base_entries, *aliases)

    source_text = normalize_key(" ".join(f"{key} {value}" for key, value in entries))

    socket_values = pick_all(
        "socket", "cpu socket", "socket cpu", "socket processeur",
        "support du processeur", "support processeur", "sockets compatibles",
        "supported sockets", "socket s", "processeur",
    )
    sockets = _socket_tokens(socket_values)
    if sockets:
        result["sockets"] = sorted(sockets)
        result["socket"] = sorted(sockets)[0] if len(sockets) == 1 else None

    memory_values = pick_all(
        "memory type", "supported memory", "supported memory types", "ram type",
        "type memoire", "type de memoire", "controleur memoire",
        "frequence s memoire", "norme memoire", "ddr",
    )
    memory_text = normalize_key(" ".join(str(value) for value in memory_values))
    memory_types = sorted(set(re.findall(r"\bddr[345]\b", memory_text)))
    if memory_types:
        result["memory_types"] = memory_types
        result["memory_type"] = memory_types[0] if len(memory_types) == 1 else None

    form_value = pick(
        "memory form factor", "ram form factor", "format memoire", "format de memoire",
        "format ram", "type de module",
    )
    form_text = normalize_key(f"{form_value or ''} {designation}")
    if re.search(r"\bso\s*dimm\b|\bsodimm\b|memoire portable", form_text):
        result["memory_form_factor"] = "sodimm"
    elif re.search(r"\bu\s*dimm\b|\budimm\b|\bdimm\b|memoire pc|ordinateur de bureau", form_text):
        result["memory_form_factor"] = "dimm"

    tdp = _number(pick("tdp", "tdp w", "thermal design power", "processor base power", "puissance de base"))
    if tdp is not None:
        result["tdp_w"] = tdp

    supplied = pick(
        "cooler included", "included cooler", "ventirad inclus", "refroidissement inclus",
        "ventilateur fourni", "ventilateur inclus",
    )
    supplied_truth = _truth(supplied)
    if supplied_truth is not None:
        result["cooler_included"] = supplied_truth

    nvme_raw = pick("nvme", "compatible nvme")
    nvme = _truth(nvme_raw)
    interface_values = pick_all(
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

    capacity_raw = pick("capacity gb", "capacite", "capacite stockage")
    capacity = _capacity_gb(capacity_raw)
    if capacity is None:
        match = re.search(r"\bcapacite\s+(\d+(?:[.,]\d+)?)\s*(to|tb|go|gb)\b", source_text)
        capacity = _capacity_gb(" ".join(match.groups())) if match else None
    if capacity is not None:
        result["capacity_gb"] = capacity

    power = _number(pick(
        "power w", "consumption w", "consommation w", "consommation",
        "board power", "total board power", "tgp", "tbp", "puissance gpu",
    ))
    if power is not None:
        result["power_w"] = power

    recommended_psu = _number(pick(
        "recommended psu w", "psu required w", "recommended system power w",
        "recommended power supply", "alimentation recommandee", "puissance alimentation recommandee",
    ))
    if recommended_psu is not None:
        result["recommended_psu_w"] = recommended_psu

    wattage = _number(pick(
        "wattage", "rated power", "rated power w", "nominal power", "nominal power w",
        "puissance nominale", "puissance w",
    ))
    if wattage is None:
        match = re.search(r"\bpuissance\s+(\d+(?:[.,]\d+)?)\s*w\b", source_text)
        wattage = _number(match.group(1)) if match else None
    if wattage is not None:
        result["wattage_w"] = wattage

    length = _number(pick("length mm", "gpu length", "longueur", "longueur carte graphique"))
    if length is not None:
        result["length_mm"] = length
    thickness = _number(pick("thickness mm", "epaisseur", "largeur slots"))
    if thickness is not None:
        result["thickness_mm"] = thickness
    max_gpu = _number(pick(
        "max gpu length mm", "gpu clearance", "longueur gpu max",
        "longueur maximale carte graphique", "longueur carte graphique maximale",
    ))
    if max_gpu is None:
        match = re.search(r"longueur\s+(?:max(?:imale)?\.?\s*)?(?:de la )?carte graphique\s+(\d+(?:[.,]\d+)?)\s*mm", source_text)
        max_gpu = _number(match.group(1)) if match else None
    if max_gpu is not None:
        result["max_gpu_length_mm"] = max_gpu
    cooler_height = _number(pick("height mm", "cooler height mm", "hauteur ventirad"))
    if cooler_height is None:
        # Real cooler sheets often collapse dimensions into one textual value,
        # e.g. ``Dimensions: Hauteur (ventilateur inclus) 150 mm``. Restrict
        # this fallback to an explicit height label so fan diameter or package
        # dimensions cannot silently become the cooler height.
        for dimension in pick_all("dimensions", "dimension"):
            match = re.search(
                r"\bhauteur(?:\s+(?:ventilateur|ventirad|cpu|inclus|avec)){0,4}\s*[:x-]?\s*(\d+(?:[.,]\d+)?)\s*mm\b",
                normalize_key(str(dimension)),
            )
            if match:
                cooler_height = _number(match.group(1))
                break
    if cooler_height is not None:
        result["cooler_height_mm"] = cooler_height
    max_cooler = _number(pick(
        "max cpu cooler height mm", "cooler clearance mm", "hauteur ventirad max",
        "hauteur maximale ventirad", "hauteur max ventilateur cpu",
    ))
    if max_cooler is not None:
        result["max_cpu_cooler_height_mm"] = max_cooler
    cooling_capacity = _number(pick("cooling capacity w", "max tdp w", "tdp support", "tdp max"))
    if cooling_capacity is not None:
        result["cooling_capacity_w"] = cooling_capacity

    chipset = pick("chipset", "chipset carte mere", "compatibilite chipset carte mere")
    if chipset not in (None, ""):
        result["chipset"] = re.sub(r"\s+", " ", str(chipset)).strip()

    graphics = pick("integrated graphics", "chipset graphique", "partie graphique integree")
    if graphics not in (None, ""):
        graphics_text = normalize_key(str(graphics))
        result["integrated_graphics"] = graphics_text not in {"aucun", "aucune", "non", "no", "absent"}

    power_connectors = pick("power connectors", "required power connectors", "connecteur s alimentation", "connecteurs alimentation")
    if power_connectors not in (None, ""):
        result["power_connectors"] = re.sub(r"\s+", " ", str(power_connectors)).strip()
    pcie_connectors = pick("pcie connectors", "gpu connectors", "connecteurs pcie")
    if pcie_connectors not in (None, ""):
        result["pcie_connectors"] = re.sub(r"\s+", " ", str(pcie_connectors)).strip()

    generation = pick("cpu generation", "processor generation", "generation processeur", "plateforme proc")
    if generation not in (None, ""):
        result["cpu_generation"] = normalize_key(str(generation))

    return {key: value for key, value in result.items() if value not in (None, "", [], {})}
