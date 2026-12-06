import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time
from statistics import median
from typing import Any, Literal

Method = Literal["zscore", "rules", "forest", "combined"]

SKIP_CATEGORIES = frozenset({"transfer_own"})  # moving money between your own accounts is never suspicious
CONTAMINATION = 0.005  # share of payments the forest may call unusual
FOREST_MIN_ITEMS = 60


@dataclass
class Item:
    ref: Any
    day: date
    at: time | None
    amount: float
    key: str  # merchant key, as for recurring payments
    label: str
    category: str
    account: str = ""
    direction: str = "debit"


@dataclass
class Flag:
    ref: Any
    score: float
    reason: str  # duplicate, large_for_merchant, new_merchant, large_for_category, odd_hour
    detail: str  # plain words for the app


@dataclass
class _Feat:
    z_category: float
    z_merchant: float
    times_usual: float
    odd_hour: bool
    new_merchant: bool
    duplicate: bool


def _robust_z(value: float, values: list[float]) -> float:
    if len(values) < 5:
        return 0.0
    m = median(values)
    mad = median(abs(v - m) for v in values) or 0.25
    return (value - m) / (1.4826 * mad)


def features(items: list[Item]) -> list[_Feat]:
    """Per-payment features, each computed from the payments before it (and the category as a whole)."""
    logs_by_category: dict[str, list[float]] = defaultdict(list)
    for it in items:
        logs_by_category[it.category].append(math.log1p(it.amount))
    every = [math.log1p(it.amount) for it in items]
    first_day = min((it.day for it in items), default=date.today())

    seen: dict[str, list[float]] = defaultdict(list)
    recent: dict[tuple[str, str, float], list[date]] = defaultdict(list)
    out = []
    for it in sorted(items, key=lambda i: (i.day, i.at or time(12))):
        value = math.log1p(it.amount)
        pool = logs_by_category[it.category] if len(logs_by_category[it.category]) >= 8 else every
        past = seen[it.key]
        z_merchant = _robust_z(value, [math.log1p(a) for a in past]) if len(past) >= 4 else 0.0
        times_usual = it.amount / median(past) if len(past) >= 4 and median(past) else 1.0
        settled = (it.day - first_day).days >= 60  # early on, every merchant is new
        dup_key = (it.account, it.key, round(it.amount, 2))
        duplicate = any((it.day - d).days <= 1 for d in recent[dup_key])
        out.append((it, _Feat(
            z_category=_robust_z(value, pool),
            z_merchant=z_merchant,
            times_usual=times_usual,
            odd_hour=it.at is not None and it.at.hour < 6,
            new_merchant=settled and not past,
            duplicate=duplicate,
        )))
        past.append(it.amount)
        recent[dup_key].append(it.day)
    order = {id(it): f for it, f in out}
    return [order[id(it)] for it in items]


def _hhmm(t: time | None) -> str:
    return t.strftime("%H:%M") if t else ""


# Categories whose amounts swing by design (seasonal bills) or come in a few large fixed payments.
_STEADY_EXEMPT = {"utilities", "rent", "education", "family", "charity"}
MIN_AMOUNT = 500.0  # below this a payment is not worth an alert


def _rule(it: Item, f: _Feat) -> Flag | None:
    if it.amount < MIN_AMOUNT:
        return None
    if f.duplicate:
        return Flag(it.ref, 1.0, "duplicate", f"Charged twice: the same amount at {it.label} within a day")
    if f.new_merchant and f.odd_hour:
        return Flag(it.ref, 0.9, "new_merchant", f"First payment to {it.label}, at {_hhmm(it.at)} at night")
    if it.category in _STEADY_EXEMPT:
        return None
    if f.z_merchant > 2.5 and f.times_usual >= 4 and it.amount >= 1_000:
        return Flag(it.ref, 0.85, "large_for_merchant", f"{f.times_usual:.0f} times what you usually pay at {it.label}")
    if f.z_category > 3.5 and it.amount >= 2_000:
        first = "Large first payment to " + it.label if f.new_merchant else None
        return Flag(it.ref, 0.8, "large_for_category",
                    first or f"Much larger than your usual {it.category.replace('_', ' ')} spending")
    return None


def _explain(it: Item, f: _Feat, score: float) -> Flag:
    if f.new_merchant and f.odd_hour:
        return Flag(it.ref, score, "new_merchant", f"First payment to {it.label}, at {_hhmm(it.at)} at night")
    if f.z_merchant > 3:
        return Flag(it.ref, score, "large_for_merchant", f"{f.times_usual:.0f} times what you usually pay at {it.label}")
    if f.z_category > 3:
        return Flag(it.ref, score, "large_for_category", f"Much larger than your usual {it.category.replace('_', ' ')} spending")
    if f.odd_hour:
        return Flag(it.ref, score, "odd_hour", f"Paid at {_hhmm(it.at)}, when you rarely spend")
    return Flag(it.ref, score, "new_merchant" if f.new_merchant else "large_for_category",
                f"Unusual payment to {it.label}")


def _forest(items: list[Item], feats: list[_Feat]) -> dict[int, float]:
    """Isolation Forest anomaly scores (0..1, higher is stranger) for the flagged share of payments."""
    import numpy as np
    from sklearn.ensemble import IsolationForest

    X = np.asarray([[abs(f.z_category), max(0.0, f.z_merchant), math.log(max(f.times_usual, 0.01)),
                     float(f.odd_hour), float(f.new_merchant), float(f.duplicate), math.log1p(it.amount)]
                    for it, f in zip(items, feats, strict=True)])
    forest = IsolationForest(n_estimators=200, contamination=CONTAMINATION, random_state=13).fit(X)
    labels = forest.predict(X)
    raw = -forest.score_samples(X)
    low, high = float(raw.min()), float(raw.max())
    return {i: (float(raw[i]) - low) / ((high - low) or 1.0) for i in range(len(items)) if labels[i] == -1}


def find_anomalies(items: list[Item], method: Method = "combined") -> list[Flag]:
    """Unusual debits among `items`. `method` picks the detector; the app uses `combined`."""
    debits = [it for it in items if it.direction == "debit" and it.category not in SKIP_CATEGORIES]
    feats = features(debits)
    flags: dict[int, Flag] = {}
    if method == "zscore":
        for i, (it, f) in enumerate(zip(debits, feats, strict=True)):
            if abs(f.z_category) > 3:
                flags[i] = Flag(it.ref, min(1.0, abs(f.z_category) / 10), "large_for_category",
                                f"Much larger than your usual {it.category.replace('_', ' ')} spending")
        return list(flags.values())
    if method in ("rules", "combined"):
        for i, (it, f) in enumerate(zip(debits, feats, strict=True)):
            rule = _rule(it, f)
            if rule:
                flags[i] = rule
    if method in ("forest", "combined") and len(debits) >= FOREST_MIN_ITEMS:
        try:
            scores = _forest(debits, feats)
        except ImportError:  # scikit-learn missing: rules only
            scores = {}
        for i, score in scores.items():
            f = feats[i]
            # the forest alone also finds big-but-normal payments (rent, fees); keep the ones with a story
            if method == "combined" and (debits[i].amount < MIN_AMOUNT or debits[i].category in _STEADY_EXEMPT
                                         or not (f.new_merchant or f.z_merchant > 3 or f.z_category > 3)):
                continue
            flags.setdefault(i, _explain(debits[i], f, round(score, 3)))
    return [flags[i] for i in sorted(flags)]

