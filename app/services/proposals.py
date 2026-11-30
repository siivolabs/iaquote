from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from typing import Callable

from .catalog import effective_technical, normalize_key
from .compatibility import (
    bios_update_required,
    check as check_compatibility,
    cooling_kind,
    estimate_power,
    memory_form_factor,
    psu_wattage,
)
from .normalization import normalized_technical
from .ollama import OllamaError, generate_json
from .pricing import calculate
from ..db import utcnow


SYSTEM_PROMPT = """Tu es le moteur d'arbitrage commercial d'IAQuote. Le calcul a déjà éliminé les articles indisponibles et présélectionné des choix réalistes. Tu choisis EXCLUSIVEMENT des codes du catalogue compact fourni.
Travaille par élimination : couvre d'abord les fonctions indispensables, respecte les contraintes, vérifie la cohérence de la plateforme, puis utilise le budget là où le gain est perceptible pour les usages du client. Pour un PC gaming neuf, un Ryzen 3/Core 3 n'est pas commercialement défendable : sélectionne au minimum un Ryzen 5/Core 5, une carte mère de gamme cohérente et 16 Go de RAM au total. Choisis un SSD NVMe par défaut, sauf exception explicitement demandée. Pour le refroidissement CPU, vérifie d'abord le socket et l'encombrement. Utilise une capacité thermique ou une recommandation constructeur uniquement lorsqu'elle est explicitement fournie ; son absence n'est pas une incompatibilité. Lorsque cette donnée manque, arbitre entre les refroidisseurs physiquement compatibles selon le processeur, l'usage, le silence recherché et le budget, sans inventer de puissance de dissipation. Dimensionne l'alimentation avec la consommation CPU/GPU, une réserve pour les pics, la recommandation fabricant, la connectique et la qualité ; ne surdimensionne pas sans bénéfice précis. Une variante doit modifier réellement la configuration source et respecter la marque ou le refroidissement demandé. Pour un PC, sélectionne une configuration fonctionnelle et équilibrée. Ne choisis ni écran ni périphérique sauf demande explicite. Le budget est une cible commerciale, jamais un motif pour rendre une configuration techniquement incomplète : s'il est irréaliste, propose la configuration complète et cohérente la moins chère que permet le catalogue, puis explique précisément l'écart. Un stock boutique positif signifie disponible immédiatement ; un stock central positif signifie commandable. Un pack remplace ses éléments inclus : ne facture jamais le pack et ses éléments séparément. Réponds uniquement en JSON avec title, summary, arguments (exactement 3 textes adaptés au client) et lines [{code, quantity}]. N'invente jamais un code, un prix, un stock ou une caractéristique."""


VALID_ROLES = {
    "motherboard", "gpu", "cpu", "ram", "storage", "psu", "case_fan",
    "case", "cooler", "os", "assembly", "bios_update", "os_install", "os_license",
}

# The commercial category is the strongest statement of the product's primary
# function.  Cooling categories deliberately come before CPU/GPU categories so
# a product sold as a "refroidissement CPU" is not mistaken for a processor.
CATEGORY_ROLE_TOKENS = [
    ("bios_update", ("mise a jour bios", "maj bios", "bios update", "flash bios")),
    ("os_install", ("installation systeme", "installation windows", "installation os", "configuration windows")),
    ("os_license", ("licence windows", "license windows", "licence os", "windows licence")),
    ("assembly", ("montage pc", "assemblage pc", "montage complet", "assemblage complet", "montage", "assemblage")),
    ("case_fan", ("ventilateur boitier", "ventilateur de boitier", "case fan", "chassis fan")),
    ("cooler", ("ventirad", "ventilateur processeur", "ventilateur cpu", "watercooling", "refroidissement", "cpu cooler", "cooler", " aio ")),
    ("motherboard", ("carte mere", "motherboard", "mainboard")),
    ("gpu", ("carte graphique", "graphics card", " gpu ")),
    ("cpu", ("processeur", "processor", " cpu ")),
    ("ram", ("memoire", " ram ", "dimm")),
    ("storage", (" ssd ", "disque", "stockage", "nvme", "hdd")),
    ("psu", ("alimentation", "power supply", " psu ", "bloc alim")),
    ("case", ("boitier", "chassis", "tour pc")),
    ("os", ("systeme exploitation",)),
]

# Designations are the second source of identity.  Generic "CPU" is omitted
# here: it commonly appears in the name of a cooler.  Product-family names are
# strong enough to recognise processors while keeping accessories distinct.
DESIGNATION_ROLE_TOKENS = [
    ("bios_update", ("mise a jour bios", "maj bios", "bios update", "flash bios")),
    ("os_install", ("installation systeme", "installation windows", "installation os", "configuration windows")),
    ("os_license", ("licence windows", "license windows", "licence os", "windows 11", "windows 10")),
    ("assembly", ("montage pc", "assemblage pc", "montage complet", "assemblage complet", "montage", "assemblage")),
    ("motherboard", ("carte mere", "motherboard", "mainboard")),
    ("gpu", ("carte graphique", "graphics card", "geforce", "radeon", "rtx ", "rx ")),
    ("cpu", ("processeur", "processor", "ryzen", "core i", "core 3", "core 5", "core 7", "core 9", "core ultra", "athlon", "pentium", "celeron")),
    ("ram", ("memoire", " ram ", "ddr4", "ddr5", "dimm")),
    ("storage", (" ssd ", "disque", "stockage", "nvme", "hdd")),
    ("psu", ("alimentation", "power supply", " psu ", "bloc alim")),
    ("case_fan", ("ventilateur boitier", "ventilateur de boitier", "case fan", "chassis fan")),
    ("case", ("boitier", "chassis", "tour pc")),
    ("cooler", ("ventirad", "ventilateur processeur", "ventilateur cpu", "watercooling", "refroidissement", "cpu cooler", "cooler", " aio ")),
    ("os", ("systeme exploitation",)),
]


ROLE_BUDGET_SHARES = {
    "cpu": 0.18, "motherboard": 0.13, "ram": 0.09, "storage": 0.09,
    "gpu": 0.34, "psu": 0.08, "case": 0.07, "cooler": 0.07,
    "os": 0.10, "assembly": 0.07, "bios_update": 0.03,
    "os_install": 0.05, "os_license": 0.11,
}

SERVICE_ROLES = {"assembly", "bios_update", "os_install", "os_license"}
SERVICE_OPTION_ROLES = ("assembly", "bios_update", "os_install", "os_license")
# Production catalogue references selected by the seller-facing checkboxes.
# Keep designation-based detection as a compatibility fallback for other
# catalogues, but always prefer these known references when they are present.
SERVICE_CODE_BY_ROLE = {
    "assembly": "106002",
    "bios_update": "S1960012",
    "os_install": "C03E0001",
}
SERVICE_ROLE_BY_CODE = {code: role for role, code in SERVICE_CODE_BY_ROLE.items()}
SERVICE_MARKER_RE = re.compile(r"\s*\[\[IAQUOTE_SERVICES:([a-z_,]*)\]\]\s*", re.I)
MEMORY_CARD_RE = re.compile(
    r"\b(?:carte\s+memoire|memory\s+card|micro\s*sd(?:hc|xc)?|microsd(?:hc|xc)?|sdhc|sdxc|compactflash)\b"
)
EXTERNAL_STORAGE_RE = re.compile(
    r"\b(?:disque(?:\s+dur)?\s+externe|ssd\s+externe|external\s+(?:ssd|hdd|drive)|stockage\s+externe)\b"
)
POWER_ACCESSORY_RE = re.compile(
    r"\b(?:adaptateur|adapter|cable|cordon|convertisseur|rallonge)\b.*\b(?:alimentation|molex|sata|pcie|pci\s+express|usb)\b"
    r"|\b(?:alimentation|molex|sata|pcie|pci\s+express|usb)\b.*\b(?:adaptateur|adapter|cable|cordon|convertisseur|rallonge)\b"
)


