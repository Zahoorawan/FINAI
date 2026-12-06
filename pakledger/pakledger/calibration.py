"""Spending-share targets from HIES 2024-25 and the check against them.

Sources and assumptions are written up in `CALIBRATION.md`. Shares are
percentages of household consumption spending. Each persona tilts the national
shares (a student eats at the canteen more and buys less furniture), and the
tilted shares, renormalised to 100, are what the generator budgets with.
"""

from collections import defaultdict
from decimal import Decimal

# HIES 2024-25 (PBS), national consumption shares by COICOP group, percent.
# `measured` is from the published report; `assumed` splits the remaining 12.6%.
HIES_GROUPS: dict[str, tuple[str, float, str]] = {
    "food": ("Food and non-alcoholic beverages", 36.72, "measured"),
    "housing": ("Housing, water, electricity, gas", 25.72, "measured"),
    "restaurants": ("Restaurants and hotels", 6.63, "measured"),
    "clothing": ("Clothing and footwear", 6.28, "measured"),
    "transport": ("Transport", 6.21, "measured"),
    "health": ("Health", 3.34, "measured, one secondary source"),
    "education": ("Education", 2.48, "measured, one secondary source"),
    "communication": ("Communication", 2.60, "assumed"),
    "furnishings": ("Furnishings and household equipment", 4.00, "assumed"),
    "recreation": ("Recreation and culture", 1.20, "assumed"),
    "misc": ("Miscellaneous goods and services", 4.82, "assumed"),
}

# FinAI category -> HIES group. Only consumption categories are calibrated;
# transfers, charity, cash withdrawals and fees are outside HIES consumption.
GROUP_OF: dict[str, str] = {
    "groceries": "food",
    "rent": "housing",
    "utilities": "housing",
    "dining": "restaurants",
    "clothing": "clothing",
    "transport": "transport",
    "health": "health",
    "education": "education",
    "mobile_internet": "communication",
    "household": "furnishings",
    "entertainment": "recreation",
    "subscriptions": "recreation",
    "personal_care": "misc",
}

TOLERANCE_PP = 3.0  # a group passes when within 3 percentage points of its target


def group_targets(tilt: dict[str, float]) -> dict[str, float]:
    """HIES group shares after a persona's tilt, renormalised to 100."""
    raw = {g: share * tilt.get(g, 1.0) for g, (_, share, _) in HIES_GROUPS.items()}
    total = sum(raw.values())
    return {g: 100 * v / total for g, v in raw.items()}


def measured_groups(events) -> dict[str, float]:
    """Generated consumption shares by HIES group, from debit events (anomalies left out)."""
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for e in events:
        group = GROUP_OF.get(e.category)
        if group and e.direction == "debit" and not e.anomaly:
            totals[group] += e.amount
    total = sum(totals.values()) or Decimal(1)
    return {g: float(100 * totals.get(g, Decimal(0)) / total) for g in HIES_GROUPS}


def compare(events, tilt: dict[str, float]) -> list[tuple[str, float, float, bool]]:
    """(group, target %, generated %, within tolerance) for every HIES group."""
    target, got = group_targets(tilt), measured_groups(events)
    return [(g, target[g], got[g], abs(target[g] - got[g]) <= TOLERANCE_PP) for g in HIES_GROUPS]
