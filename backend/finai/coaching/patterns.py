"""Behaviour insights: patterns in how one person spends, each told in one sentence with its numbers.

Pure functions over a `History` (daily spending per category plus the days salary arrived), so they
can be tested without a database. `finai.coaching.Coach` builds the history from the user's ledger.

Patterns looked for, each compared with the person's own normal, never with other people:
- payday_week     spending in the seven days from payday against the rest of the month
- weekend         a Saturday or Sunday against a weekday
- weekend_trend   the last four weekends against the four before
- category_rising / category_falling   the last 28 days of a category against its previous 12 weeks
- busiest_day     one weekday that stands out

Only "everyday" spending is used (groceries, dining, transport, shopping...). Rent, bills, fees,
school fees and family transfers fall on fixed dates, so they would make every payday look expensive;
health spending comes when it is needed, and "other" is whatever could not be categorised.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

# Categories paid on fixed dates, in lumps or by need, and the uncategorised rest: left out of behaviour patterns.
FIXED = frozenset({"rent", "utilities", "mobile_internet", "education", "subscriptions", "fees", "family", "charity",
                   "health", "other"})
WEEKEND = (5, 6)  # Saturday and Sunday, the weekend in Pakistan
MIN_DAYS = 28  # less history than this and no pattern is reported
DAYS_A_MONTH = 30.44

# How big a difference must be before it is worth saying.
PAYDAY_RATIO = 1.15
WEEKEND_RATIO = 1.25
TREND_RATIO = 0.25
CATEGORY_RATIO = 0.30
MIN_MONTHLY_EFFECT = 1500.0  # rupees a month; smaller patterns are noise to the user
MAX_RISING, MAX_FALLING = 3, 2  # category patterns shown at most


@dataclass(frozen=True)
class Insight:
    kind: str  # payday_week, weekend, weekend_trend, category_rising, category_falling, busiest_day
    tone: str  # watch (costs money), good (a win), info
    title: str  # a few words: "Payday week"
    detail: str  # one sentence with the numbers
    change_pct: int  # how much higher (+) or lower (-) than the person's normal
    monthly_effect: float  # rupees a month the pattern adds (+) or saves (-); used to rank
    category: str | None = None  # category slug, for category patterns
    figures: dict = field(default_factory=dict)


@dataclass
class History:
    """Daily expense per category from `start` to `end` (the last complete day), and salary days."""

    daily: dict[str, dict[date, float]]
    paydays: list[date]
    start: date
    end: date
    names: dict[str, str] = field(default_factory=dict)
    _everyday: dict[date, float] | None = field(default=None, repr=False)

    @property
    def days(self) -> int:
        return max(0, (self.end - self.start).days + 1)

    def name(self, slug: str) -> str:
        return self.names.get(slug, slug.replace("_", " ").capitalize())

    def everyday(self) -> dict[date, float]:
        """Everyday spending per day, every day from start to end (zero on days with none)."""
        if self._everyday is None:
            out = {d: 0.0 for d in days_between(self.start, self.end)}
            for slug, days in self.daily.items():
                if slug in FIXED:
                    continue
                for d, v in days.items():
                    if d in out:
                        out[d] += v
            self._everyday = out
        return self._everyday

    def total(self, start: date, end: date, slug: str | None = None, everyday_only: bool = False) -> float:
        """Spending between two days (inclusive): one category, everyday spending, or everything."""
        if slug is not None:
            return sum(v for d, v in self.daily.get(slug, {}).items() if start <= d <= end)
        return sum(v for s, days in self.daily.items() if not (everyday_only and s in FIXED)
                   for d, v in days.items() if start <= d <= end)


def days_between(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def rs(value: float) -> str:
    return f"Rs {value:,.0f}"


def pct(ratio: float) -> int:
    return round((ratio - 1) * 100)


def times(ratio: float) -> str:
    """'2.6 times' for big differences, where a percentage like 160% more reads badly."""
    return f"{ratio:.1f}".removesuffix(".0") + " times"


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


# ---- the patterns ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class PaydayEffect:
    after: float  # average everyday spend a day in the seven days from payday
    rest: float  # average a day on the other days until the next payday
    ratio: float
    paydays: int  # how many paydays it is based on
    top_category: str | None  # where most of the extra goes


def payday_effect(h: History) -> PaydayEffect | None:
    """Spending in the week from payday against the rest of the pay cycle, over every complete cycle."""
    every = h.everyday()
    pays = sorted(p for p in h.paydays if h.start <= p and p + timedelta(days=6) <= h.end)
    after_days: list[date] = []
    rest_days: list[date] = []
    for i, p in enumerate(pays):
        nxt = pays[i + 1] if i + 1 < len(pays) else min(h.end + timedelta(days=1), p + timedelta(days=31))
        after_days += [d for d in days_between(p, p + timedelta(days=6)) if d < nxt]
        rest_days += days_between(p + timedelta(days=7), nxt - timedelta(days=1))
    if len(pays) < 2 or len(rest_days) < 14:
        return None
    after, rest = _mean([every[d] for d in after_days]), _mean([every[d] for d in rest_days])
    if rest <= 0:
        return None
    top, top_extra = None, 0.0
    for slug, days in h.daily.items():
        if slug in FIXED:
            continue
        extra = _mean([days.get(d, 0.0) for d in after_days]) - _mean([days.get(d, 0.0) for d in rest_days])
        if extra > top_extra:
            top, top_extra = slug, extra
    return PaydayEffect(after, rest, after / rest, len(pays), top)


def weekend_effect(h: History, weeks: int = 8) -> tuple[float, float] | None:
    """(average weekend day, average weekday) over the last few weeks of everyday spending."""
    every = h.everyday()
    days = [d for d in every if d > h.end - timedelta(days=7 * weeks)]
    weekend = [every[d] for d in days if d.weekday() in WEEKEND]
    weekday = [every[d] for d in days if d.weekday() not in WEEKEND]
    if len(weekend) < 6 or len(weekday) < 15:
        return None
    return _mean(weekend), _mean(weekday)


def weekend_trend(h: History) -> tuple[float, float] | None:
    """(spent a weekend over the last four weekends, the same over the four before)."""
    every = h.everyday()
    last_sunday = h.end - timedelta(days=(h.end.weekday() - 6) % 7)
    weekends = []
    for k in range(8):
        sun = last_sunday - timedelta(days=7 * k)
        sat = sun - timedelta(days=1)
        if sat < h.start:
            return None
        weekends.append(every.get(sat, 0.0) + every.get(sun, 0.0))
    return _mean(weekends[:4]), _mean(weekends[4:])


def category_trends(h: History) -> list[tuple[str, float, float]]:
    """(slug, last 28 days, usual 28 days from the 12 weeks before) for every everyday category."""
    if h.days < 28 + 28:
        return []
    recent_start = h.end - timedelta(days=27)
    before_start = max(h.start, recent_start - timedelta(days=84))
    before_days = (recent_start - before_start).days
    out = []
    for slug in h.daily:
        if slug in FIXED:
            continue
        recent = h.total(recent_start, h.end, slug)
        usual = h.total(before_start, recent_start - timedelta(days=1), slug) * 28 / before_days
        out.append((slug, recent, usual))
    return out


# ---- turning them into sentences ---------------------------------------------------------------------

_DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def find_patterns(h: History) -> list[Insight]:
    """Every pattern worth telling, biggest effect on the month first. Empty with under 28 days of history."""
    if h.days < MIN_DAYS:
        return []
    out: list[Insight] = []

    pay = payday_effect(h)
    if pay and abs(pay.ratio - 1) >= PAYDAY_RATIO - 1:
        effect = (pay.after - pay.rest) * 7
        if abs(effect) >= MIN_MONTHLY_EFFECT:
            more = pay.ratio > 1
            where = f" Most of the extra goes on {h.name(pay.top_category).lower()}." if more and pay.top_category else ""
            out.append(Insight(
                "payday_week", "watch" if more else "good", "Payday week",
                f"You spend {times(pay.ratio) + ' as much' if pay.ratio >= 2 else f'{abs(pct(pay.ratio))}% ' + ('more' if more else 'less')} a day in the week after payday "
                f"({rs(pay.after)} a day, against {rs(pay.rest)} the rest of the month).{where}",
                pct(pay.ratio), effect, pay.top_category if more else None,
                {"after_per_day": round(pay.after), "rest_per_day": round(pay.rest), "paydays": pay.paydays},
            ))

    week = weekend_effect(h)
    if week and week[1] > 0:
        we, wd = week
        ratio = we / wd
        effect = (we - wd) * 2 * 52 / 12
        if abs(ratio - 1) >= WEEKEND_RATIO - 1 and abs(effect) >= MIN_MONTHLY_EFFECT:
            more = ratio > 1
            out.append(Insight(
                "weekend", "watch" if more else "info", "Weekends",
                f"A weekend day costs you {times(ratio) + ' as much as' if ratio >= 2 else f'{abs(pct(ratio))}% ' + ('more' if more else 'less') + ' than'} a weekday "
                f"({rs(we)} against {rs(wd)}, over the last eight weeks).",
                pct(ratio), effect, None, {"weekend_day": round(we), "weekday": round(wd)},
            ))

    trend = weekend_trend(h)
    if trend and trend[1] > 0:
        recent, before = trend
        ratio = recent / before
        effect = (recent - before) * 52 / 12
        if abs(ratio - 1) >= TREND_RATIO and abs(effect) >= MIN_MONTHLY_EFFECT:
            rising = ratio > 1
            out.append(Insight(
                "weekend_trend", "watch" if rising else "good",
                "Weekend spending is rising" if rising else "Weekend spending is falling",
                f"You spent {rs(recent)} a weekend over the last four weekends, " +
                (f"{times(ratio)} the {rs(before)} of the four before." if ratio >= 2 else
                 f"{abs(pct(ratio))}% {'up' if rising else 'down'} from {rs(before)} the four before."),
                pct(ratio), effect, None, {"recent_per_weekend": round(recent), "before_per_weekend": round(before)},
            ))

    cats: list[Insight] = []
    for slug, recent, usual in category_trends(h):
        if usual <= 0:
            continue
        ratio = recent / usual
        effect = (recent - usual) * DAYS_A_MONTH / 28
        if abs(ratio - 1) < CATEGORY_RATIO or abs(effect) < MIN_MONTHLY_EFFECT:
            continue
        rising = ratio > 1
        name = h.name(slug)
        if recent < 1:
            detail = f"{name}: nothing in the last four weeks, against your usual {rs(usual)}."
        elif ratio >= 2:
            detail = f"{name}: {rs(recent)} in the last four weeks, {times(ratio)} your usual {rs(usual)}."
        else:
            detail = (f"{name}: {rs(recent)} in the last four weeks, {abs(pct(ratio))}% "
                      f"{'above' if rising else 'below'} your usual {rs(usual)}.")
        cats.append(Insight(
            "category_rising" if rising else "category_falling", "watch" if rising else "good",
            f"{name} {'up' if rising else 'down'}", detail,
            pct(ratio), effect, slug, {"recent": round(recent), "usual": round(usual)},
        ))
    cats.sort(key=lambda i: -abs(i.monthly_effect))
    out += [i for i in cats if i.kind == "category_rising"][:MAX_RISING]
    out += [i for i in cats if i.kind == "category_falling"][:MAX_FALLING]

    every = h.everyday()
    recent_days = [d for d in every if d > h.end - timedelta(days=56)]
    if len(recent_days) >= 42:
        by_day = {k: _mean([every[d] for d in recent_days if d.weekday() == k]) for k in range(7)}
        overall = _mean([every[d] for d in recent_days])
        k = max(by_day, key=by_day.get)
        effect = (by_day[k] - overall) * 52 / 12
        if k not in WEEKEND and overall > 0 and by_day[k] / overall >= 1.3 and effect >= MIN_MONTHLY_EFFECT:
            out.append(Insight(
                "busiest_day", "info", f"{_DAY_NAMES[k]}s",
                f"{_DAY_NAMES[k]} is your biggest spending day: {rs(by_day[k])} on average, " +
                (f"{times(by_day[k] / overall)} a usual day." if by_day[k] / overall >= 2 else
                 f"{pct(by_day[k] / overall)}% above a usual day."),
                pct(by_day[k] / overall), effect, None, {"day": _DAY_NAMES[k], "average": round(by_day[k])},
            ))

    return sorted(out, key=lambda i: -abs(i.monthly_effect))
