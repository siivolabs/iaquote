from __future__ import annotations

import unittest

from app.services.compatibility import cooling_kind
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