def normalize_service_options(value: dict | None) -> dict[str, bool] | None:
    """Normalize explicit seller choices; ``None`` keeps legacy text inference."""
    if value is None:
        return None
    return {role: bool(value.get(role, False)) for role in SERVICE_OPTION_ROLES}


def encode_service_options(constraints: str, value: dict | None) -> str:
    options = normalize_service_options(value)
    clean, _ = decode_service_options(constraints)
    if options is None:
        return clean
    selected = ",".join(role for role in SERVICE_OPTION_ROLES if options[role])
    return f"{clean} [[IAQUOTE_SERVICES:{selected}]]".strip()


def decode_service_options(constraints: str) -> tuple[str, dict[str, bool] | None]:
    text = str(constraints or "")
    match = SERVICE_MARKER_RE.search(text)
    if not match:
        return text.strip(), None
    selected = {item for item in match.group(1).lower().split(",") if item in SERVICE_ROLES}
    clean = SERVICE_MARKER_RE.sub(" ", text)
    return re.sub(r"\s+", " ", clean).strip(" ;"), {role: role in selected for role in SERVICE_OPTION_ROLES}

ESSENTIAL_TECH_TERMS = {
    "cpu": ("socket", "core", "coeur", "thread", "frequency", "frequence", "tdp", "graphics", "graphique"),
    "motherboard": ("socket", "memory", "memoire", "ddr", "chipset", "format", "wifi", "m2", "pcie"),
    "ram": ("memory", "memoire", "ddr", "capacity", "capacite", "speed", "frequence", "latency", "cas"),
    "storage": ("capacity", "capacite", "interface", "nvme", "sata", "read", "write", "lecture", "ecriture"),
    "gpu": ("vram", "memory", "memoire", "length", "longueur", "power", "puissance", "psu", "tdp", "resolution"),
    "psu": ("watt", "power", "puissance", "efficiency", "rendement", "connector", "connecteur", "modular"),
    "case": ("gpu", "length", "longueur", "format", "radiator", "radiateur", "fan", "ventilateur"),
    "cooler": ("socket", "tdp", "radiator", "radiateur", "height", "hauteur", "noise", "bruit", "silence", "recommendation", "processeur"),
}


def _role_from_tokens(value: object, rules) -> str | None:
    text = f" {normalize_key(str(value or ''))} "
    for role, tokens in rules:
        if any(token in text for token in tokens):
            return role
    return None


def _manual_primary_role(row: dict) -> str | None:
    """Read an optional seller correction without changing the SQLite schema."""
    raw = row.get("manual_technical_json")
    if not raw:
        return None
    try:
        manual = raw if isinstance(raw, dict) else json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(manual, dict):
        return None
    value = normalize_key(str((manual or {}).get("primary_role") or "")).replace(" ", "_")
    aliases = {
        "cpu_cooler": "cooler", "chassis_fan": "case_fan",
        "bios": "bios_update", "windows_install": "os_install", "windows_license": "os_license",
    }
    value = aliases.get(value, value)
    return value if value in VALID_ROLES else None


def _is_removable_memory(row: dict) -> bool:
    """Distinguish storage cards from RAM despite a generic ``Mémoire`` category."""
    text = normalize_key(" ".join(str(row.get(key) or "") for key in (
        "designation", "designation_snapshot", "category", "knowledge_text", "technical_json",
    )))
    return bool(MEMORY_CARD_RE.search(text))


def functional_family(row: dict) -> str | None:
    """Return the article's concrete family for qualification purposes.

    ``_role`` deliberately keeps the broad roles required by the proposal
    engine. Qualification needs a finer distinction: an external SSD and a
    memory card are storage products, but neither should be checked as an
    internal NVMe drive. Likewise, a Molex/SATA adapter is not a complete PSU.
    Category remains the strongest signal and designation only refines it.
    """
    category = normalize_key(str(row.get("category") or ""))
    designation = normalize_key(str(row.get("designation") or row.get("designation_snapshot") or ""))
    identity = f" {category} {designation} "
    if MEMORY_CARD_RE.search(identity):
        return "removable_storage"
    if EXTERNAL_STORAGE_RE.search(identity):
        return "external_storage"
    if POWER_ACCESSORY_RE.search(identity):
        return "power_accessory"
    category_role = _role_from_tokens(category, CATEGORY_ROLE_TOKENS)
    if category_role == "ram":
        return "ram"
    if category_role == "storage":
        return "storage"
    if category_role == "psu":
        return "psu"
    return None


def _role(row: dict) -> str:
    """Return the stable primary function of a catalogue item.

    V0.4.5 asked the cooling detector first.  Enriched references to a bundled
    fan (for example AMD Wraith) could therefore turn a processor into a case
    fan.  V0.4.6 establishes a strict identity hierarchy: explicit seller
    correction, commercial category, designation, then technical inference as
    a last resort only.
    """
    code = str(row.get("code") or row.get("product_code") or "").strip().upper()
    if code in SERVICE_ROLE_BY_CODE:
        return SERVICE_ROLE_BY_CODE[code]
    manual = _manual_primary_role(row)
    if manual:
        return manual
    family = functional_family(row)
    if family == "power_accessory":
        return "accessory"
    if family in {"removable_storage", "external_storage", "storage"}:
        return "storage"
    if family in {"ram", "psu"}:
        return family
    # Some real catalogue cards use the generic category "Mémoire". Their
    # designation is nevertheless explicit (microSD/SDXC/etc.). Handle that
    # unambiguous storage identity before the generic RAM category token.
    if _is_removable_memory(row):
        return "storage"
    category = _role_from_tokens(row.get("category"), CATEGORY_ROLE_TOKENS)
    if category:
        return category
    designation = _role_from_tokens(
        row.get("designation") or row.get("designation_snapshot"),
        DESIGNATION_ROLE_TOKENS,
    )
    if designation:
        return designation
    cooling = cooling_kind(row)
    if cooling == "case_fan":
        return "case_fan"
    if cooling == "cpu_cooler":
        return "cooler"
    return str(row.get("article_type") or "other")


def _available(row: dict) -> bool:
    return row.get("article_type") in {"service", "software", "pack"} or float(row.get("stock_shop") or 0) > 0 or float(row.get("stock_central") or 0) > 0


def _request_profile(needs: str, constraints: str, variant: str = "main", service_options: dict | None = None) -> dict:
    text = normalize_key(f"{needs} {constraints}")
    pc = any(token in f" {text} " for token in (" pc ", " ordinateur ", " gaming ", " config ", " tour ", " fortnite ", " roblox ", " dofus "))
    gaming = any(token in text for token in ("jeu", "gaming", "gamer", "fortnite", "roblox", "dofus", "minecraft"))
    dedicated_gpu = gaming and not any(token in text for token in ("sans carte graphique", "gpu integre", "graphique integre"))
    if variant in {"amd", "intel"}:
        brand = variant
    else:
        brand = "amd" if re.search(r"\bamd\b|\bryzen\b", text) else "intel" if re.search(r"\bintel\b|\bcore(?:\s+i|\s+[3579])", text) else None
    required = ["cpu", "motherboard", "ram", "storage", "psu", "case"] if pc else []
    if pc and dedicated_gpu:
        required.append("gpu")
    assembled = pc and any(token in text for token in (
        "assemble", "assemblee", "assemblage", "montage", "pc complet", "configuration complete",
    ))
    ready_to_use = pc and any(token in text for token in (
        "pret a utiliser", "prete a utiliser", "pret a l emploi", "prete a l emploi", "cle en main", "ready to use",
    ))
    windows_requested = pc and any(token in text for token in (
        "windows", "licence systeme", "licence os", "license windows",
    ))
    explicit_services = normalize_service_options(service_options)
    if explicit_services is None:
        # Backward compatibility for requests created before V0.4.8.  New
        # requests always carry explicit checkbox choices.
        required_services = []
        if assembled:
            required_services.append("assembly")
        if ready_to_use:
            required_services.append("os_install")
        if windows_requested:
            required_services.append("os_license")
    else:
        required_services = [role for role in SERVICE_OPTION_ROLES if explicit_services[role]]
    recommended = (["cooler", "bios_update", *required_services] if explicit_services is None else ["cooler", *required_services]) if pc else []
    priorities = []
    if "fortnite" in text:
        priorities.append("Fortnite/Unreal Engine : impact GPU prioritaire")
    if "roblox" in text:
        priorities.append("Roblox : équilibre CPU et fluidité")
    if gaming and not priorities:
        priorities.append("Jeu : équilibre CPU/GPU selon la résolution demandée")
    terms = {word for word in text.split() if len(word) >= 3}
    storage_exception = any(token in text for token in (
        "ssd sata", "disque sata", " hdd ", "disque dur", "reparation",
        "remplacement", "reutiliser", "conserver le stockage", "stockage existant",
    ))
    return {"text": text, "pc": pc, "gaming": gaming, "brand": brand, "variant": variant,
            "storage_exception": storage_exception,
            "assembled": assembled, "ready_to_use": ready_to_use,
            "windows_requested": windows_requested, "service_options": explicit_services,
            "required_services": required_services,
            "required_roles": required, "recommended_roles": recommended,
            "priorities": priorities, "terms": terms}


