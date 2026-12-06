"""How early, and how often wrongly, the budget warning fires on PakLedger.

For every persona and seed, every month of 2025 and every category the app would suggest
a budget for, the limit is the app's own suggestion from the three months before (median
plus 5%, rounded). The budget is then assessed on every day of the month with the data up
to that day, exactly as the app does. Truth is whether the month ended over the limit and
on which day spending first passed it.

- Caught early: an overspent month with a "likely over" warning before the day the limit
  was passed. Lead time is the days between the first such warning and that day.
- False alarm: a month with a "likely over" warning that ended within the limit.

Two baselines: a straight-line pace (spent so far / day x days in month > limit), and no
forecast at all (the user only learns when the limit is passed: lead time 0).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from pakledger.generator import Generator
from pakledger.personas import PERSONAS

from finai.budgets.pace import LIKELY_OVER, assess, monthly_totals, suggest_limit
from finai.forecasting.calendar import month_end
from finai.reference_data import CATEGORIES

EXPENSE = {slug for slug, _, kind, _ in CATEGORIES if kind == "expense"}
SEEDS = (1, 2)
START, END = date(2024, 5, 1), date(2025, 12, 31)
MONTHS = [date(2025, m, 1) for m in range(1, 13)]
NEAR = 0.9  # a warned month that ends at 90% of the limit or more is a near miss, not a clear false alarm
THRESHOLDS = (0.5, 0.65, 0.8, 1.0)  # 3, 4, 5 and 6 of the last six months


@dataclass
class Month:
    persona: str
    category: str
    month: date
    limit: float
    total: float
    crossed_on: int | None  # day of month spending first passed the limit
    chance: list[float] = field(default_factory=list)  # per day: the app's chance (past months' remainders)
    forecast_chance: list[float] = field(default_factory=list)  # per day: from the forecast interval
    pace_chance: list[float] = field(default_factory=list)
    spent: list[float] = field(default_factory=list)
    linear: list[float] = field(default_factory=list)  # straight-line month-end projection per day
    expected: list[float] = field(default_factory=list)  # where spending usually is by each day

    @property
    def over(self) -> bool:
        return self.total > self.limit


def _daily(persona: str, seed: int) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    for e in Generator(PERSONAS[persona], seed).generate(START, END):
        if e.direction == "debit" and e.category in EXPENSE:
            out[e.category][e.txn_date] += float(e.amount)
    return out


def run(log=print) -> list[Month]:
    cases = []
    for persona in PERSONAS:
        for seed in SEEDS:
            log(f"Budgets: {persona}, seed {seed}")
            for category, daily in _daily(persona, seed).items():
                for first in MONTHS:
                    limit = suggest_limit(monthly_totals(daily, first))
                    if not limit:
                        continue
                    last = month_end(first)
                    running, crossed = 0.0, None
                    days = (last - first).days + 1
                    case = Month(f"{persona}/{seed}", category, first, float(limit), 0.0, None)
                    for i in range(days):
                        today = first + timedelta(days=i)
                        running += daily.get(today, 0.0)
                        if crossed is None and running > limit:
                            crossed = today.day
                        a = assess(daily, float(limit), today)
                        case.chance.append(a.chance_over)
                        case.forecast_chance.append(a.forecast_chance)
                        case.pace_chance.append(a.pace_chance or 0.0)
                        case.spent.append(a.spent)
                        case.expected.append(a.expected_by_today)
                        case.linear.append(a.spent / today.day * days)
                    case.total, case.crossed_on = running, crossed
                    cases.append(case)
    return cases


def _first(flags: list[bool]) -> int | None:
    return next((i + 1 for i, f in enumerate(flags) if f), None)


def score(cases: list[Month], warn) -> dict:
    """`warn(case, i)` says whether the method warns on day i+1 (only while still under the limit)."""
    over = [c for c in cases if c.over]
    under = [c for c in cases if not c.over]
    leads, caught, warned_under, warned, clear = [], 0, 0, 0, 0
    for c in cases:
        day = _first([c.spent[i] <= c.limit and warn(c, i) for i in range(len(c.spent))])
        if day is None:
            continue
        warned += 1
        if c.over:
            if day < c.crossed_on:
                caught += 1
                leads.append(c.crossed_on - day)
        else:
            warned_under += 1
            clear += c.total < NEAR * c.limit
    return {
        "months": len(cases),
        "overspent": len(over),
        "caught": caught,
        "caught_share": caught / len(over) if over else 0.0,
        "median_lead": median(leads) if leads else 0,
        "mean_lead": sum(leads) / len(leads) if leads else 0.0,
        "warned": warned,
        "false_alarms": warned_under,
        "false_alarm_share": warned_under / warned if warned else 0.0,  # of warnings, how many were wrong
        "clear_false_alarm_share": clear / warned if warned else 0.0,  # ... and ended well under (below 90%)
        "under_warned_share": warned_under / len(under) if under else 0.0,  # of good months, how many got a warning
    }


def evaluate(out_dir: Path, log=print) -> str:
    cases = run(log)
    rows = [(f"Past months' rest-of-month, chance >= {t:.0%}" + (" (the app)" if t == LIKELY_OVER else ""),
             score(cases, lambda c, i, t=t: c.chance[i] >= t)) for t in THRESHOLDS]
    rows += [(f"Forecast interval (normal), chance >= {t:.0%}", score(cases, lambda c, i, t=t: c.forecast_chance[i] >= t))
             for t in (0.7, 0.8, 0.9)]
    rows += [(f"Past months' pace (spent / usual share), chance >= {t:.0%}",
              score(cases, lambda c, i, t=t: c.pace_chance[i] >= t)) for t in (0.65, 0.8)]
    rows.append(("Straight-line pace (from day 5)", score(cases, lambda c, i: i >= 4 and c.linear[i] > c.limit)))
    rows.append(("Straight-line pace (every day)", score(cases, lambda c, i: c.linear[i] > c.limit)))
    rows.append(("No forecast: told when over", score(cases, lambda c, i: False)))

    by_category = defaultdict(list)
    for c in cases:
        by_category[c.category].append(c)
    app = lambda c, i: c.chance[i] >= LIKELY_OVER  # noqa: E731

    n = rows[0][1]
    lines = [
        "# Budget early warning",
        "",
        f"Data: PakLedger v2, four personas, seeds {SEEDS[0]}-{SEEDS[-1]}, every month of 2025. Each category the app "
        "would suggest a budget for gets the suggested limit (median of the three months before, plus 5%, rounded up), "
        "and is assessed on every day of the month with the data up to that day. "
        f"{n['months']} budget-months, of which {n['overspent']} ended over the limit. "
        "Regenerate with `python -m finai.evaluation budgets`.",
        "",
        "| Method | Overspent months caught early | Median lead (days) | Mean lead (days) | Warnings | False alarms "
        "(share of warnings) | Clear false alarms (ended under 90%) | Good months warned |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, s in rows:
        lines.append(f"| {name} | {s['caught']}/{s['overspent']} ({s['caught_share']:.0%}) | {s['median_lead']:.0f} | "
                     f"{s['mean_lead']:.1f} | {s['warned']} | {s['false_alarms']} ({s['false_alarm_share']:.0%}) | "
                     f"{s['clear_false_alarm_share']:.0%} | {s['under_warned_share']:.1%} |")
    lines += [
        "",
        "Caught early: a \"likely over\" warning before the day spending passed the limit. Lead time counts the days "
        "from that first warning to the day the limit was passed. A false alarm is a month warned \"likely over\" that "
        "ended within its limit.",
        "",
        "## By category (the app's threshold)",
        "",
        "| Category | Budget-months | Overspent | Caught early | Median lead (days) | False alarms |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for category in sorted(by_category, key=lambda k: -len(by_category[k])):
        s = score(by_category[category], app)
        lines.append(f"| {category} | {s['months']} | {s['overspent']} | {s['caught']} | {s['median_lead']:.0f} | "
                     f"{s['false_alarms']}/{s['warned']} |")
    under = [c for c in cases if not c.over]
    near = sum(c.total >= NEAR * c.limit for c in under)
    lines += [
        "",
        "## Caveats",
        "",
        f"- False alarms are high for every method because the suggested limits sit only 5% above a usual month: "
        f"{near} of the {len(under)} months that stayed within budget still ended at 90% of the limit or more, so "
        "the outcome turns on small amounts late in the month. Counting only months that ended clearly under (below "
        "90%) as false alarms gives the second column.",
        "- PakLedger spends a fixed monthly budget per category spread over the month, so a heavy start is followed by "
        "a lighter end. Methods that add a usual rest-of-month to what is already spent overestimate such months; real "
        "spending is less tightly budgeted, which should help them.",
        "- Limits here are the app's suggestions, which sit just above a usual month, so most overspends are small "
        "and late in the month. A user who sets a tighter limit gets earlier, easier warnings.",
        "- PakLedger months are drawn from steady monthly budgets; real spending swings more, which widens the "
        "interval and makes the forecast warn later but less often wrongly.",
        "- Fixed payments (rent, fees, family transfers) are either on or over their limit on one day, so no method "
        "can warn before them; they count as missed.",
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "budgets.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    app_row = next(s for name, s in rows if "(the app)" in name)
    return (f"caught early {app_row['caught']}/{app_row['overspent']}, median lead {app_row['median_lead']} days, "
            f"false alarms {app_row['false_alarms']}/{app_row['warned']}")
