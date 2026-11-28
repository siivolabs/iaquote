from __future__ import annotations

import sqlite3

from app.services.compatibility import check
from app.services.pricing import calculate


def _row(**values):
    defaults = {"designation":"", "category":"", "technical_json":"{}", "technical_manual_json":"{}"}
    defaults.update(values)
    class R(dict):
        def keys(self): return super().keys()
    return R(defaults)


def test_margin_formulas_and_unknown_cost():
    result = calculate([{"line_total_ttc":120,"vat_rate":20,"line_purchase_ht":70,"included_by_pack":None}])
    assert result["revenue_ht"] == 100
    assert result["gross_margin_ht"] == 30
    assert result["markup_rate"] == 30
    assert result["margin_rate"] == 42.86
    unknown = calculate([{"line_total_ttc":50,"vat_rate":20,"line_purchase_ht":None,"included_by_pack":None}])
    assert unknown["gross_margin_ht"] is None


def test_critical_socket_mismatch_blocks():
    rows = [
      _row(designation="Processeur X", category="Processeur", technical_json='{"socket":"AM5"}'),
      _row(designation="Carte mère Y", category="Carte mère", technical_json='{"socket":"LGA1700"}'),
    ]
    result = check(rows)
    assert result["status"] == "blocked"
    assert any(x["rule"] == "cpu_socket" for x in result["results"])