def _row_text(row: dict) -> str:
    return normalize_key(" ".join(str(row.get(k) or "") for k in (
        "designation", "category", "brand", "knowledge_text", "technical_json", "manual_technical_json",
    )))


def _cpu_tier(row: dict) -> int | None:
    text = _row_text(row)
    match = re.search(r"\bryzen\s*([3579])\b|\bcore(?:\s+ultra)?\s*i?([3579])\b", text)
    if not match:
        return None
    return int(next(value for value in match.groups() if value is not None))


def _chipset(row: dict) -> str | None:
    match = re.search(r"\b(a320|a520|a620|h310|h410|h510|h610)(?!\d)", _row_text(row))
    return match.group(1) if match else None


def _is_nvme(row: dict) -> bool:
    canonical = normalized_technical(row)
    if isinstance(canonical.get("nvme"), bool):
        return bool(canonical["nvme"])
    if canonical.get("storage_interface"):
        return canonical["storage_interface"] in {"nvme", "pcie"}
    text = _row_text(row)
    if re.search(r"\bnvme\s+(?:non|no|false)\b", text):
        return False
    return bool(re.search(r"\bnvme\b|\bpcie\b|m[.]?2\s*(?:pcie|nvme)", text))


def _ram_capacity_gb(row: dict) -> float | None:
    """Return the total capacity represented by one catalogue RAM line."""
    canonical = normalized_technical(row)
    value = canonical.get("memory_capacity_gb", canonical.get("capacity_gb"))
    try:
        if value not in (None, ""):
            return float(value)
    except (TypeError, ValueError):
        pass
    text = _row_text(row)
    kit = re.search(r"\b(\d+)\s*x\s*(\d+(?:[.,]\d+)?)\s*(?:go|gb)\b", text)
    if kit:
        return float(kit.group(1)) * float(kit.group(2).replace(",", "."))
    values = re.findall(r"\b(\d+(?:[.,]\d+)?)\s*(?:go|gb)\b", text)
    return float(values[0].replace(",", ".")) if values else None


def _gaming_ram_error(rows: list[dict]) -> str | None:
    """Return a blocking message when a known gaming RAM total is below 16 GB."""
    ram_rows = [row for row in rows if _role(row) == "ram"]
    capacities = [(_ram_capacity_gb(row), float(row.get("quantity") or 1)) for row in ram_rows]
    if not capacities or not all(capacity is not None for capacity, _ in capacities):
        return None
    installed = sum(float(capacity) * quantity for capacity, quantity in capacities if capacity is not None)
    if installed < 16:
        return f"Mémoire gaming insuffisante : {installed:g} Go installés, 16 Go minimum requis"
    return None


def _commercially_allowed(row: dict, profile: dict) -> bool:
    role = _role(row)
    text = _row_text(row)
    if role in SERVICE_ROLES and profile.get("service_options") is not None:
        return role in profile.get("required_services", [])
    if role == "cpu" and profile["brand"]:
        if profile["brand"] == "amd" and not re.search(r"\bamd\b|\bryzen\b", text):
            return False
        if profile["brand"] == "intel" and not re.search(r"\bintel\b|\bcore\b", text):
            return False
    if profile["gaming"] and role == "cpu":
        tier = _cpu_tier(row)
        if tier is not None and tier < 5:
            return False
    if profile["gaming"] and role == "motherboard" and _chipset(row):
        return False
    if profile["pc"] and role == "storage" and not profile["storage_exception"]:
        return _is_nvme(row)
    if profile["pc"] and role == "ram" and memory_form_factor(row) == "sodimm":
        return False
    if role == "cooler" and cooling_kind(row) == "case_fan":
        return False
    return True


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
    if profile["gaming"] and role == "gpu" and any(token in haystack for token in ("nvidia", "geforce", "rtx")):
        # Soft commercial preference only: price, stock and request relevance
        # can still make an AMD card the better choice.
        score += 5
    if profile["gaming"] and role == "cpu" and (_cpu_tier(row) or 0) >= 5:
        score += 35
    if profile["gaming"] and role == "motherboard" and re.search(r"\bb[3-8]\d{2}(?!\d)", haystack):
        score += 25
    if profile["gaming"] and role == "ram":
        capacity = _ram_capacity_gb(row)
        if capacity is not None:
            score += 55 if capacity >= 16 else -80
    if profile["pc"] and role == "storage" and _is_nvme(row):
        score += 40
    price = float(row.get("sale_price_ttc") or row.get("price") or 0)
    if profile["pc"] and role == "case":
        if profile["gaming"]:
            if any(token in haystack for token in ("airflow", "mesh", "verre trempe", "tempered glass", "rgb", "gaming", "ventilateurs inclus")):
                score += 28
            if any(token in haystack for token in ("bureautique", "office", "basic case")):
                score -= 18
        else:
            # For office work, the case must remain functional and economical;
            # money spent on appearance without a stated need has little value.
            score += max(-35.0, (70.0 - price) * 0.9)
            if any(token in haystack for token in ("rgb", "gaming", "verre trempe", "tempered glass")):
                score -= 18
    if budget and price > budget:
        score -= 100
    if row.get("external_status") in {"verified", "found"}:
        score += 5
    return score


def _price(row: dict) -> float:
    return float(row.get("sale_price_ttc") if row.get("sale_price_ttc") is not None else row.get("price") or 0)


def _service_reservation(candidates: list[dict], profile: dict) -> tuple[float, dict[str, float]]:
    """Reserve the cheapest available required service before hardware scoring."""
    detail: dict[str, float] = {}
    for role in profile.get("required_services", []):
        chosen = _preferred_service(candidates, role)
        if chosen:
            detail[role] = _price(chosen)
    return round(sum(detail.values()), 2), detail


def _preferred_service(rows: list[dict], role: str) -> dict | None:
    """Return the configured catalogue reference, with legacy matching fallback."""
    matches = [row for row in rows if _role(row) == role]
    if not matches:
        return None
    preferred_code = SERVICE_CODE_BY_ROLE.get(role)
    if preferred_code:
        preferred = next(
            (
                row for row in matches
                if str(row.get("code") or row.get("product_code") or "").strip().upper() == preferred_code
            ),
            None,
        )
        if preferred:
            return preferred
    return min(matches, key=lambda row: (_price(row), str(row.get("code") or row.get("product_code") or "")))


