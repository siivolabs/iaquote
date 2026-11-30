from __future__ import annotations

import unittest

from app.services.compatibility import check

from .support import diagnostic, row


def item(role: str, designation: str, technical: dict) -> dict:
    return {**row(designation, role, technical), "role": role}


def validate(lines: list[dict]) -> list[dict]:
    return check(lines, lambda value: value["role"])


def rules(issues: list[dict], severity: str | None = None) -> set[str]:
    return {issue["rule"] for issue in issues if severity is None or issue["severity"] == severity}


def compatible_configuration() -> list[dict]:
    return [
        item("cpu", "AMD Ryzen 5 5500", {"socket": "AM4", "tdp_w": 65, "cooler_included": False}),
        item("motherboard", "Carte mère B550", {"socket": "AM4", "memory_type": "DDR4", "memory_form_factor": "DIMM"}),
        item("ram", "Mémoire DDR4", {"memory_type": "DDR4", "memory_form_factor": "DIMM"}),
        item("storage", "SSD NVMe", {"storage_interface": "NVMe", "nvme": True}),
        item("gpu", "Carte graphique", {"length_mm": 240, "power_w": 130, "recommended_psu_w": 500}),
        item("case", "Boîtier", {"max_gpu_length_mm": 320, "max_cpu_cooler_height_mm": 160}),
        item("cooler", "Ventirad AM4", {"supported_sockets": ["AM4"], "cooling_capacity_w": 150, "cooler_height_mm": 155}),
        item("psu", "Alimentation 650 W", {"wattage_w": 650}),
    ]


class CompatibilityDiagnostics(unittest.TestCase):
    @diagnostic("COMP-001", "Configuration compatible sans erreur", "app.services.compatibility.check")
    def test_compatible_configuration(self):
        self.assertFalse(rules(validate(compatible_configuration()), "error"))

    @diagnostic("COMP-002", "Erreur bloquante de socket", "app.services.compatibility.check")
    def test_cpu_socket_mismatch(self):
        lines = [
            item("cpu", "CPU AM5", {"socket": "AM5", "cooler_included": True}),
            item("motherboard", "Carte mère AM4", {"socket": "AM4"}),
        ]
        self.assertIn("cpu_socket", rules(validate(lines), "error"))

    @diagnostic("COMP-003", "Erreur GPU trop long", "app.services.compatibility.check")
    def test_gpu_too_long(self):
        lines = [item("gpu", "GPU 300 mm", {"length_mm": 300}), item("case", "CS-110", {"max_gpu_length_mm": 255})]
        self.assertIn("gpu_length", rules(validate(lines), "error"))

    @diagnostic("COMP-004", "Erreur alimentation insuffisante", "app.services.compatibility.check")
    def test_power_supply_too_small(self):
        lines = [
            item("cpu", "CPU", {"tdp_w": 105, "cooler_included": True}),
            item("gpu", "GPU", {"power_w": 300, "recommended_psu_w": 650}),
            item("psu", "Alimentation 450 W", {"wattage_w": 450}),
        ]
        self.assertIn("psu_power", rules(validate(lines), "error"))

    @diagnostic("COMP-005", "Avertissement si les dimensions sont inconnues", "app.services.compatibility.check")
    def test_missing_gpu_dimension_is_warning_not_success(self):
        lines = [item("gpu", "GPU inconnu", {}), item("case", "Boîtier", {"max_gpu_length_mm": 320})]
        issues = validate(lines)
        self.assertIn("gpu_length", rules(issues, "warning"))
        self.assertNotIn("gpu_length", rules(issues, "error"))

    @diagnostic("COMP-006", "Erreur si le refroidissement CPU requis manque", "app.services.compatibility.check")
    def test_missing_required_cpu_cooler(self):
        lines = [item("cpu", "CPU sans ventirad", {"socket": "AM5", "cooler_included": False})]
        self.assertIn("cpu_cooler_missing", rules(validate(lines), "error"))

    @diagnostic("COMP-007", "Erreur de type DDR", "app.services.compatibility.check")
    def test_memory_generation_mismatch(self):
        lines = [
            item("motherboard", "Carte mère DDR5", {"memory_type": "DDR5", "memory_form_factor": "DIMM"}),
            item("ram", "Mémoire DDR4", {"memory_type": "DDR4", "memory_form_factor": "DIMM"}),
        ]
        self.assertIn("memory_type", rules(validate(lines), "error"))

    @diagnostic("COMP-008", "Erreur si le ventirad dépasse la hauteur du boîtier", "app.services.compatibility.check")
    def test_cpu_cooler_too_tall(self):
        lines = [
            item("cpu", "CPU", {"socket": "AM4", "tdp_w": 65, "cooler_included": False}),
            item("cooler", "Ventirad 155 mm", {"supported_sockets": ["AM4"], "cooling_capacity_w": 150, "cooler_height_mm": 155}),
            item("case", "CS-110", {"max_cpu_cooler_height_mm": 138}),
        ]
        self.assertIn("cooler_height", rules(validate(lines), "error"))

    @diagnostic("COMP-009", "Avertissement si la hauteur du ventirad est inconnue", "app.services.compatibility.check")
    def test_unknown_cpu_cooler_height_is_indeterminate(self):
        lines = [
            item("cpu", "CPU", {"socket": "AM4", "tdp_w": 65, "cooler_included": False}),
            item("cooler", "Ventirad sans hauteur", {"supported_sockets": ["AM4"], "cooling_capacity_w": 150}),
            item("case", "CS-110", {"max_cpu_cooler_height_mm": 138}),
        ]
        self.assertIn("cooler_height", rules(validate(lines), "warning"))

    @diagnostic("COMP-010", "Capacité thermique non publiée sans alerte systématique", "app.services.compatibility.check")
    def test_unknown_cpu_cooler_capacity_is_neutral(self):
        lines = [
            item("cpu", "AMD Ryzen 5 5500", {"socket": "AM4", "tdp_w": 65, "cooler_included": False}),
            item("cooler", "Arctic Freezer 36-S", {"supported_sockets": ["AM4"], "cooler_height_mm": 159}),
            item("case", "Boîtier compatible", {"max_cpu_cooler_height_mm": 165}),
        ]
        issues = validate(lines)
        self.assertNotIn("cooler_capacity", rules(issues))
        self.assertFalse(rules(issues, "error"))
