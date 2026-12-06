"""Rolling-origin backtest of the spending forecasters on PakLedger personas.

For every persona, series (total spending and four large categories) and origin (the
1st and 15th of each of the last six months), each model is fitted on the days before
the origin and forecasts the next 31 days. Three horizons are scored:

- next 7 days, day by day (total spending)
- next 30 days, day by day (total spending)
- month-end total: spent so far plus the forecast to the end of the month (every series)

Metrics: MAE, RMSE, sMAPE and MASE. MASE divides the error by the in-sample error of a
simple reference on the training days: the weekly seasonal naive for daily values, the
month-to-month naive for month totals. Below 1 beats that reference.
"""

import csv
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from math import sqrt
from pathlib import Path
from statistics import fmean

from pakledger.generator import Generator
from pakledger.personas import PERSONAS

from finai.forecasting import PREFERRED, project_month
from finai.forecasting.calendar import month_end
from finai.forecasting.models import candidates, days_between
from finai.reference_data import CATEGORIES

EXPENSE = {slug for slug, _, kind, _ in CATEGORIES if kind == "expense"}
SERIES = ("total", "groceries", "dining", "transport", "utilities")
START, END = date(2024, 1, 1), date(2025, 12, 31)
HORIZONS = ("next 7 days (daily)", "next 30 days (daily)", "month-end total")


@dataclass
class Case:
    model: str
    persona: str
    series: str
    horizon: str
    actual: list[float]
    forecast: list[float]
    scale: float


def daily_series(persona: str, seed: int = 1) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = {s: defaultdict(float) for s in SERIES}
    for e in Generator(PERSONAS[persona], seed).generate(START, END):
        if e.direction != "debit" or e.category not in EXPENSE:
            continue
        out["total"][e.txn_date] += float(e.amount)
        if e.category in out:
            out[e.category][e.txn_date] += float(e.amount)
    return out


def origins() -> list[date]:
    months = [(2025, m) for m in range(7, 13)]
    return [date(y, m, d) for y, m in months for d in (1, 15)]


def _seasonal_scale(y: list[float]) -> float:
    diffs = [abs(a - b) for a, b in zip(y[7:], y[:-7], strict=True)]
    return fmean(diffs) if diffs else 1.0


def _monthly_scale(dates: list[date], y: list[float]) -> float:
    totals: dict[tuple[int, int], float] = defaultdict(float)
    for d, v in zip(dates, y, strict=True):
        totals[(d.year, d.month)] += v
    values = [totals[k] for k in sorted(totals)][1:-1] or list(totals.values())  # whole months only
    diffs = [abs(a - b) for a, b in zip(values[1:], values[:-1], strict=True)]
    return fmean(diffs) if diffs else 1.0


def run(log=print) -> tuple[list[Case], dict, list[dict]]:
    cases: list[Case] = []
    seconds: dict[str, float] = defaultdict(float)
    coverage: list[dict] = []
    for persona in PERSONAS:
        series = daily_series(persona)
        log(f"Backtesting {persona}")
        for name in SERIES:
            daily = series[name]
            all_dates = days_between(START, END)
            for origin in origins():
                train_dates = [d for d in all_dates if d < origin]
                y = [daily.get(d, 0.0) for d in train_dates]
                future = days_between(origin, origin + timedelta(days=30))
                actual = [daily.get(d, 0.0) for d in future]
                month_days = [d for d in future if d <= month_end(origin)]
                so_far = sum(daily.get(d, 0.0) for d in train_dates if d >= origin.replace(day=1))
                actual_total = so_far + sum(daily.get(d, 0.0) for d in month_days)
                daily_scale, month_scale = _seasonal_scale(y), _monthly_scale(train_dates, y)
                for model in candidates():
                    start = time.perf_counter()
                    path = model.fit(train_dates, y).predict(future)
                    seconds[model.name] += time.perf_counter() - start
                    total = so_far + sum(path[: len(month_days)])
                    cases.append(Case(model.name, persona, name, "month-end total", [actual_total], [total], month_scale))
                    if name == "total":
                        cases.append(Case(model.name, persona, name, HORIZONS[0], actual[:7], path[:7], daily_scale))
                        cases.append(Case(model.name, persona, name, HORIZONS[1], actual[:30], path[:30], daily_scale))
                if name == "total" and origin.day == 15:
                    history = {d: daily.get(d, 0.0) for d in train_dates}
                    projection = project_month(history, origin - timedelta(days=1))
                    coverage.append({"persona": persona, "origin": origin, "low": projection.low,
                                     "high": projection.high, "projected": projection.projected_total,
                                     "actual": actual_total, "model": projection.model})
    return cases, seconds, coverage


