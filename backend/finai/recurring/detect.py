import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import median
from typing import Any

from finai.categorisation.normalise import merchant_key

# interval name -> (period in days, tolerance in days, fewest payments to call it recurring)
INTERVALS = {
    "weekly": (7, 1, 4),
    "monthly": (30, 4, 3),
    "yearly": (365, 15, 2),
}
AMOUNT_TOLERANCE = 0.25  # payments within 25% of each other can be one series (a price rise stays in it)
PRICE_STEP = 0.03  # a lasting change of more than 3% is a price change
REGULAR_SHARE = 0.75  # share of gaps that must match the interval
# Two payments a year apart are only a yearly series for kinds of spending that renew yearly,
# at the same price; otherwise a shop visited twice would count.
YEARLY_CATEGORIES = {"subscriptions", "education", "fees", "mobile_internet", "household", "health"}
VARIABLE_BILL_SPREAD = 1.3  # bills whose largest payment is 30% above the smallest vary with usage


@dataclass
class Payment:
    day: date
    amount: float
    key: str
    label: str
    direction: str = "debit"
    category: str | None = None
    channel: str = "other"
    ref: Any = None  # the caller's id for the transaction


@dataclass
class PriceChange:
    day: date
    old: float
    new: float


@dataclass
class Series:
    key: str
    label: str
    direction: str
    category: str | None
    interval: str
    payments: list[Payment]
    expected_amount: float
    amount_varies: bool
    next_due: date
    price_changes: list[PriceChange] = field(default_factory=list)

    @property
    def last(self) -> Payment:
        return self.payments[-1]

    @property
    def recent_price_change(self) -> PriceChange | None:
        """A price change at one of the last two payments, for the 'price changed' badge."""
        if not self.price_changes or len(self.payments) < 2:
            return None
        change = self.price_changes[-1]
        return change if change.day >= self.payments[-2].day else None

    @property
    def monthly_amount(self) -> float:
        per_month = {"weekly": 52 / 12, "monthly": 1.0, "yearly": 1 / 12}[self.interval]
        return self.expected_amount * per_month


NOT_BILLS = frozenset({"transfer_own", "cash"})  # moving your own money is not a bill
_PREFIXES = re.compile(
    r"^(?:salary credit|pos purchase|ibft (?:to|from)|raast p2p (?:to|from)|raast (?:to|from)|money sent to|"
    r"received from|bill payment|online payment|payment to|transfer to|transfer from)\s+",
    re.IGNORECASE,
)


def tidy_label(raw: str) -> str:
    """'RAAST P2P TO MALIK RIAZ' -> 'Malik Riaz': the payee without the bank's wording."""
    text = _PREFIXES.sub("", raw.strip()).strip(" *-")
    return text.title() if text.isupper() or text.islower() else text or raw


def series_key(merchant_name: str | None, merchant_raw: str | None) -> str:
    """Payments with the same key can belong to one series: the known merchant, else the cleaned text."""
    return merchant_key(merchant_name or merchant_raw) or (merchant_raw or "").lower()[:80]


def detect(payments: list[Payment], today: date | None = None) -> list[Series]:
    """Every recurring series in the payments that is still running on `today`."""
    today = today or max((p.day for p in payments), default=date.today())
    groups: dict[tuple[str, str], list[Payment]] = defaultdict(list)
    for p in payments:
        if p.key:
            groups[(p.key, p.direction)].append(p)
    found: list[Series] = []
    for items in groups.values():
        items.sort(key=lambda p: p.day)
        billed = any(p.channel == "bill" or p.category == "utilities" for p in items)
        variable = billed and max(p.amount for p in items) > VARIABLE_BILL_SPREAD * min(p.amount for p in items)
        for cluster in ([items] if variable else _by_amount(items)):
            series = _series(cluster, variable, today)
            if series:
                found.append(series)
    return sorted(found, key=lambda s: s.next_due)


def _by_amount(items: list[Payment]) -> list[list[Payment]]:
    clusters: list[list[Payment]] = []
    for p in sorted(items, key=lambda p: p.amount):
        if clusters and p.amount <= median(x.amount for x in clusters[-1]) * (1 + AMOUNT_TOLERANCE):
            clusters[-1].append(p)
        else:
            clusters.append([p])
    return [sorted(c, key=lambda p: p.day) for c in clusters]


def _interval(days: list[date]) -> str | None:
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    if not gaps:
        return None
    for name, (period, tolerance, fewest) in INTERVALS.items():
        if len(days) < fewest:
            continue
        regular = sum(1 for g in gaps if abs(g - period) <= tolerance) / len(gaps)
        if regular >= REGULAR_SHARE and abs(median(gaps) - period) <= tolerance:
            return name
    return None


def _series(cluster: list[Payment], variable: bool, today: date) -> Series | None:
    # one payment per day at most: a second same-day charge is a duplicate, not a new period
    by_day: dict[date, Payment] = {}
    for p in cluster:
        by_day.setdefault(p.day, p)
    cluster = list(by_day.values())
    interval = _interval([p.day for p in cluster])
    if interval is None:
        return None
    period, tolerance, _ = INTERVALS[interval]
    last = cluster[-1]
    if interval == "yearly":
        same_price = max(p.amount for p in cluster) <= 1.02 * min(p.amount for p in cluster)
        if not same_price or not (last.channel == "bill" or last.category in YEARLY_CATEGORIES):
            return None
    if (today - last.day).days > 2 * period + tolerance:
        return None  # stopped
    amounts = [p.amount for p in cluster]
    changes = [] if variable else _price_changes(cluster)
    recent = amounts[-3:] if not changes else [p.amount for p in cluster if p.day >= changes[-1].day][-3:]
    spread = (max(amounts[-6:]) - min(amounts[-6:])) / (median(amounts[-6:]) or 1)
    return Series(
        key=last.key,
        label=last.label,
        direction=last.direction,
        category=last.category,
        interval=interval,
        payments=cluster,
        expected_amount=round(median(recent), 2),
        amount_varies=variable or (spread > 0.1 and not changes),
        next_due=_next_due(cluster, interval),
        price_changes=changes,
    )


def _price_changes(cluster: list[Payment]) -> list[PriceChange]:
    """Steps where the amount moves by more than 3% and the next payment keeps the new amount."""
    out = []
    for i in range(1, len(cluster)):
        old, new = cluster[i - 1].amount, cluster[i].amount
        steady_before = i < 2 or abs(cluster[i - 2].amount - old) <= old * PRICE_STEP
        lasts = i == len(cluster) - 1 or abs(cluster[i + 1].amount - new) <= new * PRICE_STEP
        if abs(new - old) > old * PRICE_STEP and steady_before and lasts:
            out.append(PriceChange(cluster[i].day, old, new))
    return out


def _next_due(cluster: list[Payment], interval: str) -> date:
    last = cluster[-1].day
    if interval == "weekly":
        return last + timedelta(days=7)
    if interval == "yearly":
        try:
            return last.replace(year=last.year + 1)
        except ValueError:
            return last + timedelta(days=365)
    day = round(median(p.day.day for p in cluster[-6:]))
    year, month = (last.year + 1, 1) if last.month == 12 else (last.year, last.month + 1)
    for d in (day, 30, 29, 28):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    return last + timedelta(days=30)
