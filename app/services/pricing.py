from __future__ import annotations

from typing import Iterable


def calculate(lines: Iterable[dict]) -> dict:
    total_ttc = sum(float(line["line_total_ttc"]) for line in lines if not line.get("included_by_pack"))
    revenue_ht = sum(float(line["line_total_ttc"]) / (1 + float(line.get("vat_rate", 20)) / 100) for line in lines if not line.get("included_by_pack"))
    costs = [line.get("line_purchase_ht") for line in lines if not line.get("included_by_pack")]
    known_costs = all(cost is not None for cost in costs)
    purchase = sum(float(cost) for cost in costs if cost is not None) if known_costs else None
    gross = revenue_ht - purchase if purchase is not None else None
    markup = (gross / revenue_ht * 100) if gross is not None and revenue_ht else None
    margin = (gross / purchase * 100) if gross is not None and purchase else None
    return {
        "total_ttc": round(total_ttc, 2),
        "revenue_ht": round(revenue_ht, 2),
        "purchase_total_ht": round(purchase, 2) if purchase is not None else None,
        "gross_margin_ht": round(gross, 2) if gross is not None else None,
        "markup_rate": round(markup, 2) if markup is not None else None,
        "margin_rate": round(margin, 2) if margin is not None else None,
        "cost_complete": known_costs,
    }
