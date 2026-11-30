from __future__ import annotations

"""Category-first commercial identification for the universal catalogue.

The imported commercial category is authoritative.  Designation parsing is only
used to resolve an explicitly ambiguous/blank category or a future category that
is not yet in the registry.  This module has no dependency on quote generation,
normalization, SQLite, Ollama, or the network.
"""

import json
import re
from dataclasses import dataclass

from .catalog import normalize_key


@dataclass(frozen=True)
class ProductIdentity:
    family: str
    identified: bool
    source: str
    technical_qualification: bool


# Every non-empty category observed in the imported 270-item catalogue is
# represented here.  Values describe the product itself, not whether it belongs
# in a PC build.
_CATEGORY_FAMILIES = {
    "accessoires pc portable": "laptop_accessory",
    "accessoires disque dur": "storage_accessory",
    "accessoires divers boitier": "case_accessory",
    "adaptateur audio": "audio_adapter",
    "alimentation": "power_accessory",  # Catalogue category used by Molex/SATA adapters.
    "alimentation pc": "psu",
    "autres accessoires jeu": "gaming_accessory",
    "aerosol": "cleaning_supply",
    "boitier pc": "case",
    "boitier disque dur": "drive_enclosure",
    "bras pied": "monitor_mount",
    "cpl": "powerline_adapter",
    "carte graphique": "gpu",
    "carte mere": "motherboard",
    "carte memoire": "removable_storage",
    "carte reseau": "network_adapter",
    "carte son externe": "external_sound_card",
    "cartouche imprimante": "printer_consumable",
    "casque": "headphones",
    "chargeur pc portable": "laptop_charger",
    "chargeur telephone": "phone_charger",
    "chiffon lingette": "cleaning_supply",
    "clavier pc": "keyboard",
    "cle usb": "usb_flash_drive",
    "connecteur bluetooth": "bluetooth_adapter",
    "connectique rj11 rj12": "telecom_cable",
    "connectique rj45": "network_cable",
    "cable adaptateur": "cable_adapter",
    "cable rj11 rj9 rj12": "telecom_cable",
    "cable rj45": "network_cable",
    "cable secteur": "power_cable",
    "cable audio jack": "audio_cable",
    "dvi": "video_cable",
    "displayport": "video_cable",
    "disque ssd": "storage",
    "disque dur externe": "external_storage",
    "disque dur interne": "storage",
    "enceinte bluetooth": "bluetooth_speaker",
    "enceinte pc": "pc_speaker",
    "hdmi": "video_cable",
    "hub usb": "usb_hub",
    "imprimante multifonction": "multifunction_printer",
    "lecteur carte memoire": "card_reader",
    "lecteur graveur": "optical_drive",
    "logiciel bureautique": "office_software",
    "micro casque": "headset",
    "microphone": "microphone",
    "modem routeur": "router",
    "memoire pc": "ram",
    "onduleur": "ups",
    "pc portable": "laptop",
    "pack clavier souris": "keyboard_mouse_pack",
    "pave numerique": "numeric_keypad",
    "prestation de service": "service",
    "prise parafoudre": "surge_protector",
    "processeur": "cpu",
    "pate thermique pc": "thermal_paste",
    "rack hdd interne": "drive_rack",
    "repeteur wi fi": "wifi_repeater",
    "sac sacoche housse": "carrying_case",
    "serial ata": "storage_cable",
    "serveur nas": "nas",
    "souris pc": "mouse",
    "station d accueil pc portable": "laptop_dock",
    "switch": "network_switch",
    "selection des meilleurs joypads du web sur ldlc": "game_controller",
    "tapis de souris": "mouse_pad",
    "usb": "usb_cable",
    "vga": "video_cable",
    "ventilateur pc portable": "laptop_fan",
    "ventilateur boitier": "case_fan",
    "ventilateur processeur": "cooler",
    "webcam": "webcam",
    "windows": "os_software",
    "ecran pc": "monitor",
    # Legacy/import aliases already supported by earlier IAQuote fixtures.
    "processeurs": "cpu",
    "memoire ram": "ram",
    "stockage": "storage",
    "boitier": "case",
    "prestation": "service",
}

TECHNICAL_FAMILIES = frozenset({
    "cpu", "motherboard", "ram", "storage", "removable_storage", "external_storage",
    "gpu", "psu", "case", "cooler",
})

_FAMILY_ALIASES = {
    "cpu_cooler": "cooler",
    "chassis_fan": "case_fan",
    "internal_storage": "storage",
    "memory_card": "removable_storage",
    "software": "software",
    "power_supply": "psu",
}

