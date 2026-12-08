"""The seven habit numbers a money personality is built from.

They are worked out the same way for the synthetic training users and for a real user, from the
coaching `History` (expense per category per day, and paydays), income per month, and the amounts
of everyday purchases. A number that
cannot be worked out (no income recorded, fewer than two paydays) is None, and the model then
matches on the numbers it has.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from statistics import median

from finai.coaching.patterns import FIXED, WEEKEND, History, payday_effect

# Eating out, shopping and fun: the spending people choose most freely.
TREATS = frozenset({"dining", "entertainment", "clothing"})
MIN_DAYS = 56  # about two months; less and the habits are mostly noise
BIG = 3.0  # a purchase this many times the user's median everyday purchase counts as a big one
MIN_PURCHASES = 20  # fewer everyday purchases and the big-purchase share is left out

FEATURES = ("savings_rate", "overspend_months", "fixed_share", "treats_share", "weekend_lift", "payday_lift",
            "big_purchases")


@dataclass(frozen=True)
class Habits:
    savings_rate: float | None  # share of income not spent; negative when spending is more than income
    overspend_months: float | None  # share of complete months with spending above income
    fixed_share: float  # share of spending on rent, bills, fees, family and other fixed costs
    treats_share: float  # share of spending on eating out, shopping and entertainment
    weekend_lift: float  # log of (average weekend day / average weekday), everyday spending
    payday_lift: float | None  # log of (average day in the week from payday / the rest of the pay cycle)
    big_purchases: float | None  # share of everyday spending made in purchases over BIG times the usual one
    months: int  # complete months the money numbers are based on
    days: int  # days of history

    def vector(self) -> list[float | None]:
        return [getattr(self, f) for f in FEATURES]

    def as_dict(self) -> dict:
        return asdict(self)


def complete_months(start: date, end: date) -> list[tuple[int, int]]:
    """Calendar months that lie wholly between start and end."""
    out = []
    y, m = start.year, start.month
    if start.day != 1:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    while True:
        last = (date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)) - timedelta(days=1)
        if last > end:
            return out
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def habits(h: History, income: dict[tuple[int, int], float], purchases: list[tuple[date, float]]) -> Habits | None:
    """The habit numbers over the history, or None with too little of it.

    `purchases` are single everyday purchases (date, amount; expense categories outside FIXED) in the
    same period. Two things use them:
    - Big purchases are counted per purchase, not per day, which keeps the number fair to people who
      buy rarely: a student with few, small purchases is not "bursty" just for having quiet days.
    - The weekend and payday comparisons cap each purchase at BIG times the usual one, so a single
      laptop or wedding outfit does not decide when someone "spends most". On PakLedger this lifts
      their agreement with the planted habit from about 0.64 to about 0.9 (docs/results/personality.md).
    """
    if h.days < MIN_DAYS:
        return None
    total = h.total(h.start, h.end)
    if total <= 0:
        return None

    fixed = sum(v for s, days in h.daily.items() if s in FIXED for v in days.values())
    treats = sum(v for s, days in h.daily.items() if s in TREATS for v in days.values())

    months = complete_months(h.start, h.end)
    savings = overspend = None
    if months and sum(income.get(m, 0.0) for m in months) > 0:
        spent = {m: h.total(date(*m, 1), _month_end(*m)) for m in months}
        earned = sum(income.get(m, 0.0) for m in months)
        savings = max(-1.0, min(1.0, 1 - sum(spent.values()) / earned))
        overspend = sum(1 for m in months if spent[m] > income.get(m, 0.0)) / len(months)

    amounts = [a for _, a in purchases if a > 0]
    usual = median(amounts) if amounts else 0.0
    if amounts:
        capped: dict[date, float] = {}
        for d, a in purchases:
            if h.start <= d <= h.end and a > 0:
                capped[d] = capped.get(d, 0.0) + min(a, BIG * usual)
        steady = History({"everyday": capped}, h.paydays, h.start, h.end)
    else:
        steady = h
    every = steady.everyday()
    weekend = [v for d, v in every.items() if d.weekday() in WEEKEND]
    weekday = [v for d, v in every.items() if d.weekday() not in WEEKEND]
    weekend_lift = _log_ratio(_mean(weekend), _mean(weekday))

    effect = payday_effect(steady)
    payday_lift = math.log(effect.ratio) if effect and effect.ratio > 0 else None

    big = None
    if len(amounts) >= MIN_PURCHASES:
        big = sum(a for a in amounts if a > BIG * usual) / sum(amounts)

    return Habits(savings, overspend, fixed / total, treats / total, weekend_lift, payday_lift, big,
                  len(months), h.days)


def _month_end(y: int, m: int) -> date:
    return (date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)) - timedelta(days=1)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _log_ratio(a: float, b: float) -> float:
    if a <= 0 or b <= 0:
        return 0.0
    return math.log(a / b)
