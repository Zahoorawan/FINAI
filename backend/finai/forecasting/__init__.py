"""Spending forecasts (report section 4.4.3).

One entry point, `project_month`, takes a user's daily spending and says where the
month will end: spent so far, a projected month-end total with an 80% interval,
and the day-by-day path. `project_categories` does the same per category.

The model is the first of `PREFERRED` that can run here, chosen from the rolling-origin
backtest in `docs/results/forecasting.md` (ADR 0007). Without numpy, statsmodels or
LightGBM the baselines still work, so the app always has a projection.
"""

from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from math import sqrt
from statistics import pstdev

from finai.forecasting.calendar import month_end
from finai.forecasting.models import (
    BASELINES,
    Boosted,
    MonthlyProfile,
    MovingAverage,
    Naive,
    Sarima,
    SeasonalNaive,
    candidates,
    days_between,
)

# Best first, by the backtest. Each falls back to the next when its library is missing
# or there is too little history.
PREFERRED = ("Monthly profile (3 months)", "Moving average (28 days)")
PREFERRED_CATEGORY = ("Monthly profile (3 months)", "Moving average (28 days)")
MIN_HISTORY_ML = 84  # days of history before a trained model is trusted
Z80 = 1.2816


@dataclass
class DayForecast:
    day: date
    actual: float | None
    forecast: float | None


@dataclass
class MonthProjection:
    year: int
    month: int
    spent_so_far: float
    projected_total: float
    low: float
    high: float
    model: str
    days: list[DayForecast] = field(default_factory=list)


def _model(name: str):
    for make in BASELINES:  # the baselines need no imports, so check them first
        if make.name == name:
            return make()
    for m in candidates():
        if m.name == name:
            return m
    return None


def choose(history_days: int, preferred: tuple[str, ...] = PREFERRED):
    for name in preferred:
        model = _model(name)
        if model is None:
            continue
        if isinstance(model, (Sarima, Boosted, MonthlyProfile)) and history_days < MIN_HISTORY_ML:
            continue
        return model
    return MovingAverage() if history_days >= 7 else Naive()


def _series(daily: Mapping[date, float], end: date) -> tuple[list[date], list[float]]:
    if not daily:
        return [], []
    start = min(daily)
    dates = days_between(start, end) if start <= end else []
    return dates, [float(daily.get(d, 0.0)) for d in dates]


def _spread(model_factory, dates: list[date], y: list[float]) -> float:
    """Daily error size: refit without the last 28 days and compare with what happened."""
    if len(y) < 56:
        return pstdev(y) if len(y) > 1 else 0.0
    model = model_factory().fit(dates[:-28], y[:-28])
    errors = [a - f for a, f in zip(y[-28:], model.predict(dates[-28:]), strict=True)]
    return pstdev(errors)


_CACHE: "OrderedDict[tuple, MonthProjection]" = OrderedDict()
_CACHE_SIZE = 256


def project_month(daily: Mapping[date, float], today: date, preferred: tuple[str, ...] = PREFERRED) -> MonthProjection:
    """Where this month's spending ends, from the days up to and including `today`.

    Answers are cached on the exact history, so a trained model is fitted once per change
    to the ledger rather than on every page load."""
    key = (today, preferred, tuple(sorted((d, round(float(v), 2)) for d, v in daily.items() if d <= today)))
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    result = _project(daily, today, preferred)
    _CACHE[key] = result
    if len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return result


def _project(daily: Mapping[date, float], today: date, preferred: tuple[str, ...]) -> MonthProjection:
    first, last = today.replace(day=1), month_end(today)
    dates, y = _series(daily, today)
    model = choose(len(y), preferred)
    future = days_between(today + timedelta(days=1), last)
    so_far = sum(v for d, v in zip(dates, y, strict=True) if d >= first)

    if y and future:
        model.fit(dates, y)
        path = model.predict(future)
        sigma = _spread(type(model) if not isinstance(model, Boosted) else (lambda: Boosted(model.library)), dates, y)
    else:
        path, sigma = [0.0 for _ in future], 0.0
    rest = sum(path)
    band = Z80 * sigma * sqrt(len(future))
    days = [DayForecast(d, daily.get(d, 0.0), None) for d in days_between(first, today)]
    days += [DayForecast(d, None, v) for d, v in zip(future, path, strict=True)]
    return MonthProjection(
        year=today.year,
        month=today.month,
        spent_so_far=so_far,
        projected_total=so_far + rest,
        low=so_far + max(0.0, rest - band),
        high=so_far + rest + band,
        model=model.name,
        days=days,
    )


def project_categories(by_category: Mapping[str, Mapping[date, float]], today: date) -> dict[str, MonthProjection]:
    """Month-end projection per category, with the model the backtest picked for categories."""
    return {slug: project_month(daily, today, PREFERRED_CATEGORY) for slug, daily in by_category.items()}


__all__ = [
    "PREFERRED",
    "DayForecast",
    "MonthProjection",
    "Boosted",
    "MonthlyProfile",
    "MovingAverage",
    "Naive",
    "Sarima",
    "SeasonalNaive",
    "candidates",
    "project_categories",
    "project_month",
]
