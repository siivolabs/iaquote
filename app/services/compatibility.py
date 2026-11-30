from __future__ import annotations

import re
from math import ceil

from .catalog import effective_technical, normalize_key
from .normalization import normalized_technical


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


def _values(tech: dict, *names) -> list:
    wanted = {normalize_key(name).replace(" ", "_") for name in names}
    result = []
    for key, value in _flatten(tech):
        tail = key.rsplit("_", 1)[-1]
        if key in wanted or tail in wanted or any(key.endswith(f"_{name}") for name in wanted):
            result.append(value)
    return result


def _tokens(values) -> set[str]:
    text = normalize_key(" ".join(str(value) for value in values if value not in (None, "")))
    return {token for token in re.split(r"[^a-z0-9+.-]+", text) if token}


def _truth(value) -> bool | None:
    if isinstance(value, bool):
        return value
    text = normalize_key(str(value or "")).strip()
    if text in {"1", "true", "yes", "oui", "required", "requis", "necessaire"}:
        return True
    if text in {"0", "false", "no", "non", "not required", "inutile"}:
        return False
    return None


def _socket_set(row: dict | None, *names) -> set[str]:
    canonical = normalized_technical(row or {})
    if canonical.get("sockets"):
        return set(canonical["sockets"])
    values = _values(effective_technical(row or {}), *names)
    text = normalize_key(" ".join(str(value) for value in values))
    return set(re.findall(r"\b(?:am[2345]|fm[12+]?|lga\s*\d{3,4}|strx\d*|tr4)\b", text))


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
    canonical = normalized_technical(row or {})
    if canonical.get("wattage_w"):
        return float(canonical["wattage_w"])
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
    canonical = normalized_technical(row or {})
    if canonical.get("memory_form_factor"):
        return str(canonical["memory_form_factor"])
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


def memory_generations(row: dict | None) -> set[str]:
    canonical = normalized_technical(row or {})
    if canonical.get("memory_types"):
        return set(canonical["memory_types"])
    values = _values(
        effective_technical(row or {}),
        "memory_type", "supported_memory", "supported_memory_types", "ram_type", "type_memoire", "ddr",
    )
    explicit = set(re.findall(r"\bddr[345]\b", normalize_key(" ".join(str(value) for value in values))))
    if explicit:
        return explicit
    return set(re.findall(r"\bddr[345]\b", _row_text(row)))


def cpu_generation(row: dict | None) -> str | None:
    canonical = normalized_technical(row or {})
    if canonical.get("cpu_generation"):
        explicit = str(canonical["cpu_generation"])
        if "zen" not in explicit:
            return explicit
    tech = effective_technical(row or {})
    explicit = _value(tech, "cpu_generation", "processor_generation", "generation_processeur", "generation")
    if explicit not in (None, ""):
        return normalize_key(str(explicit))
    text = _row_text(row)
    ryzen = re.search(r"\bryzen\s+[3579]\s+([1-9])\d{3}[a-z]*\b", text)
    if ryzen:
        return f"ryzen {ryzen.group(1)}000"
    intel = re.search(r"\b(?:core\s+(?:ultra\s+)?[3579i-]*\s*)?(\d{2})(?:\d{3})[a-z]*\b", text)
    if intel:
        return f"intel {int(intel.group(1))}th"
    return None


def bios_update_required(cpu: dict | None, board: dict | None) -> bool | None:
    """Return a deterministic BIOS-service decision when catalogue data allows it."""
    cpu_tech = effective_technical(cpu or {})
    board_tech = effective_technical(board or {})
    direct = _value(cpu_tech, "bios_update_required", "requires_bios_update", "mise_a_jour_bios_requise")
    if direct is None:
        direct = _value(board_tech, "bios_update_required", "requires_bios_update", "mise_a_jour_bios_requise")
    answer = _truth(direct)
    if answer is not None:
        return answer
    generation = cpu_generation(cpu)
    supported = _values(board_tech, "supported_cpu_generations", "cpu_generations", "generations_cpu_supportees")
    native = _values(board_tech, "native_cpu_generations", "cpu_generations_without_bios_update", "generations_cpu_natives")
    if generation and supported:
        supported_text = normalize_key(" ".join(str(value) for value in supported))
        if generation not in supported_text:
            return False  # This is a hard generation mismatch, reported separately.
        if native:
            return generation not in normalize_key(" ".join(str(value) for value in native))
    return None