def _diverse_shortlist(ranked: list[tuple[float, dict]], role: str, budget: float | None, limit: int) -> list[dict]:
    """Keep relevance, affordability and price diversity without flooding Qwen."""
    if not ranked:
        return []
    target = float(budget or 0) * ROLE_BUDGET_SHARES.get(role, 0.10)
    by_score = [row for _, row in sorted(ranked, key=lambda pair: (-pair[0], _price(pair[1])))]
    by_price = sorted((row for _, row in ranked), key=_price)
    by_target = sorted((row for _, row in ranked), key=lambda row: abs(_price(row) - target)) if target else []
    selected: list[dict] = []
    seen: set[str] = set()
    # Most slots reward relevance; the remaining slots protect economical and
    # mid-range alternatives so a high stock score cannot monopolise a family.
    pools = (by_score[:max(3, limit)], by_price[:max(2, limit // 3)], by_target[:max(2, limit // 3)])
    for pool in pools:
        for row in pool:
            if row["code"] not in seen:
                selected.append(row)
                seen.add(row["code"])
            if len(selected) >= limit:
                return selected
    return selected


def _candidate_rows(con, needs: str = "", budget: float | None = None, constraints: str = "", limit_per_group: int = 6, max_candidates: int = 60, variant: str = "main", service_options: dict | None = None) -> list[dict]:
    rows = [dict(r) for r in con.execute("""SELECT * FROM products
        WHERE active=1 AND COALESCE(commercial_status,'active')!='retired'
        ORDER BY (COALESCE(stock_shop,0)>0) DESC, (COALESCE(stock_central,0)>0) DESC, COALESCE(sales_28d,0) DESC""")]
    rows = [row for row in rows if _available(row)]
    profile = _request_profile(needs, constraints, variant, service_options)
    rows = [row for row in rows if _commercially_allowed(row, profile)]
    reserved_services, _ = _service_reservation(rows, profile)
    hardware_budget = max(0.0, float(budget) - reserved_services) if budget is not None else None
    grouped: dict[str, list[tuple[float, dict]]] = defaultdict(list)
    for row in rows:
        role = _role(row)
        scoring_budget = budget if role in SERVICE_ROLES else hardware_budget
        grouped[role].append((_candidate_score(row, profile, scoring_budget), row))
    selected: list[dict] = []
    seen: set[str] = set()
    preferred_roles = profile["required_roles"] + profile["recommended_roles"]
    ordered_roles = preferred_roles + [r for r in grouped if r not in preferred_roles]
    for role in ordered_roles:
        ranked = grouped.get(role, [])
        if role in SERVICE_ROLES:
            if ranked:
                row = _preferred_service([row for _, row in ranked], role)
                if row["code"] not in seen:
                    selected.append(row); seen.add(row["code"])
            continue
        role_limit = limit_per_group if role in preferred_roles else max(2, limit_per_group // 3)
        role_budget = budget if role in SERVICE_ROLES else hardware_budget
        for row in _diverse_shortlist(ranked, role, role_budget, role_limit):
            if row["code"] not in seen:
                selected.append(row); seen.add(row["code"])
    # Include a small global relevance tail for accessories explicitly requested by the client.
    for _, row in sorted(((_candidate_score(r, profile, hardware_budget), r) for r in rows), key=lambda pair: -pair[0])[:12]:
        if _role(row) in SERVICE_ROLES:
            continue
        if row["code"] not in seen:
            selected.append(row); seen.add(row["code"])
    # Required services are deterministic and must never disappear because the
    # hardware candidate ceiling was reached.
    services = [row for row in selected if _role(row) in SERVICE_ROLES]
    hardware = [row for row in selected if _role(row) not in SERVICE_ROLES]
    return hardware[:max_candidates] + services


def _clean_text(value: object, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _essential_technical(row: dict) -> dict:
    canonical = normalized_technical(row)
    if canonical:
        return {
            _clean_text(key, 50): value
            for key, value in list(canonical.items())[:12]
        }
    technical = effective_technical(_DictRow(row))
    if not isinstance(technical, dict):
        return {}
    terms = ESSENTIAL_TECH_TERMS.get(_role(row), ())
    ranked = []
    for key, value in technical.items():
        if isinstance(value, (dict, list)) or value in (None, ""):
            continue
        normalized = normalize_key(str(key))
        priority = 0 if any(term in normalized for term in terms) else 1
        ranked.append((priority, normalized, str(key), value))
    if terms:
        ranked = [item for item in ranked if item[0] == 0]
    result = {}
    for _, _, key, value in sorted(ranked)[:10]:
        result[_clean_text(key, 50)] = _clean_text(value, 120) if isinstance(value, str) else value
    return result


def _compact(row: dict, knowledge_limit: int = 120) -> dict:
    return {
        "code": row["code"], "designation": _clean_text(row["designation"], 120),
        "type": row.get("article_type"), "role": _role(row), "marque": _clean_text(row.get("brand"), 60),
        "prix_ttc": _price(row), "stock_boutique": row.get("stock_shop") or 0,
        "stock_central": row.get("stock_central") or 0,
        "caracteristiques_utiles": _essential_technical(row),
        "note_metier": _clean_text(row.get("knowledge_text"), knowledge_limit),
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
    raw_constraints = data.get("constraints", data.get("constraints_text", ""))
    clean_constraints, service_options = decode_service_options(raw_constraints)
    data["_constraints_raw"] = raw_constraints
    data["_service_options"] = service_options
    data["constraints"] = clean_constraints
    data["constraints_text"] = clean_constraints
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


def _budget_ceiling(budget: float | None, tolerance: float = 150.0) -> float | None:
    return round(float(budget) + max(0.0, float(tolerance)), 2) if budget is not None else None


def _prompt(needs: str, budget: float | None, constraints: str, candidates: list[dict], variant: str = "main", parent: list[dict] | None = None, errors: list[str] | None = None, previous: dict | None = None, budget_tolerance: float = 150.0, knowledge_limit: int = 120, service_options: dict | None = None) -> str:
    profile = _request_profile(needs, constraints, variant, service_options)
    reserved_services, service_detail = _service_reservation(candidates, profile)
    hardware_budget = max(0.0, float(budget) - reserved_services) if budget is not None else None
    request = {
        "besoins": needs,
        "contraintes": constraints,
        "variante_demandee": variant,
        "budget_cible_ttc": budget,
        "plafond_commercial_ttc": None,
        "budget_est_un_objectif_non_bloquant": True,
        "fonctions_indispensables": profile["required_roles"],
        "prestations_indispensables": profile["required_services"],
        "prestations_gerees_par_iaquote": "Ne pas sélectionner de prestation : IAQuote ajoute exactement les cases cochées par le vendeur.",
        "fonctions_a_prevoir_si_disponibles": profile["recommended_roles"],
        "cout_prestations_reserve_ttc": reserved_services,
        "detail_prestations_reservees": service_detail,
        "budget_materiel_apres_prestations_ttc": hardware_budget,
        "priorites_usage": profile["priorities"],
        "principes_commerciaux": [
            "gaming neuf : Ryzen 5/Core 5 minimum et carte mere de gamme coherente",
            "gaming neuf : 16 Go de RAM installes au minimum, y compris avec plusieurs modules",
            "tour de bureau : RAM DIMM uniquement ; ne jamais confondre SO-DIMM et DIMM",
            "un ventilateur de boitier ne remplace jamais un refroidissement CPU",
            "refroidissement CPU : verifier d'abord le socket et l'encombrement",
            "capacite thermique : appliquer une recommandation constructeur explicite ; sinon arbitrer selon processeur, usage, silence et budget sans inventer de puissance",
            "SSD NVMe par defaut sauf exception explicite",
            "alimentation ajustee a la consommation et aux pics, sans surdimensionnement injustifie",
            "boitier choisi selon l'usage : economique et fonctionnel en bureautique, ventilation et finition valorisantes en gaming",
            "une alternative preserve les performances essentielles, en particulier le GPU pour le jeu",
            "variante differente de la proposition source et conforme au changement demande",
            "reserver les prestations indispensables avant de repartir le budget materiel",
            "comparer le cout de plateforme CPU + carte mere + RAM + refroidissement avant de sacrifier le GPU",
            "si le budget est irrealiste, conserver la qualite technique minimale et proposer la configuration complete la moins chere",
        ],
        "reperes_budget_par_fonction": {
            role: round(float(hardware_budget) * ROLE_BUDGET_SHARES[role], 2)
            for role in profile["required_roles"] if hardware_budget is not None and role in ROLE_BUDGET_SHARES
        },
    }
    if parent:
        request["proposition_source"] = [{"code": r["product_code"], "quantity": r["quantity"]} for r in parent]
    payload = {
        "methode": [
            "couvrir les fonctions indispensables",
            "respecter marque, compatibilite, stock et securite",
            "arbitrer le budget selon le gain reel pour les usages",
            "viser le budget cible sans sacrifier la completude ni la qualite technique ; expliquer tout ecart",
        ],
        "demande": request,
        "catalogue_compact": [_compact(r, knowledge_limit) for r in candidates if _role(r) not in SERVICE_ROLES],
    }
    if errors:
        payload["correction_ciblee"] = {
            "selection_precedente": (previous or {}).get("lines") or [],
            "erreurs_precedentes": errors,
            "instruction": "Conserve les choix valides, remplace seulement les composants responsables puis renvoie un objet JSON complet.",
        }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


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


def _selection_references(selection: dict | None, candidates: list[dict]) -> list[dict]:
    """Build the bounded, reasoning-free reference trace stored in run events."""
    if not selection:
        return []
    by_code = {row["code"]: row for row in candidates}
    result = []
    for line in selection.get("lines") or []:
        code = str(line.get("code") or "")
        row = by_code.get(code)
        if row:
            result.append({"code": code, "quantity": float(line.get("quantity") or 1), "role": _role(row)})
    return result


def _reference_changes(before: dict | None, after: dict, candidates: list[dict]) -> dict:
    previous = {item["code"]: item for item in _selection_references(before, candidates)}
    current = {item["code"]: item for item in _selection_references(after, candidates)}
    return {
        "added": [current[code] for code in sorted(current.keys() - previous.keys())],
        "removed": [previous[code] for code in sorted(previous.keys() - current.keys())],
        "unchanged": [current[code] for code in sorted(current.keys() & previous.keys())],
    }


CORRECTION_RULE_ROLES = {
    "cpu_socket": {"cpu", "motherboard"},
    "cpu_generation": {"cpu", "motherboard"},
    "memory_type": {"ram", "motherboard"},
    "memory_form_factor": {"ram", "motherboard"},
    "gpu_length": {"gpu", "case"},
    "cpu_cooling_kind": {"cooler"},
    "cooler_socket": {"cooler"},
    "cooler_capacity": {"cooler"},
    "cooler_height": {"cooler"},
    "cpu_cooler_missing": {"cooler"},
    "psu_power": {"psu"},
    "psu_connectors": {"psu"},
}


def _correction_roles(errors: list[str], compatibility: list[dict]) -> set[str]:
    """Identify the only component families a correction may replace."""
    roles: set[str] = set()
    for issue in compatibility:
        if issue.get("severity") == "error":
            roles.update(CORRECTION_RULE_ROLES.get(str(issue.get("rule") or ""), set()))
    for message in errors:
        text = normalize_key(message)
        missing = re.search(r"(?:composant|prestation) indispensable manquant\s*:\s*([a-z_]+)", text)
        if missing and missing.group(1) in VALID_ROLES:
            roles.add(missing.group(1))
        service = re.search(r"prestation\s+([a-z_]+)", text)
        if service and service.group(1) in SERVICE_ROLES:
            roles.add(service.group(1))
        if "contrainte processeur" in text or "positionnement gaming" in text:
            roles.add("cpu")
        if "carte mere d entree de gamme" in text:
            roles.add("motherboard")
        if "stockage non conforme" in text:
            roles.add("storage")
        if "format memoire" in text or "memoire gaming insuffisante" in text:
            roles.add("ram")
        if "boitier bureautique" in text:
            roles.add("case")
        if "mise a jour bios" in text or "prestation bios" in text:
            roles.add("bios_update")
        if "repartition gaming desequilibree" in text:
            roles.update({"cpu", "motherboard", "ram", "cooler"})
        if "alimentation surdimensionnee" in text:
            roles.add("psu")
        if "alternative non conforme a l usage gaming" in text:
            roles.add("gpu")
        if "variante amd invalide" in text or "variante intel invalide" in text:
            roles.update({"cpu", "motherboard"})
    return roles


def _preserve_unaffected_roles(previous: dict, proposed: dict, candidates: list[dict], allowed_roles: set[str]) -> dict:
    """Accept replacements only for roles implicated by deterministic errors."""
    if not previous or not allowed_roles:
        return proposed
    by_code = {row["code"]: row for row in candidates}
    proposed_by_role: dict[str, list[dict]] = defaultdict(list)
    for line in proposed.get("lines") or []:
        row = by_code.get(line.get("code"))
        if row and _role(row) in allowed_roles:
            proposed_by_role[_role(row)].append(line)
    merged: list[dict] = []
    emitted_roles: set[str] = set()
    for line in previous.get("lines") or []:
        row = by_code.get(line.get("code"))
        role = _role(row) if row else "other"
        if role in allowed_roles:
            if role not in emitted_roles:
                merged.extend(proposed_by_role.get(role, []))
                emitted_roles.add(role)
        else:
            merged.append(line)
    for role in allowed_roles - emitted_roles:
        merged.extend(proposed_by_role.get(role, []))
    return {**proposed, "lines": merged}


def _apply_required_services(selection: dict, candidates: list[dict], profile: dict) -> dict:
    """Replace every model service choice with the seller's exact checkboxes."""
    if profile.get("service_options") is None:
        return selection
    by_code = {row["code"]: row for row in candidates}
    hardware_lines = [
        line for line in selection["lines"]
        if _role(by_code[line["code"]]) not in SERVICE_ROLES
    ]
    selected_services = []
    for role in profile.get("required_services", []):
        chosen = _preferred_service(candidates, role)
        if chosen:
            selected_services.append({"code": chosen["code"], "quantity": 1.0})
    return {**selection, "lines": [*hardware_lines, *selected_services]}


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


def _line_code(row: dict) -> str:
    return str(row.get("product_code") or row.get("code") or "")


def _configuration_signature(rows: list[dict]) -> list[tuple[str, float]]:
    return sorted((_line_code(row), float(row.get("quantity") or 1)) for row in rows if _line_code(row))


def _gpu_performance_rank(row: dict | None) -> float | None:
    """Return a conservative relative tier for common consumer GPUs.

    The value is used only to catch large, obvious regressions in alternatives
    (for example RTX 3050 -> GT 1030). Unknown models are not guessed: the
    resulting proposal is marked for manual verification instead.
    """
    if not row:
        return None
    text = _row_text(row)
    known = {
        "gt 1030": 10, "gtx 1050": 20, "gtx 1050 ti": 24,
        "gtx 1650": 32, "rx 6400": 32, "gtx 1660": 42,
        "rx 6500 xt": 42, "rtx 2060": 50, "rtx 3050": 52,
        "rx 6600": 60, "rtx 3060": 64, "arc a750": 65,
        "rtx 4060": 70, "rx 7600": 70, "rtx 3060 ti": 74,
        "rtx 4060 ti": 79, "rtx 3070": 81, "rx 6700 xt": 82,
        "rtx 4070": 94, "rx 7800 xt": 96, "rtx 4070 ti": 104,
        "rtx 4080": 120, "rx 7900 xtx": 124, "rtx 4090": 145,
        "rtx 5070": 108, "rtx 5080": 132, "rtx 5090": 165,
    }
    # Longest match first prevents RTX 3060 from swallowing RTX 3060 Ti.
    for model, rank in sorted(known.items(), key=lambda item: -len(item[0])):
        if model in text:
            return float(rank)
    return None


def _case_features(row: dict) -> set[str]:
    text = _row_text(row)
    signals = {
        "airflow": ("airflow", "mesh", "maille", "facade perforee"),
        "included_fans": ("ventilateurs inclus", "ventilateur inclus", "fans included"),
        "quiet": ("silencieux", "insonorise", "silent"),
        "compact": ("compact", "mini tour", "small form factor"),
        "finish": ("verre trempe", "tempered glass", "rgb", "gaming"),
    }
    return {name for name, tokens in signals.items() if any(token in text for token in tokens)}


def _validate_selection(con, selection: dict, candidates: list[dict], needs: str, budget: float | None, constraints: str, budget_tolerance: float = 150.0, variant: str = "main", parent: list[dict] | None = None, service_options: dict | None = None) -> tuple[list[str], list[dict], list[dict]]:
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
    profile = _request_profile(needs, constraints, variant, service_options)
    roles = {_role(row) for row in chosen}
    comparison_warnings: list[dict] = []
    for role in profile["required_roles"]:
        if role not in roles:
            errors.append(f"Composant indispensable manquant : {role}")
    for role in profile.get("required_services", []):
        available = any(_role(row) == role for row in candidates)
        if role not in roles and available:
            errors.append(f"Prestation indispensable manquante : {role}")
        elif role not in roles:
            comparison_warnings.append({
                "severity": "warning",
                "rule": f"service_unavailable_{role}",
                "message": f"Prestation indisponible dans le catalogue : {role}. Le devis doit être vérifié avant présentation.",
            })
    if profile.get("service_options") is not None:
        for role in sorted((roles & SERVICE_ROLES) - set(profile["required_services"])):
            errors.append(f"Prestation non cochée ajoutée à tort : {role}")
    if profile["brand"]:
        cpus = [row for row in chosen if _role(row) == "cpu"]
        if not cpus or profile["brand"] not in normalize_key(" ".join(str(cpus[0].get(k) or "") for k in ("brand", "designation"))):
            errors.append(f"Contrainte processeur {profile['brand'].upper()} non respectée")
    if profile["gaming"]:
        cpus = [row for row in chosen if _role(row) == "cpu"]
        if cpus and (_cpu_tier(cpus[0]) or 99) < 5:
            errors.append("Positionnement gaming non défendable : Ryzen 5/Core 5 minimum requis")
        boards = [row for row in chosen if _role(row) == "motherboard"]
        if boards and _chipset(boards[0]):
            errors.append(f"Carte mère d'entrée de gamme {_chipset(boards[0]).upper()} non retenue pour un PC gaming neuf")
        ram_error = _gaming_ram_error(chosen)
        if ram_error:
            errors.append(ram_error)
    if profile["pc"] and not profile["storage_exception"]:
        storage = [row for row in chosen if _role(row) == "storage"]
        if storage and not all(_is_nvme(row) for row in storage):
            errors.append("Stockage non conforme : un SSD NVMe est requis par défaut")
    if profile["pc"]:
        ram = [row for row in chosen if _role(row) == "ram"]
        if any(memory_form_factor(row) == "sodimm" for row in ram):
            errors.append("Format mémoire non conforme : une tour de bureau exige de la DIMM, pas de la SO-DIMM portable")
        selected_case = next((row for row in chosen if _role(row) == "case"), None)
        if selected_case and not profile["gaming"]:
            selected_price = _price(selected_case)
            cheaper = [
                row for row in candidates
                if _role(row) == "case" and row["code"] != selected_case["code"]
                and _price(row) <= selected_price - 30
            ]
            commercial_text = normalize_key(" ".join(selection.get("arguments") or []))
            justified = any(token in commercial_text for token in ("boitier", "silenc", "compact", "connect", "finition", "esthet"))
            if cheaper and not justified and not (_case_features(selected_case) & {"quiet", "compact"}):
                best = min(cheaper, key=_price)
                errors.append(
                    "Boîtier bureautique mal positionné : "
                    f"{selected_price:.2f} € sélectionnés alors que {best['designation']} à {_price(best):.2f} € "
                    "est disponible sans bénéfice bureautique justifié"
                )
        # Requests created before V0.4.8 had no checkbox snapshot; retain their
        # historical BIOS inference.  For every new request, the checkbox is
        # authoritative and no technical inference may add or remove the line.
        if profile.get("service_options") is None:
            cpu = next((row for row in chosen if _role(row) == "cpu"), None)
            board = next((row for row in chosen if _role(row) == "motherboard"), None)
            bios_required = bios_update_required(cpu, board) if cpu and board else None
            if bios_required is True and "bios_update" not in roles:
                if any(_role(row) == "bios_update" for row in candidates):
                    errors.append("Mise à jour BIOS requise mais prestation absente de la proposition")
                else:
                    comparison_warnings.append({
                        "severity": "warning", "rule": "bios_update_unavailable",
                        "message": "Mise à jour BIOS requise, mais aucune prestation correspondante n'est disponible dans le catalogue.",
                    })
            elif bios_required is False and "bios_update" in roles:
                errors.append("Prestation BIOS injustifiée : le catalogue indique que le couple CPU/carte mère n'exige pas de mise à jour")
            elif bios_required is None and "bios_update" in roles:
                comparison_warnings.append({
                    "severity": "warning", "rule": "bios_update_unknown",
                    "message": "La nécessité de la mise à jour BIOS sélectionnée n'est pas documentée : validation vendeur requise.",
                })

    if parent:
        if _configuration_signature(chosen) == _configuration_signature(parent):
            errors.append("Variante identique à la proposition source : aucun changement réel détecté")
        if variant in {"amd", "intel"}:
            parent_cpus = [row for row in parent if _role(row) == "cpu"]
            chosen_cpus = [row for row in chosen if _role(row) == "cpu"]
            if parent_cpus and chosen_cpus and _line_code(parent_cpus[0]) == _line_code(chosen_cpus[0]):
                errors.append(f"Variante {variant.upper()} invalide : le processeur source n'a pas été remplacé")
            parent_boards = [row for row in parent if _role(row) == "motherboard"]
            chosen_boards = [row for row in chosen if _role(row) == "motherboard"]
            source_text = _row_text(parent_cpus[0]) if parent_cpus else ""
            source_other_brand = (variant == "intel" and re.search(r"\bamd\b|\bryzen\b", source_text)) or (variant == "amd" and re.search(r"\bintel\b|\bcore\b", source_text))
            if source_other_brand and parent_boards and chosen_boards and _line_code(parent_boards[0]) == _line_code(chosen_boards[0]):
                errors.append(f"Variante {variant.upper()} invalide : la plateforme/carte mère source n'a pas été adaptée")
        if profile["gaming"]:
            source_gpu = next((row for row in parent if _role(row) == "gpu"), None)
            chosen_gpu = next((row for row in chosen if _role(row) == "gpu"), None)
            if source_gpu and chosen_gpu and _line_code(source_gpu) != _line_code(chosen_gpu):
                source_rank = _gpu_performance_rank(source_gpu)
                chosen_rank = _gpu_performance_rank(chosen_gpu)
                minimum_ratio = 0.75 if variant == "economic" else 0.90
                if source_rank is not None and chosen_rank is not None and chosen_rank < source_rank * minimum_ratio:
                    errors.append(
                        "Alternative non conforme à l'usage gaming : la carte graphique "
                        f"{chosen_gpu.get('designation')} dégrade excessivement les performances par rapport à "
                        f"{source_gpu.get('designation')}"
                    )
                elif source_rank is None or chosen_rank is None:
                    comparison_warnings.append({
                        "severity": "warning",
                        "rule": "alternative_gpu_performance",
                        "message": "Performances GPU de l'alternative non comparables automatiquement : validation vendeur requise avant présentation au client.",
                    })
        parent_roles = {_role(row) for row in parent}
        for service_role in sorted(SERVICE_ROLES & parent_roles):
            if service_role not in roles:
                errors.append(f"Alternative incomplète : la prestation {service_role} de la proposition source a disparu")
    finance = calculate(chosen)
    if profile["gaming"]:
        gpu_total = sum(_price(row) * float(row.get("quantity") or 1) for row in chosen if _role(row) == "gpu")
        platform_total = sum(
            _price(row) * float(row.get("quantity") or 1)
            for row in chosen if _role(row) in {"cpu", "motherboard", "ram", "cooler"}
        )
        service_total = sum(
            _price(row) * float(row.get("quantity") or 1)
            for row in chosen if _role(row) in SERVICE_ROLES
        )
        material_reference = max(1.0, (float(budget) - service_total) if budget is not None else finance["total_ttc"] - service_total)
        if gpu_total and platform_total > gpu_total * 1.55 and platform_total > material_reference * 0.48:
            errors.append(
                "Répartition gaming déséquilibrée : la plateforme CPU/carte mère/RAM/refroidissement "
                f"représente {platform_total:.2f} € contre {gpu_total:.2f} € pour le GPU ; "
                "comparer une plateforme complète moins coûteuse avant de dégrader les performances graphiques"
            )
    if budget is not None:
        target = float(budget)
        if finance["total_ttc"] > target + 0.01:
            difference = finance["total_ttc"] - target
            comparison_warnings.append({
                "severity": "warning",
                "rule": "budget_target_exceeded",
                "message": (
                    f"Budget cible dépassé de {difference:.2f} € : total de {finance['total_ttc']:.2f} € TTC "
                    f"pour une cible de {target:.2f} €. La proposition est conservée pour arbitrage vendeur ; "
                    "la cohérence technique prime sur un plafond irréaliste."
                ),
            })
    compatibility = check_compatibility(chosen, _role)
    compatibility.extend(comparison_warnings)
    errors.extend(issue["message"] for issue in compatibility if issue["severity"] == "error")
    psus = [row for row in chosen if _role(row) == "psu"]
    power = estimate_power(chosen, _role)
    if psus and power["required_psu_w"]:
        selected_psu = psus[0]
        selected_w = psu_wattage(selected_psu)
        if selected_w:
            alternatives = []
            for row in candidates:
                if _role(row) != "psu" or row["code"] == selected_psu["code"]:
                    continue
                watts = psu_wattage(row)
                if watts and power["required_psu_w"] <= watts < selected_w and _price(row) <= _price(selected_psu):
                    alternatives.append((watts, row))
            commercial_text = normalize_key(" ".join(selection.get("arguments") or []))
            justified = any(token in commercial_text for token in ("evolut", "connect", "rendement", "qualit", "protection", "promotion", "moins cher"))
            if alternatives and selected_w - min(w for w, _ in alternatives) >= 150 and not justified:
                best_w, _ = min(alternatives, key=lambda item: (item[0], _price(item[1])))
                errors.append(f"Alimentation surdimensionnée sans bénéfice justifié : {selected_w:g} W sélectionnés, {best_w:g} W suffisent avec la réserve calculée")
    return errors, chosen, compatibility


def _number_from_row(row: dict, *names) -> float | None:
    technical = effective_technical(_DictRow(row))
    wanted = {normalize_key(name).replace(" ", "_") for name in names}
    for key, value in technical.items():
        if normalize_key(str(key)).replace(" ", "_") in wanted:
            match = re.search(r"\d+(?:[.,]\d+)?", str(value or ""))
            if match:
                return float(match.group(0).replace(",", "."))
    return None


COOLING_ERROR_RULES = {
    "cpu_cooling_kind", "cooler_socket", "cooler_capacity", "cooler_height", "cpu_cooler_missing",
}


def _repair_cpu_cooling(selection: dict, chosen: list[dict], candidates: list[dict], compatibility: list[dict]) -> dict | None:
    """Resolve a CPU-cooling error from catalogue evidence before asking Qwen again.

    Cooling is a bounded replacement problem: remove the current CPU cooler, try
    each available real cooler, and prefer the option with the best documented
    physical compatibility before price. Unknown socket or dimensions remain
    visible warnings; an unpublished thermal wattage is neutral.
    """
    current_errors = [
        issue for issue in compatibility
        if issue.get("severity") == "error" and issue.get("rule") in COOLING_ERROR_RULES
    ]
    if not current_errors:
        return None
    cooling_candidates = [
        row for row in candidates
        if _role(row) == "cooler" and cooling_kind(row) != "case_fan" and _available(row)
    ]
    if not cooling_candidates:
        return None
    base = [dict(row) for row in chosen if _role(row) != "cooler"]
    ranked: list[tuple[int, float, int, dict]] = []
    for row in cooling_candidates:
        trial = [*base, {**row, "quantity": 1.0}]
        issues = check_compatibility(trial, _role)
        blocking = sum(
            1 for issue in issues
            if issue.get("severity") == "error" and issue.get("rule") in COOLING_ERROR_RULES
        )
        warnings = sum(
            1 for issue in issues
            if issue.get("severity") == "warning" and issue.get("rule") in COOLING_ERROR_RULES
        )
        ranked.append((blocking, _price(row), warnings, row))
    blocking, _, _, replacement = min(ranked, key=lambda item: (item[0], item[2], item[1]))
    if blocking:
        return None
    by_code = {row["code"]: row for row in candidates}
    hardware_lines = [
        line for line in selection["lines"]
        if line.get("code") not in by_code or _role(by_code[line["code"]]) != "cooler"
    ]
    return {**selection, "lines": [*hardware_lines, {"code": replacement["code"], "quantity": 1.0}]}


def _merge_validation_issues(compatibility: list[dict], errors: list[str]) -> list[dict]:
    """Keep every unresolved validation error on the visible seller result."""
    merged = [dict(issue) for issue in compatibility]
    messages = {str(issue.get("message") or "") for issue in merged}
    for index, message in enumerate(errors, start=1):
        if message in messages:
            continue
        merged.append({
            "severity": "error",
            "rule": f"validation_unresolved_{index}",
            "message": message,
        })
        messages.add(message)
    return merged


def _validation_status(compatibility: list[dict], corrected: bool = False) -> str:
    """Map deterministic evidence to the four seller-facing states."""
    if any(issue.get("severity") == "error" for issue in compatibility):
        return "error"
    if any(issue.get("severity") == "warning" for issue in compatibility):
        return "warning"
    return "corrected" if corrected else "ok"


def _insert_proposal(con, relation_id: int, variant: str, parent_id: int | None, selection: dict, chosen: list[dict], compatibility: list[dict], attempts: int, unresolved: bool = False) -> int:
    finance = calculate(chosen)
    status = _validation_status(compatibility, corrected=attempts > 1)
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
        "ai_status": "incomplete" if unresolved else ("ok" if attempts == 1 else "corrected"),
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


def create_quote(con, customer_name: str, needs: str, budget: float | None, constraints: str, service_options: dict | None = None) -> tuple[int, int]:
    now = utcnow()
    stored_constraints = encode_service_options(constraints, service_options)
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
                "constraints": stored_constraints,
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
        "constraints": stored_constraints,
        # Original V0.4 production layout.
        "client_name": customer_name,
        "constraints_text": stored_constraints,
        "status": "generating",
        "selected_proposal_id": None,
        # Shared fields.
        "needs": needs,
        "budget_ttc": budget,
        "created_at": now,
        "updated_at": now,
    })
    return qid, rid


def generate_proposal(con, config: dict, quote_id: int | None, needs: str, budget: float | None, constraints: str, variant: str = "main", parent_id: int | None = None, progress: Callable[[str, int, dict], None] | None = None, request_id: int | None = None, service_options: dict | None = None) -> tuple[int, dict]:
    started = time.monotonic()
    notify = progress or (lambda stage, pct, meta: None)
    notify("analyse", 12, {"message": "J'analyse les besoins du client, l'usage principal et les contraintes."})
    candidates = _candidate_rows(
        con, needs, budget, constraints,
        int(config.get("GENERATION_CANDIDATES_PER_ROLE", 6)),
        int(config.get("GENERATION_MAX_CANDIDATES", 60)),
        variant, service_options,
    )
    if not candidates:
        raise ValueError("Aucun article disponible ne correspond au catalogue exploitable.")
    profile = _request_profile(needs, constraints, variant, service_options)
    missing_pool = [role for role in profile["required_roles"] if not any(_role(row) == role for row in candidates)]
    missing_services = [role for role in profile["required_services"] if not any(_role(row) == role for row in candidates)]
    notify("preselection", 30, {
        "candidate_count": len(candidates),
        "errors": [
            *(["Familles matérielles absentes du catalogue : " + ", ".join(missing_pool)] if missing_pool else []),
            *(["Prestations cochées absentes du catalogue : " + ", ".join(missing_services)] if missing_services else []),
        ],
        "message": f"Je compare {len(candidates)} articles disponibles après élimination des choix inadaptés.",
    })
    parent = None
    if parent_id:
        parent = []
        for raw in con.execute("SELECT * FROM proposal_lines_v4 WHERE proposal_id=?", (parent_id,)):
            line = dict(raw)
            code = _line_code(line)
            product = con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone()
            merged = dict(product) if product else {}
            merged.update({key: value for key, value in line.items() if value is not None})
            merged["code"] = code
            parent.append(merged)
    errors: list[str] = []
    previous: dict | None = None
    previous_compatibility: list[dict] = []
    last_result: tuple[dict, list[dict], list[dict], list[str], int] | None = None
    telemetry = {"prompt_chars": 0, "prompt_tokens": 0, "completion_tokens": 0, "model_calls": 0}
    max_attempts = 1 + int(config.get("OLLAMA_CORRECTION_ATTEMPTS", 2))
    for attempt in range(1, max_attempts + 1):
        stage = "generation" if attempt == 1 else "correction"
        message = (
            "Qwen3 construit une première configuration à partir de la présélection."
            if attempt == 1 else
            f"Je corrige uniquement les choix problématiques détectés (tentative {attempt})."
        )
        notify(stage, 35 + min(attempt, 3) * 15, {"attempt": attempt, "errors": errors, "message": message})
        prompt = _prompt(
            needs, budget, constraints, candidates, variant, parent, errors, previous,
            float(config.get("GENERATION_BUDGET_TOLERANCE", 150)),
            int(config.get("GENERATION_KNOWLEDGE_CHARS", 120)),
            service_options,
        )
        telemetry["prompt_chars"] += len(prompt)
        telemetry["model_calls"] += 1
        notify(stage, 45 + min(attempt, 3) * 10, {
            "attempt": attempt, "errors": errors, "message": "J'attends la réponse structurée de Qwen3.", **telemetry,
        })
        data = generate_json(config, SYSTEM_PROMPT, prompt)
        model_meta = data.get("_ollama_meta") if isinstance(data, dict) else None
        if isinstance(model_meta, dict):
            telemetry["prompt_tokens"] += int(model_meta.get("prompt_tokens") or 0)
            telemetry["completion_tokens"] += int(model_meta.get("completion_tokens") or 0)
        notify(stage, 50 + min(attempt, 3) * 10, {
            "attempt": attempt, "errors": errors, "message": "La réponse de Qwen3 est reçue ; je contrôle les références et les quantités.", **telemetry,
        })
        try:
            model_selection = _normalize_ai_output(data, candidates)
            model_selection = _apply_required_services(model_selection, candidates, profile)
        except (ValueError, KeyError, TypeError) as exc:
            errors = [str(exc)]
            continue
        allowed_roles = _correction_roles(errors, previous_compatibility) if previous else set()
        selection = (
            _preserve_unaffected_roles(previous, model_selection, candidates, allowed_roles)
            if previous else model_selection
        )
        notify("selection", 72, {
            "attempt": attempt,
            "selected_references": _selection_references(selection, candidates),
            "model_selected_references": _selection_references(model_selection, candidates),
            "previous_selected_references": _selection_references(previous, candidates),
            "reference_changes": _reference_changes(previous, selection, candidates),
            "allowed_correction_roles": sorted(allowed_roles),
            "message": (
                "Je conserve les composants non concernés et trace les références avant/après correction."
                if previous else "Je trace les références de la première sélection structurée."
            ),
        })
        notify("validation", 78, {
            "attempt": attempt,
            "message": "Je vérifie les compatibilités, les performances essentielles, le budget et la consommation électrique.",
        })
        errors, chosen, compatibility = _validate_selection(
            con, selection, candidates, needs, budget, constraints,
            float(config.get("GENERATION_BUDGET_TOLERANCE", 150)),
            variant,
            parent,
            service_options,
        )
        repaired = _repair_cpu_cooling(selection, chosen, candidates, compatibility)
        if repaired is not None:
            selection = repaired
            notify("correction", 84, {
                "attempt": attempt,
                "message": "IAQuote remplace déterministement le refroidissement CPU à partir des références compatibles du catalogue.",
            })
            errors, chosen, compatibility = _validate_selection(
                con, selection, candidates, needs, budget, constraints,
                float(config.get("GENERATION_BUDGET_TOLERANCE", 150)),
                variant,
                parent,
                service_options,
            )
        previous = selection
        previous_compatibility = list(compatibility)
        last_result = (selection, chosen, compatibility, list(errors), attempt)
        if errors:
            if attempt < max_attempts:
                continue
            break
        notify("enregistrement", 92, {
            "attempt": attempt,
            "message": "Les contrôles bloquants sont satisfaits ; j'enregistre la proposition et ses indicateurs.",
        })
        relation_id = _proposal_relation_id(con, quote_id, request_id)
        proposal_id = _insert_proposal(con, relation_id, variant, parent_id, selection, chosen, compatibility, attempt)
        if quote_id is not None and "status" in _table_columns(con, "quotes"):
            con.execute("UPDATE quotes SET status='proposed' WHERE id=?", (quote_id,))
        _mark_request_completed(con, relation_id, proposal_id)
        result = {"proposal_id": proposal_id, "attempts": attempt, "candidate_count": len(candidates), "duration_ms": int((time.monotonic()-started)*1000), "validation_errors": [], "compatibility": compatibility, **telemetry}
        notify("termine", 100, {**result, "message": "La proposition est prête. Son niveau de validation technique est affiché sur la fiche vendeur."})
        return proposal_id, result
    if last_result is not None:
        selection, chosen, compatibility, unresolved_errors, attempt = last_result
        compatibility = _merge_validation_issues(compatibility, unresolved_errors)
        notify("enregistrement", 92, {
            "attempt": attempt,
            "errors": unresolved_errors,
            "message": "La correction reste incomplète ; j'enregistre le résultat produit avec toutes ses erreurs pour arbitrage vendeur.",
        })
        relation_id = _proposal_relation_id(con, quote_id, request_id)
        proposal_id = _insert_proposal(
            con, relation_id, variant, parent_id, selection, chosen,
            compatibility, attempt, unresolved=True,
        )
        if quote_id is not None and "status" in _table_columns(con, "quotes"):
            con.execute("UPDATE quotes SET status='proposed' WHERE id=?", (quote_id,))
        _mark_request_completed(con, relation_id, proposal_id)
        result = {
            "proposal_id": proposal_id,
            "attempts": attempt,
            "candidate_count": len(candidates),
            "duration_ms": int((time.monotonic()-started)*1000),
            "validation_errors": unresolved_errors,
            "compatibility": compatibility,
            **telemetry,
        }
        notify("termine", 100, {
            **result,
            "message": "La proposition est consultable. Elle reste à arbitrer car certains contrôles n'ont pas pu être satisfaits.",
        })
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