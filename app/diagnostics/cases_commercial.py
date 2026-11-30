from __future__ import annotations

import unittest

from app.services.pricing import calculate
from app.services.proposals import _commercially_allowed, _gaming_ram_error, _request_profile

from .support import diagnostic, row


class CommercialDiagnostics(unittest.TestCase):
    @diagnostic("COMM-001", "La contrainte AMD est extraite", "app.services.proposals._request_profile")
    def test_requested_cpu_brand(self):
        profile = _request_profile("PC gaming Fortnite", "processeur AMD")
        self.assertEqual(profile["brand"], "amd")
        self.assertIn("gpu", profile["required_roles"])

    @diagnostic("COMM-002", "Un processeur Intel est exclu d'une demande AMD", "app.services.proposals._commercially_allowed")
    def test_requested_brand_filters_other_brand(self):
        profile = _request_profile("PC gaming", "processeur AMD")
        intel = row("Intel Core i5-12400F", "Processeur", {"socket": "LGA1700"}, brand="Intel")
        self.assertFalse(_commercially_allowed(intel, profile))

    @diagnostic("COMM-003", "NVMe requis par défaut pour un PC", "app.services.proposals._commercially_allowed")
    def test_nvme_default(self):
        profile = _request_profile("PC bureautique", "")
        sata = row("SSD SATA", "Disque SSD", {"nvme": False, "storage_interface": "SATA"})
        self.assertFalse(_commercially_allowed(sata, profile))

    @diagnostic("COMM-004", "SATA autorisé lorsqu'il est explicitement demandé", "app.services.proposals._commercially_allowed")
    def test_explicit_sata_exception(self):
        profile = _request_profile("PC bureautique", "SSD SATA demandé")
        sata = row("SSD SATA", "Disque SSD", {"nvme": False, "storage_interface": "SATA"})
        self.assertTrue(_commercially_allowed(sata, profile))

    @diagnostic("COMM-005", "Ryzen 3 refusé pour un PC gaming neuf", "app.services.proposals._commercially_allowed")
    def test_gaming_cpu_floor(self):
        profile = _request_profile("PC gaming Fortnite", "AMD")
        ryzen3 = row("AMD Ryzen 3 3200G", "Processeur", {"socket": "AM4"}, brand="AMD")
        self.assertFalse(_commercially_allowed(ryzen3, profile))

    @diagnostic("COMM-006", "Prix et marges calculés sans appel externe", "app.services.pricing.calculate")
    def test_price_and_margin_calculation(self):
        finance = calculate([
            {"sale_price_ttc": 120, "purchase_price_ht": 60, "quantity": 1, "article_type": "hardware"},
            {"sale_price_ttc": 60, "purchase_price_ht": None, "quantity": 1, "article_type": "service"},
        ])
        self.assertEqual(finance["total_ttc"], 180.0)
        self.assertEqual(finance["revenue_ht"], 150.0)
        self.assertEqual(finance["purchase_total_ht"], 60.0)
        self.assertEqual(finance["gross_margin_ht"], 90.0)

    @diagnostic("COMM-007", "Le budget reste une cible commerciale", "app.services.pricing.calculate")
    def test_total_is_not_truncated_to_budget(self):
        finance = calculate([{"sale_price_ttc": 899, "purchase_price_ht": 500, "quantity": 1, "article_type": "hardware"}])
        self.assertEqual(finance["total_ttc"], 899.0)

    @diagnostic("COMM-008", "16 Go minimum pour un PC gaming neuf", "app.services.proposals._gaming_ram_error")
    def test_gaming_ram_floor(self):
        eight = row("Kingston DDR4 8 Go", "Mémoire PC", {"Capacité": "8 Go"}, quantity=1)
        sixteen = row("Kingsman DDR4 16 Go", "Mémoire PC", {"Capacité": "16 Go"}, quantity=1)
        self.assertIsNotNone(_gaming_ram_error([eight]))
        self.assertIsNone(_gaming_ram_error([sixteen]))