# Conservative fallbacks for the two blank categories and future imports.
# More specific accessory patterns precede PC-component patterns.
_FALLBACK_RULES = (
    ("power_accessory", r"\b(?:adaptateur|cable|cordon|rallonge|convertisseur)\b.*\b(?:molex|sata|alimentation|pcie|pci express)\b|\b(?:molex|sata|alimentation|pcie|pci express)\b.*\b(?:adaptateur|cable|cordon|rallonge|convertisseur)\b"),
    ("removable_storage", r"\b(?:carte memoire|micro ?sd(?:hc|xc)?|sdhc|sdxc|compactflash)\b"),
    ("external_storage", r"\b(?:disque dur externe|ssd externe|external (?:ssd|hdd|drive)|stockage externe)\b"),
    ("cooler", r"\b(?:ventirad|ventilateur processeur|ventilateur cpu|watercooling|cpu cooler)\b"),
    ("case_fan", r"\b(?:ventilateur boitier|case fan|chassis fan)\b"),
    ("motherboard", r"\b(?:carte mere|motherboard|mainboard)\b"),
    ("gpu", r"\b(?:carte graphique|graphics card|geforce|radeon|rtx|gpu)\b"),
    ("cpu", r"\b(?:processeur|processor|ryzen|core i[3579]?|core ultra|athlon|pentium|celeron)\b"),
    ("ram", r"\b(?:memoire pc|ram|dimm|ddr[345])\b"),
    ("storage", r"\b(?:ssd|nvme|disque dur interne|hdd)\b"),
    ("psu", r"\b(?:alimentation pc|power supply|bloc alim|psu)\b"),
    ("case", r"\b(?:boitier pc|tour pc|pc case)\b"),
    ("os_software", r"\b(?:windows|systeme d exploitation|operating system)\b"),
    ("video_cable", r"\b(?:hdmi|displayport|dvi|vga)\b"),
    ("service", r"\b(?:prestation|montage|installation|mise a jour bios)\b"),
)


def _manual_family(row: dict) -> str | None:
    raw = row.get("manual_technical_json")
    try:
        manual = raw if isinstance(raw, dict) else json.loads(raw or "{}")
    except (TypeError, ValueError):
        return None
    if not isinstance(manual, dict):
        return None
    value = normalize_key(str(manual.get("product_family") or manual.get("commercial_family") or "")).replace(" ", "_")
    value = _FAMILY_ALIASES.get(value, value)
    known = set(_CATEGORY_FAMILIES.values()) | TECHNICAL_FAMILIES | {"software", "pack", "service"}
    return value if value in known else None


def identify_product(row: dict) -> ProductIdentity:
    """Identify one product without applying PC compatibility rules."""
    manual = _manual_family(row)
    if manual:
        return ProductIdentity(manual, True, "manual", manual in TECHNICAL_FAMILIES)

    category = normalize_key(str(row.get("category") or ""))
    designation = normalize_key(str(row.get("designation") or row.get("designation_snapshot") or ""))
    if category == "alimentation":
        # This imported category contains accessories in the production CSV,
        # while historical catalogues also used it for complete PSU units.
        # A complete unit has an explicit PSU/ATX or rated-wattage signal.
        if re.search(r"\b(?:bloc alim|power supply|psu|atx|sfx)\b|\b\d{3,4}\s*w\b", designation):
            return ProductIdentity("psu", True, "category_designation", True)
        return ProductIdentity("power_accessory", True, "category", False)
    if category in _CATEGORY_FAMILIES:
        family = _CATEGORY_FAMILIES[category]
        return ProductIdentity(family, True, "category", family in TECHNICAL_FAMILIES)

    article_type = normalize_key(str(row.get("article_type") or "hardware"))
    if article_type in {"service", "software", "pack"}:
        return ProductIdentity(article_type, True, "article_type", False)

    # Unknown categories are not guessed from enriched technical JSON.  Only the
    # imported category and commercial designation can identify the product.
    text = f" {category} {designation} "
    for family, pattern in _FALLBACK_RULES:
        if re.search(pattern, text):
            source = "designation" if not category else "category_designation"
            return ProductIdentity(family, True, source, family in TECHNICAL_FAMILIES)

    return ProductIdentity("unknown", False, "unknown", False)


def functional_family(row: dict) -> str | None:
    identity = identify_product(row)
    return identity.family if identity.identified else None


def proposal_role(row: dict) -> str:
    """Translate commercial identity to the deliberately narrower quote roles."""
    identity = identify_product(row)
    role_by_family = {
        "cpu": "cpu",
        "motherboard": "motherboard",
        "ram": "ram",
        "storage": "storage",
        "gpu": "gpu",
        "psu": "psu",
        "case": "case",
        "cooler": "cooler",
        "case_fan": "case_fan",
        "os_software": "os",
    }
    return role_by_family.get(identity.family, "accessory" if identity.identified else "other")


def registered_categories() -> dict[str, str]:
    """Return a copy for deterministic diagnostics and future admin tooling."""
    return dict(_CATEGORY_FAMILIES)
