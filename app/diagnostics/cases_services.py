from __future__ import annotations

import unittest

from app.services.pricing import calculate
from app.services.proposals import (
    _apply_required_services,
    _request_profile,
    _role,
    decode_service_options,
    encode_service_options,
    normalize_service_options,
)

from .support import diagnostic, row


class ServiceDiagnostics(unittest.TestCase):
    @diagnostic("SERV-001", "Les quatre choix sont normalisés explicitement", "app.services.proposals.normalize_service_options")
    def test_service_options_are_explicit(self):
        options = normalize_service_options({"assembly": True, "os_install": True})
        self.assertEqual(options, {"assembly": True, "bios_update": False, "os_install": True, "os_license": False})

    @diagnostic("SERV-002", "Encodage et décodage sans perte", "app.services.proposals.encode_service_options")
    def test_service_marker_round_trip(self):
        options = {"assembly": True, "bios_update": False, "os_install": True, "os_license": False}
        encoded = encode_service_options("AMD ; silencieux", options)
        clean, decoded = decode_service_options(encoded)
        self.assertEqual(clean, "AMD ; silencieux")
        self.assertEqual(decoded, options)

    @diagnostic("SERV-003", "Référence 106002 = montage", "app.services.proposals._role")
    def test_known_assembly_reference(self):
        self.assertEqual(_role({"code": "106002", "designation": "Libellé libre", "category": "Prestation"}), "assembly")

    @diagnostic("SERV-004", "Référence S1960012 = mise à jour BIOS", "app.services.proposals._role")
    def test_known_bios_reference(self):
        self.assertEqual(_role({"code": "S1960012", "designation": "Mise à jour du BIOS / UEFI", "category": "Prestation"}), "bios_update")

    @diagnostic("SERV-005", "Référence C03E0001 = installation système", "app.services.proposals._role")
    def test_known_install_reference(self):
        self.assertEqual(_role({"code": "C03E0001", "designation": "Installation système", "category": "Prestation"}), "os_install")

    @diagnostic("SERV-006", "Seules les prestations cochées sont injectées", "app.services.proposals._apply_required_services")
    def test_only_checked_services_are_injected(self):
        hardware = {**row("PC", "Boîtier", {}), "code": "CASE", "stock_shop": 1, "article_type": "hardware"}
        assembly = {**row("Montage", "Prestation", {}), "code": "106002", "article_type": "service"}
        bios = {**row("Mise à jour BIOS", "Prestation", {}), "code": "S1960012", "article_type": "service"}
        install = {**row("Installation système", "Prestation", {}), "code": "C03E0001", "article_type": "service"}
        options = {"assembly": True, "bios_update": False, "os_install": True, "os_license": False}
        profile = _request_profile("PC monté", "", service_options=options)
        selection = {"lines": [{"code": "CASE", "quantity": 1}, {"code": "S1960012", "quantity": 1}]}
        result = _apply_required_services(selection, [hardware, assembly, bios, install], profile)
        self.assertEqual({line["code"] for line in result["lines"]}, {"CASE", "106002", "C03E0001"})

    @diagnostic("SERV-007", "Une prestation sans coût d'achat garde un calcul complet", "app.services.pricing.calculate")
    def test_service_cost_defaults_to_zero(self):
        finance = calculate([{"sale_price_ttc": 79, "purchase_price_ht": None, "quantity": 1, "article_type": "service"}])
        self.assertEqual(finance["purchase_total_ht"], 0.0)
        self.assertIsNotNone(finance["gross_margin_ht"])