def cooling_kind(row: dict | None) -> str | None:
    text = _row_text(row)
    if not text:
        return None
    identity = normalize_key(" ".join(str((row or {}).get(name) or "") for name in (
        "designation", "designation_snapshot", "category",
    )))
    # A case can advertise radiator/watercooling support without itself being a
    # CPU cooling device. Product identity wins over secondary capabilities.
    if re.search(r"\bboitier\b|\bchassis\b|\btour pc\b", identity) and not re.search(
        r"ventirad|cpu cooler|refroidissement (?:cpu|processeur)", identity
    ):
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
    cpu_w = normalized_technical(cpu or {}).get("tdp_w") or _power_value(
        cpu, "tdp", "tdp_w", "power_w", "base_power_w", "processor_base_power",
        "ppt_w", "consumption_w", "consommation_w", "consommation", "puissance_cpu",
        "thermal_design_power", "puissance_de_base",
    )
    gpu_w = normalized_technical(gpu or {}).get("power_w") or _power_value(
        gpu, "tdp", "tdp_w", "tgp", "tgp_w", "tbp", "tbp_w", "board_power",
        "board_power_w", "total_board_power", "power_w", "consumption_w",
        "consommation_w", "consommation", "puissance_gpu", "graphics_card_power",
    )
    manufacturer = normalized_technical(gpu or {}).get("recommended_psu_w") or _power_value(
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
        cpu_normalized = normalized_technical(cpu)
        board_normalized = normalized_technical(board)
        cs = cpu_normalized.get("socket") or _value(effective_technical(cpu), "socket", "cpu_socket", "socket_cpu", "support_du_processeur")
        bs = board_normalized.get("socket") or _value(effective_technical(board), "socket", "cpu_socket", "socket_cpu", "support_du_processeur")
        cpu_sockets = _socket_set(cpu, "socket", "cpu_socket", "socket_cpu")
        board_sockets = _socket_set(board, "socket", "cpu_socket", "socket_cpu")
        if cpu_sockets and board_sockets and cpu_sockets.isdisjoint(board_sockets):
            issues.append({"severity": "error", "rule": "cpu_socket", "message": f"Sockets incompatibles : processeur {cs}, carte mère {bs}."})
        elif not (cpu_sockets and board_sockets):
            issues.append({"severity": "warning", "rule": "cpu_socket", "message": "Socket processeur/carte mère incomplet : vérification manuelle requise."})
        generation = cpu_generation(cpu)
        supported = _values(
            effective_technical(board),
            "supported_cpu_generations", "cpu_generations", "generations_cpu_supportees",
        )
        if generation and supported and generation not in normalize_key(" ".join(str(value) for value in supported)):
            issues.append({"severity": "error", "rule": "cpu_generation", "message": f"Génération CPU non prise en charge par la carte mère : {generation}."})

    ram = by_role.get("ram")
    if board and ram:
        board_memory = memory_generations(board)
        ram_memory = memory_generations(ram)
        if board_memory and ram_memory and board_memory.isdisjoint(ram_memory):
            issues.append({"severity": "error", "rule": "memory_type", "message": f"Mémoire incompatible : carte mère {', '.join(sorted(board_memory)).upper()}, mémoire {', '.join(sorted(ram_memory)).upper()}."})
        elif not (board_memory and ram_memory):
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
        length = normalized_technical(gpu).get("length_mm") or _number(_value(effective_technical(gpu), "length_mm", "gpu_length", "longueur_mm", "longueur"))
        maximum = normalized_technical(case).get("max_gpu_length_mm") or _number(_value(effective_technical(case), "max_gpu_length_mm", "gpu_clearance", "longueur_gpu_max"))
        if length and maximum and length > maximum:
            issues.append({"severity": "error", "rule": "gpu_length", "message": f"Carte graphique trop longue ({length:g} mm > {maximum:g} mm)."})
        elif not (length and maximum):
            issues.append({"severity": "warning", "rule": "gpu_length", "message": "Dimensions GPU/boîtier incomplètes : vérification physique requise."})

    cooler = by_role.get("cooler")
    case_fan = by_role.get("case_fan")
    if cooler and cooling_kind(cooler) == "case_fan":
        issues.append({"severity": "error", "rule": "cpu_cooling_kind", "message": "Un ventilateur de boîtier ne peut pas remplacer un ventirad ou un watercooling CPU."})
    if cpu and cooler:
        cpu_normalized = normalized_technical(cpu)
        cooler_normalized = normalized_technical(cooler)
        cs = cpu_normalized.get("socket") or _value(effective_technical(cpu), "socket", "cpu_socket", "socket_cpu", "support_du_processeur")
        supported = cooler_normalized.get("sockets") or _value(effective_technical(cooler), "supported_sockets", "cpu_socket", "socket_cpu", "sockets")
        cpu_sockets = _socket_set(cpu, "socket", "cpu_socket", "socket_cpu")
        cooler_sockets = _socket_set(cooler, "supported_sockets", "cpu_socket", "socket_cpu", "sockets")
        if cpu_sockets and cooler_sockets and cpu_sockets.isdisjoint(cooler_sockets):
            issues.append({"severity": "error", "rule": "cooler_socket", "message": f"Refroidissement CPU incompatible : socket {cs} absent des sockets pris en charge ({supported})."})
        elif not cooler_sockets:
            issues.append({"severity": "warning", "rule": "cooler_socket", "message": "Compatibilité socket du refroidissement CPU inconnue : vérification requise."})
        cpu_tdp = cpu_normalized.get("tdp_w") or _power_value(cpu, "tdp", "tdp_w", "thermal_design_power", "processor_base_power", "ppt_w")
        cooler_capacity = cooler_normalized.get("cooling_capacity_w") or _power_value(cooler, "cooling_capacity_w", "max_tdp_w", "tdp_support", "tdp_max")
        if cpu_tdp and cooler_capacity and cooler_capacity < cpu_tdp:
            issues.append({"severity": "error", "rule": "cooler_capacity", "message": f"Refroidissement CPU insuffisant ({cooler_capacity:g} W < {cpu_tdp:g} W)."})
        # Most cooler product sheets do not publish a comparable thermal
        # capacity.  Missing wattage is therefore not evidence of a defect and
        # must not create a systematic warning.  When both values are explicit,
        # the catalogue evidence remains authoritative and is checked above.
        if case:
            cooler_height = cooler_normalized.get("cooler_height_mm") or _power_value(cooler, "height_mm", "cooler_height_mm", "hauteur_mm")
            case_height = normalized_technical(case).get("max_cpu_cooler_height_mm") or _power_value(case, "max_cpu_cooler_height_mm", "cooler_clearance_mm", "hauteur_ventirad_max_mm")
            if cooler_height and case_height and cooler_height > case_height:
                issues.append({"severity": "error", "rule": "cooler_height", "message": f"Ventirad trop haut pour le boîtier ({cooler_height:g} mm > {case_height:g} mm)."})
            elif case_height and not cooler_height:
                issues.append({"severity": "warning", "rule": "cooler_height", "message": "Hauteur du ventirad inconnue : compatibilité avec le boîtier à vérifier."})
    if cpu and not cooler:
        cpu_normalized = normalized_technical(cpu)
        included = cpu_normalized.get("cooler_included")
        if included is None:
            included = _value(effective_technical(cpu), "cooler_included", "included_cooler", "ventirad_inclus", "refroidissement_inclus", "ventilateur_fourni")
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
        if gpu:
            required_connectors = _values(
                effective_technical(gpu),
                "power_connectors", "required_power_connectors", "gpu_power_connector", "connecteurs_alimentation",
            )
            supplied_connectors = _values(
                effective_technical(psu),
                "pcie_connectors", "gpu_connectors", "power_connectors", "connecteurs_pcie",
            )
            required_text = normalize_key(" ".join(str(value) for value in required_connectors))
            supplied_text = normalize_key(" ".join(str(value) for value in supplied_connectors))
            if required_text and supplied_text:
                if "12vhpwr" in required_text and "12vhpwr" not in supplied_text and "12v-2x6" not in supplied_text:
                    issues.append({"severity": "error", "rule": "psu_connectors", "message": "Connectique alimentation incompatible : le GPU exige un connecteur 12VHPWR/12V-2x6 absent de l'alimentation."})
                required_8pin = sum(int(value or 1) for value in re.findall(r"(?:(\d+)\s*x\s*)?(?:8\s*pin|6\s*\+\s*2)", required_text))
                supplied_8pin = sum(int(value or 1) for value in re.findall(r"(?:(\d+)\s*x\s*)?(?:8\s*pin|6\s*\+\s*2)", supplied_text))
                if required_8pin and supplied_8pin < required_8pin:
                    issues.append({"severity": "error", "rule": "psu_connectors", "message": f"Connectique alimentation insuffisante : {required_8pin} connecteur(s) PCIe 8 broches requis, {supplied_8pin} disponible(s)."})
            elif required_text and not supplied_text:
                issues.append({"severity": "warning", "rule": "psu_connectors", "message": "Connectique PCIe de l'alimentation non documentée : vérification requise."})
    return issues
