from __future__ import annotations

import json
import unittest

from app.services.compatibility import psu_wattage
from app.services.normalization import normalized_technical

from .support import diagnostic, row


class NormalizationDiagnostics(unittest.TestCase):
    @diagnostic("NORM-001", "Socket AM4", "app.services.normalization.normalized_technical")
    def test_b550_socket(self):
        product = row("Gigabyte B550 EAGLE WIFI6", "Carte mère", {"Processeur": "Support du processeur AMD AM4"})
        self.assertEqual(normalized_technical(product).get("socket"), "am4")

    @diagnostic("NORM-002", "Socket LGA1700", "app.services.normalization.normalized_technical")
    def test_intel_12400f_socket(self):
        product = row("Intel Core i5-12400F", "Processeur", {"Support du processeur": "Intel 1700"})
        self.assertEqual(normalized_technical(product).get("socket"), "lga1700")

    @diagnostic("NORM-003", "Longueur GPU maximale 255 mm", "app.services.normalization.normalized_technical")
    def test_cs110_gpu_clearance(self):
        product = row("Aerocool CS-110 Blanc", "Boîtier PC", {"Principales caractéristiques": "Longueur max. carte graphique 255 mm"})
        self.assertEqual(normalized_technical(product).get("max_gpu_length_mm"), 255.0)

    @diagnostic("NORM-004", "Hauteur ventirad maximale 138 mm", "app.services.normalization.normalized_technical")
    def test_cs110_cooler_clearance(self):
        product = row("Aerocool CS-110 Blanc", "Boîtier PC", {"Hauteur max. ventilateur CPU": "138 mm"})
        self.assertEqual(normalized_technical(product).get("max_cpu_cooler_height_mm"), 138.0)

    @diagnostic("NORM-005", "Puissance nominale 350 W", "app.services.normalization.normalized_technical")
    def test_textorm_normalized_wattage(self):
        product = row("Textorm TX350+", "Alimentation PC", {"Puissance et Rendement": "Puissance 350 W"})
        self.assertEqual(normalized_technical(product).get("wattage_w"), 350.0)

    @diagnostic("NORM-006", "Capacité mémoire 16 Go", "app.services.normalization.normalized_technical")
    def test_gskill_capacity(self):
        product = row("G.Skill Aegis 16 Go (2 x 8 Go)", "Mémoire PC", {"Mémoire": "Capacité 16 Go"})
        self.assertEqual(normalized_technical(product).get("capacity_gb"), 16.0)

    @diagnostic("NORM-007", "Capacité SSD 1000 Go", "app.services.normalization.normalized_technical")
    def test_one_tb_capacity_conversion(self):
        product = row("Western Digital SSD WD Green SN3000 1 To", "Disque SSD", {"Capacité": "1 To"})
        self.assertEqual(normalized_technical(product).get("capacity_gb"), 1000.0)

    @diagnostic("NORM-008", "DDR4 reconnue", "app.services.normalization.normalized_technical")
    def test_ddr4_stays_recognized(self):
        product = row("G.Skill Aegis", "Mémoire PC", {"Type de mémoire": "DDR4"})
        self.assertEqual(normalized_technical(product).get("memory_type"), "ddr4")

    @diagnostic("NORM-009", "SATA et NVMe négatif reconnus", "app.services.normalization.normalized_technical")
    def test_sata_negative_nvme_stays_recognized(self):
        product = row("SSD SATA", "Disque SSD", {"Principales caractéristiques": "Interface avec l'ordinateur Serial ATA 6Gb/s", "NVMe": "Non"})
        tech = normalized_technical(product)
        self.assertEqual(tech.get("storage_interface"), "sata")
        self.assertIs(tech.get("nvme"), False)

    @diagnostic("NORM-010", "La correction manuelle reste prioritaire", "app.services.normalization.normalized_technical")
    def test_manual_value_stays_authoritative(self):
        product = row("Carte mère", "Carte mère", {"Support du processeur": "AMD AM4"})
        product["manual_technical_json"] = json.dumps({"socket": "LGA1700"})
        self.assertEqual(normalized_technical(product).get("socket"), "lga1700")

    @diagnostic("NORM-011", "Le repli de puissance existant reste à 350 W", "app.services.compatibility.psu_wattage")
    def test_textorm_power_fallback_is_preserved(self):
        product = row("Textorm TX350+", "Alimentation PC", {"Puissance et Rendement": "Puissance 350 W"})
        self.assertEqual(psu_wattage(product), 350.0)

    @diagnostic("NORM-012", "Hauteur GT120 extraite depuis Dimensions", "app.services.normalization.normalized_technical")
    def test_gt120_height_inside_dimensions_text(self):
        product = row(
            "Fox Spirit Cold Snap GT120",
            "Ventilateur processeur",
            {"Dimensions": "Hauteur (ventilateur inclus) 150 mm"},
        )
        self.assertEqual(normalized_technical(product).get("cooler_height_mm"), 150.0)
