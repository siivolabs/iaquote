from __future__ import annotations


def calculate(lines: list[dict]) -> dict:
    total_ttc = sum(float(line.get("sale_price_ttc") or line.get("price") or 0) * float(line.get("quantity") or 1) for line in lines)
    revenue_ht = total_ttc / 1.2
    costs: list[float] = []
    unknown = False
    for line in lines:
        cost = line.get("purchase_price_ht")
        if cost is None and line.get("article_type") == "service":
            cost = 0.0
        if cost is None:
            unknown = True
        else:
            costs.append(float(cost) * float(line.get("quantity") or 1))
    purchase_total = None if unknown else sum(costs)
    gross = None if purchase_total is None else revenue_ht - purchase_total
    markup = None if gross is None or purchase_total == 0 else gross / purchase_total * 100
    margin = None if gross is None or revenue_ht == 0 else gross / revenue_ht * 100
    return {
        "total_ttc": round(total_ttc, 2), "revenue_ht": round(revenue_ht, 2),
        "purchase_total_ht": None if purchase_total is None else round(purchase_total, 2),
        "gross_margin_ht": None if gross is None else round(gross, 2),
        "markup_rate": None if markup is None else round(markup, 2),
        "margin_rate": None if margin is None else round(margin, 2),
    }
