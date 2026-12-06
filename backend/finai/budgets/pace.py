"""Budget pace and early warning, as pure functions over daily spending.

Nothing here touches the database, so the evaluation runs the exact code the app runs.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil, erf, sqrt
from statistics import median
from typing import Literal

from finai.forecasting import PREFERRED, PREFERRED_CATEGORY, Z80, project_month
from finai.forecasting.calendar import month_end

State = Literal["on_track", "watch", "likely_over", "over"]

LIKELY_OVER = 0.80  # chance of ending over the limit that turns a budget "likely over" (5 of 6 months)
WATCH = 0.50  # chance that turns it "watch" (half of the recent months)
AHEAD_OF_PACE = 1.25  # spent this many times the usual share by today also means "watch"
SHAPE_MONTHS = 3
HEADROOM = 0.05  # suggested limits sit 5% above the usual month
HISTORY_DAYS = 200  # six months for the warning; the projection uses the last 120 days
PROJECTION_DAYS = 120
RISK_MONTHS = 6  # past months whose rest-of-month spending sets the chance of going over


@dataclass(frozen=True)
class Assessment:
    state: State
    spent: float
    limit: float
    expected_by_today: float  # where spending usually is by this day, scaled to the limit
    projected: float
    low: float
    high: float
    chance_over: float  # share of recent months whose rest-of-month spending would take this one over
    forecast_chance: float  # the same chance read from the projection's interval, for comparison
    pace_chance: float | None
    model: str


def _months_before(first: date, count: int) -> list[tuple[date, date]]:
    out = []
    end = first - timedelta(days=1)
    for _ in range(count):
        start = end.replace(day=1)
        out.append((start, end))
        end = start - timedelta(days=1)
    return out


def month_shape(daily: Mapping[date, float], month_start: date, months: int = SHAPE_MONTHS) -> list[float]:
    """Share of a month's spending usually done by each day (index 0 is day 1), for 31 days.

    The median over the last `months` complete months with any spending, so a rent paid on
    the 3rd puts most of the month's share on day 3 and paying it is not "ahead of pace".
    With no history the shape is a straight line.
    """
    curves = []
    for start, end in _months_before(month_start, months):
        days = (end - start).days + 1
        values = [daily.get(start + timedelta(days=i), 0.0) for i in range(days)]
        total = sum(values)
        if total <= 0:
            continue
        running, curve = 0.0, []
        for i in range(31):
            running += values[i] if i < days else 0.0
            curve.append(running / total)
        curves.append(curve)
    if not curves:
        return [min(1.0, (i + 1) / 30) for i in range(31)]
    return [median(c[i] for c in curves) for i in range(31)]


def remainder_chance(daily: Mapping[date, float], today: date, spent: float, limit: float,
                     months: int = RISK_MONTHS) -> float | None:
    """Share of the last `months` complete months in which spending after this day of the month
    would have taken `spent` over `limit`. None without any past month.

    Calibrated by construction: a school fee paid in one month out of six adds a one-in-six
    chance, where an averaged forecast would add a sixth of the fee to every month."""
    outcomes = []
    for start, end in _months_before(today.replace(day=1), months):
        if not any(start <= d <= end for d in daily):
            continue
        rest = sum(v for d, v in daily.items() if start <= d <= end and d.day > today.day)
        outcomes.append(spent + rest > limit)
    return sum(outcomes) / len(outcomes) if outcomes else None


def pace_chance(daily: Mapping[date, float], today: date, spent: float, limit: float,
                months: int = RISK_MONTHS) -> float | None:
    """Share of the last `months` complete months whose pace, applied to this month, ends over `limit`.

    For each past month, the share of its total spent by this day of the month; this month's total
    is estimated as spent / that share. Months with nothing spent by this day say nothing and are
    skipped. None without any usable month."""
    outcomes = []
    for start, end in _months_before(today.replace(day=1), months):
        values = {d: v for d, v in daily.items() if start <= d <= end}
        total = sum(values.values())
        if total <= 0:
            continue
        by_now = sum(v for d, v in values.items() if d.day <= today.day)
        if by_now <= 0:
            continue
        outcomes.append(spent * total / by_now > limit)
    return sum(outcomes) / len(outcomes) if outcomes else None


def chance_over(limit: float, projected: float, high: float) -> float:
    """Probability the month ends above `limit`, from the projection's 80% interval (normal)."""
    sigma = (high - projected) / Z80
    if sigma <= 0:
        return 1.0 if projected > limit else 0.0
    z = (projected - limit) / sigma
    return 0.5 * (1 + erf(z / sqrt(2)))


def classify(spent: float, limit: float, expected_by_today: float, chance: float) -> State:
    if spent > limit:
        return "over"
    if chance >= LIKELY_OVER:
        return "likely_over"
    if chance >= WATCH or (expected_by_today > 0 and spent > AHEAD_OF_PACE * expected_by_today and spent >= 0.3 * limit):
        return "watch"
    return "on_track"


def assess(daily: Mapping[date, float], limit: float, today: date, overall: bool = False) -> Assessment:
    """Status of one budget on `today` from the daily spending it covers (up to and including today).

    The projection is the milestone 4 forecaster: the monthly profile for a category, the same
    order of models as the Overview for all spending.
    """
    first = today.replace(day=1)
    start = today - timedelta(days=HISTORY_DAYS)
    history = {d: v for d, v in daily.items() if start <= d <= today}
    recent_start = today - timedelta(days=PROJECTION_DAYS)
    recent = {d: v for d, v in history.items() if d >= recent_start}
    recent.setdefault(recent_start, 0.0)  # a full window, so a quiet category still counts as long history
    p = project_month(recent, today, PREFERRED if overall else PREFERRED_CATEGORY)
    spent = sum(v for d, v in history.items() if d >= first)
    shape = month_shape(history, first)
    days = month_end(today).day
    share = 1.0 if today.day >= days else shape[today.day - 1]
    expected = limit * share
    forecast = chance_over(limit, p.projected_total, p.high)
    past = remainder_chance(history, today, spent, limit)
    pace = pace_chance(history, today, spent, limit)
    chance = forecast if past is None else past
    return Assessment(classify(spent, limit, expected, chance), spent, limit, expected,
                      p.projected_total, p.low, p.high, chance, forecast, pace, p.model)


def suggest_limit(monthly_totals: list[float]) -> int | None:
    """A limit from the last months' totals: their median plus a little headroom, rounded up to a
    sensible step. Without headroom a typical month would sit exactly on the limit and show as "watch"."""
    if not monthly_totals:
        return None
    m = median(monthly_totals)
    if m < 500:
        return None
    m *= 1 + HEADROOM
    step = 100 if m < 2_000 else 500 if m < 10_000 else 1_000 if m < 50_000 else 5_000
    return int(ceil(m / step) * step)


def monthly_totals(daily: Mapping[date, float], month_start: date, months: int = SHAPE_MONTHS) -> list[float]:
    """Totals of the `months` complete months before `month_start`, most recent first."""
    return [sum(v for d, v in daily.items() if s <= d <= e) for s, e in _months_before(month_start, months)]