def metrics(cases: list[Case]) -> dict[str, float]:
    errors = [f - a for c in cases for a, f in zip(c.actual, c.forecast, strict=True)]
    smape = [2 * abs(f - a) / (abs(a) + abs(f)) if (a or f) else 0.0
             for c in cases for a, f in zip(c.actual, c.forecast, strict=True)]
    mase = [fmean(abs(f - a) for a, f in zip(c.actual, c.forecast, strict=True)) / (c.scale or 1.0) for c in cases]
    return {
        "MAE": fmean(abs(e) for e in errors),
        "RMSE": sqrt(fmean(e * e for e in errors)),
        "sMAPE": fmean(smape),
        "MASE": fmean(mase),
        "n": len(errors),
    }


def write(cases: list[Case], seconds: dict, coverage: list[dict], out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    models = list(dict.fromkeys(c.model for c in cases))
    table: dict[tuple[str, str], dict] = {}
    for horizon in HORIZONS:
        for model in models:
            subset = [c for c in cases if c.horizon == horizon and c.model == model
                      and (horizon != "month-end total" or c.series == "total")]
            table[(horizon, model)] = metrics(subset)
    category: dict[tuple[str, str], dict] = {}
    for name in SERIES[1:]:
        for model in models:
            category[(name, model)] = metrics([c for c in cases if c.horizon == "month-end total" and c.series == name
                                               and c.model == model])
    best = {h: min(models, key=lambda m: table[(h, m)]["MASE"]) for h in HORIZONS}
    best_category = {s: min(models, key=lambda m: category[(s, m)]["MASE"]) for s in SERIES[1:]}

    with (out_dir / "forecasting.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["series", "horizon", "model", "MAE", "RMSE", "sMAPE", "MASE", "points"])
        for (h, m), s in table.items():
            w.writerow(["total", h, m, f"{s['MAE']:.0f}", f"{s['RMSE']:.0f}", f"{s['sMAPE']:.4f}", f"{s['MASE']:.3f}", s["n"]])
        for (name, m), s in category.items():
            w.writerow([name, "month-end total", m, f"{s['MAE']:.0f}", f"{s['RMSE']:.0f}", f"{s['sMAPE']:.4f}",
                        f"{s['MASE']:.3f}", s["n"]])

    inside = sum(1 for c in coverage if c["low"] <= c["actual"] <= c["high"])
    _plot(out_dir / "forecasting.png")
    lines = [
        "# Spending forecasts",
        "",
        f"Data: PakLedger v2, four personas, seed 1, {START} to {END}. Spending is every debit in an expense "
        "category (transfers between own accounts and cash withdrawals are not spending).",
        "",
        f"Rolling-origin backtest: {len(origins())} origins (the 1st and 15th of July to December 2025). At each origin "
        "every model is fitted on all earlier days and forecasts the next 31. MASE compares with the in-sample error of "
        "the weekly seasonal naive (daily horizons) or of last month's total (month-end); below 1 is better than that "
        "reference. Regenerate with `python -m finai.evaluation forecasting`.",
        "",
        "## Total spending",
        "",
        "| Horizon | Model | MAE (PKR) | RMSE (PKR) | sMAPE | MASE | Fit and predict, all runs (s) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for h in HORIZONS:
        for m in models:
            s = table[(h, m)]
            mark = "**" if m == best[h] else ""
            lines.append(f"| {h} | {mark}{m}{mark} | {s['MAE']:,.0f} | {s['RMSE']:,.0f} | {100 * s['sMAPE']:.1f}% | "
                         f"{mark}{s['MASE']:.3f}{mark} | {seconds[m]:.1f} |")
    lines += [
        "",
        "Best by MASE: " + "; ".join(f"{h}: **{m}**" for h, m in best.items()) + ".",
        "",
        ("Prophet uses weekly and yearly seasonality, Ramadan and both Eids as holidays and the payday window as a "
         "regressor." if any(m.startswith("Prophet") for m in models) else
         "Prophet was not run: it is not installed or its Stan backend could not load."),
        "",
        "## Month-end total by category",
        "",
        "| Category | " + " | ".join(models) + " |",
        "| --- | " + " | ".join("---:" for _ in models) + " |",
    ]
    for name in SERIES[1:]:
        lines.append(f"| {name} | " + " | ".join(
            f"{'**' if m == best_category[name] else ''}{category[(name, m)]['MASE']:.3f}{'**' if m == best_category[name] else ''}"
            for m in models) + " |")
    lines += [
        "",
        "Cells are MASE (lower is better).",
        "",
        "## The app's projection",
        "",
        f"The Overview projects month-end spending with the first available model of {', '.join(PREFERRED)}, and an "
        f"80% interval from the model's error on the last 28 days. On the 15th of each month in the backtest the actual "
        f"month total fell inside the interval {inside} of {len(coverage)} times ({100 * inside / max(1, len(coverage)):.0f}%).",
        "",
        "![Projected month-end for one persona and month](forecasting.png)",
        "",
        "## Caveats",
        "",
        "- PakLedger spending is generated from monthly budgets, so its month totals are steadier than a real "
        "person's; real ledgers will show larger errors. The ranking of models is the useful part.",
        "- Daily spending is lumpy (rent and school fees fall on fixed days), which is why the daily MASE values sit "
        "near 1 for every model while month totals are forecast far better.",
    ]
    (out_dir / "forecasting.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"best": best, "best_category": best_category, "table": table, "coverage": (inside, len(coverage))}


def _plot(path: Path) -> None:
    """Cumulative spending of one month: actual, and the app's projection from the 15th with its interval."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    daily = daily_series("family")["total"]
    origin = date(2025, 11, 15)
    history = {d: v for d, v in daily.items() if d < origin}
    projection = project_month(history, origin - timedelta(days=1))
    month = days_between(date(2025, 11, 1), date(2025, 11, 30))
    actual, running = [], 0.0
    for d in month:
        running += daily.get(d, 0.0)
        actual.append(running)
    known = [p for p in projection.days if p.actual is not None]
    path_days = [origin - timedelta(days=1)] + [p.day for p in projection.days if p.forecast is not None]
    cum = [projection.spent_so_far]
    for p in projection.days:
        if p.forecast is not None:
            cum.append(cum[-1] + p.forecast)
    rest = len(path_days) - 1
    low = [cum[i] - (cum[-1] - projection.low) * (i / rest) for i in range(len(cum))]
    high = [cum[i] + (projection.high - cum[-1]) * (i / rest) for i in range(len(cum))]

    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    ink, accent = "#1f1d1a", "#2f6b4f"
    ax.fill_between(path_days, low, high, color=accent, alpha=0.12, linewidth=0)
    ax.plot(month, actual, color="#8a857c", linewidth=2, label="Actual")
    ax.plot([p.day for p in known], actual[: len(known)], color=ink, linewidth=2, label="Spent by the 14th")
    ax.plot(path_days, cum, color=accent, linewidth=2, linestyle="--", label=f"Projection ({projection.model})")
    ax.set_title("Family persona, November 2025: projected month-end from the 14th, with 80% interval",
                 loc="left", fontsize=10, color=ink)
    ax.set_ylabel("Spent so far (PKR)", color=ink)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k"))
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#e6e1d8", linewidth=0.8)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
