from __future__ import annotations

import json

from app.services.classification import identify_product, registered_categories
from app.services.proposals import _role
from app.services.qualification import qualify_product


PRODUCTION_CATEGORIES = [
    "Accessoires PC portable", "Accessoires disque dur", "Accessoires divers boîtier",
    "Adaptateur audio", "Alimentation", "Alimentation PC", "Autres accessoires jeu",
    "Aérosol", "Boîtier PC", "Boîtier disque dur", "Bras & Pied", "CPL",
    "Carte graphique", "Carte mère", "Carte mémoire", "Carte réseau",
    "Carte son externe", "Cartouche imprimante", "Casque", "Chargeur PC portable",
    "Chargeur téléphone", "Chiffon, lingette", "Clavier PC", "Clé USB",
    "Connecteur bluetooth", "Connectique RJ11 & RJ12", "Connectique RJ45",
    "Câble & Adaptateur", "Câble RJ11, RJ9 & RJ12", "Câble RJ45", "Câble Secteur",
    "Câble audio Jack", "DVI", "DisplayPort", "Disque SSD", "Disque dur externe",
    "Disque dur interne", "Enceinte Bluetooth", "Enceinte PC", "HDMI", "Hub USB",
    "Imprimante multifonction", "Lecteur carte mémoire", "Lecteur graveur",
    "Logiciel bureautique", "Micro-casque", "Microphone", "Modem & routeur",
    "Mémoire PC", "Onduleur", "PC portable", "Pack clavier souris", "Pavé numérique",
    "Prestation de service", "Prise parafoudre", "Processeur", "Pâte thermique PC",
    "Rack HDD interne", "Répéteur Wi-Fi", "Sac, sacoche, housse", "Serial ATA",
    "Serveur NAS", "Souris PC", "Station d'accueil PC portable", "Switch",
    "Sélection des meilleurs joypads du web sur LDLC", "Tapis de souris", "USB", "VGA",
    "Ventilateur PC portable", "Ventilateur boîtier", "Ventilateur processeur", "Webcam",
    "Windows", "Écran PC",
]


def product(category: str, designation: str = "Article de test", technical: dict | None = None, **extra):
    return {
        "code": extra.pop("code", "TEST"),
        "designation": designation,
        "category": category,
        "article_type": extra.pop("article_type", "hardware"),
        "technical_json": json.dumps(technical or {}, ensure_ascii=False),
        "manual_technical_json": json.dumps(extra.pop("manual", {}), ensure_ascii=False),
        **extra,
    }


def test_all_observed_non_empty_categories_are_registered():
    registry = registered_categories()
    missing = [category for category in PRODUCTION_CATEGORIES if identify_product(product(category)).family == "unknown"]
    assert missing == []
    assert len(PRODUCTION_CATEGORIES) == 75
    assert len(registry) >= len(PRODUCTION_CATEGORIES)


def test_known_non_pc_products_are_identified_without_fake_technical_requirements():
    for category in ("Autres accessoires jeu", "Lecteur graveur", "Connecteur bluetooth", "HDMI", "Clavier PC", "Tapis de souris"):
        result = qualify_product(product(category))
        assert result.identification_status == "identified"
        assert result.status == "identified"
        assert result.issues == []


def test_only_real_pc_families_require_technical_completion():
    result = qualify_product(product("Processeur", "AMD Ryzen sans fiche"))
    assert result.role == "cpu"
    assert result.status == "needs_review"
    assert result.issues[0]["code"] == "missing_technical_data"


def test_blank_categories_use_commercial_designation_but_never_arbitrary_technical_json():
    cpu = identify_product(product("", "AMD Ryzen 5 5500", {"Socket": "AM4"}))
    unknown = identify_product(product("", "Référence interne X42", {"Socket": "AM4"}))
    assert (cpu.family, cpu.source) == ("cpu", "designation")
    assert (unknown.family, unknown.identified) == ("unknown", False)


def test_ambiguous_power_category_distinguishes_complete_psu_from_adapter():
    psu = identify_product(product("Alimentation", "Corsair CX650 ATX 650 W"))
    adapter = identify_product(product("Alimentation", "Nedis Adaptateur Molex vers 2x SATA"))
    assert (psu.family, psu.technical_qualification) == ("psu", True)
    assert (adapter.family, adapter.technical_qualification) == ("power_accessory", False)


def test_external_and_removable_storage_keep_legacy_role_but_distinct_family():
    assert _role(product("Disque SSD", "WD Green SN350 NVMe")) == "storage"
    assert _role(product("Disque dur externe", "Kingston XS2000")) == "storage"
    assert _role(product("Carte mémoire", "Kingston Canvas microSD")) == "storage"
    assert identify_product(product("Disque dur externe", "Kingston XS2000")).family == "external_storage"
    assert identify_product(product("Carte mémoire", "Kingston Canvas microSD")).family == "removable_storage"


def test_manual_commercial_family_is_auditable_and_wins():
    identity = identify_product(product("", "Référence interne X42", manual={"product_family": "webcam"}))
    assert (identity.family, identity.source, identity.identified) == ("webcam", "manual", True)
