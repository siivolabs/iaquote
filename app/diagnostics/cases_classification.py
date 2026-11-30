from __future__ import annotations

import unittest

from app.services.compatibility import cooling_kind
from app.services.classification import identify_product
from app.services.qualification import qualify_product
from app.services.proposals import _role, functional_family

from .support import diagnostic, row


class ClassificationDiagnostics(unittest.TestCase):
    @diagnostic("CLS-001", "Rôle cooler, jamais cpu", "app.services.proposals._role")
    def test_cpu_cooler_primary_role(self):
        product = row("Arctic Freezer 36 A-RGB (Noir)", "Ventilateur processeur", {"sockets": ["AM4", "AM5"]})
        self.assertEqual(_role(product), "cooler", "attendu cooler, obtenu %s" % _role(product))

    @diagnostic("CLS-002", "Rôle case_fan", "app.services.proposals._role")
    def test_case_fan_primary_role(self):
        product = row("Arctic P12 Silent (Noir)", "Ventilateur boîtier", {"diameter_mm": 120})
        self.assertEqual(_role(product), "case_fan")

    @diagnostic("CLS-003", "Rôle case", "app.services.proposals._role")
    def test_case_primary_role(self):
        product = row("Aerocool CS-110 Blanc", "Boîtier PC", {"watercooling": "120 mm"})
        self.assertEqual(_role(product), "case")

    @diagnostic("CLS-004", "Un boîtier n'est pas un refroidisseur CPU", "app.services.compatibility.cooling_kind")
    def test_case_is_not_cooling_device(self):
        product = row("Aerocool CS-110 Blanc", "Boîtier PC", {"Compatibilité watercooling": "120 mm"})
        self.assertIsNone(cooling_kind(product), "attendu None, obtenu %s" % cooling_kind(product))

    @diagnostic("CLS-005", "Rôle cpu", "app.services.proposals._role")
    def test_processor_role_stays_stable(self):
        product = row("AMD Ryzen 5 5500 Wraith Stealth", "Processeur", {"cooler_included": True})
        self.assertEqual(_role(product), "cpu")

    @diagnostic("CLS-006", "Une carte microSD reste du stockage", "app.services.proposals._role")
    def test_micro_sd_is_not_ram(self):
        product = row("Kingston Canvas Select Plus 128 Go microSDXC", "Mémoire", {"capacity_gb": 128})
        self.assertEqual(_role(product), "storage")

    @diagnostic("CLS-007", "Une mémoire PC Kingston reste de la RAM", "app.services.proposals.functional_family")
    def test_kingston_pc_memory_is_ram(self):
        product = row("Kingston 8 Go DDR4 3200 MHz CL22 1Rx16", "Mémoire PC", {"memory_type": "DDR4"})
        self.assertEqual(functional_family(product), "ram")

    @diagnostic("CLS-008", "Un disque externe est distingué du stockage interne", "app.services.proposals.functional_family")
    def test_external_drive_family(self):
        product = row("Kingston XS2000 1 To", "Disque dur externe", {"capacity": "1 To"})
        self.assertEqual(functional_family(product), "external_storage")

    @diagnostic("CLS-009", "Un adaptateur Molex/SATA n'est pas une alimentation", "app.services.proposals._role")
    def test_power_adapter_is_accessory(self):
        product = row("Nedis Adaptateur d'alimentation Molex vers 2x SATA", "Alimentation", {"interface": "SATA"})
        self.assertEqual(_role(product), "accessory")

    @diagnostic("CLS-010", "Un câble HDMI est identifié sans grille PC", "app.services.classification.identify_product")
    def test_hdmi_identity(self):
        identity = identify_product(row("Adaptateur DisplayPort vers HDMI", "HDMI", {}))
        self.assertEqual((identity.family, identity.technical_qualification), ("video_cable", False))

    @diagnostic("CLS-011", "Un accessoire connu n'est pas déclaré insuffisant", "app.services.qualification.qualify_product")
    def test_known_accessory_is_identified(self):
        result = qualify_product(row("ASUS ROG Throne II Core", "Autres accessoires jeu", {}))
        self.assertEqual(result.status, "identified")

    @diagnostic("CLS-012", "Le stockage externe garde une famille distincte", "app.services.classification.identify_product")
    def test_external_storage_not_system_disk(self):
        product = row("Kingston XS2000 1 To", "Disque dur externe", {"capacity": "1 To"})
        self.assertEqual(identify_product(product).family, "external_storage")

    @diagnostic("CLS-013", "Une catégorie vide exploite une désignation explicite", "app.services.classification.identify_product")
    def test_blank_category_designation_fallback(self):
        identity = identify_product(row("AMD Ryzen 5 5500", "", {"socket": "AM4"}))
        self.assertEqual((identity.family, identity.source), ("cpu", "designation"))

    @diagnostic("CLS-014", "Un article réellement inconnu reste à compléter", "app.services.qualification.qualify_product")
    def test_unknown_product_never_gets_arbitrary_family(self):
        result = qualify_product(row("Article sans indication exploitable", "", {}))
        self.assertEqual((result.role, result.status), ("unknown", "needs_review"))
