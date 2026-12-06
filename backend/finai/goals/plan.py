"""Goal projection and what-if, as pure functions.

No database, no I/O: the API and the future assistant agent call `project` and `what_if`
with plain numbers and get plain answers back.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

DAYS_PER_MONTH = 365.25 / 12


@dataclass(frozen=True)
class GoalInput:
    target: float
    saved: float
    target_date: date
    monthly_saving: float  # what goes towards this goal each month now


@dataclass(frozen=True)
class Projection:
    remaining: float
    months_to_go: float | None  # None when nothing is being saved
    completion: date | None
    needed_per_month: float  # to reach the target by its date
    on_track: bool


@dataclass(frozen=True)
class Scenario:
    """Cut categories by an amount a month (`cuts`, by slug) and/or save `extra` more a month."""

    label: str = ""
    cuts: Mapping[str, float] = field(default_factory=dict)
    extra: float = 0.0


@dataclass(frozen=True)
class ScenarioResult:
    label: str
    added_per_month: float  # cuts actually possible plus the extra
    monthly_saving: float
    completion: date | None
    days_sooner: int | None  # against saving as now; None when either never finishes
    on_track: bool


def months_between(start: date, end: date) -> float:
    return (end - start).days / DAYS_PER_MONTH


def project(goal: GoalInput, today: date) -> Projection:
    """When the goal is reached at the current saving rate, and what it needs to be on time."""
    remaining = max(0.0, goal.target - goal.saved)
    left = months_between(today, goal.target_date)
    needed = remaining / left if left >= 1 else remaining
    if remaining == 0:
        return Projection(0.0, 0.0, today, 0.0, True)
    if goal.monthly_saving <= 0:
        return Projection(remaining, None, None, needed, False)
    months = remaining / goal.monthly_saving
    completion = today + timedelta(days=round(months * DAYS_PER_MONTH))
    return Projection(remaining, months, completion, needed, completion <= goal.target_date)


def what_if(
    goal: GoalInput,
    scenarios: Sequence[Scenario],
    category_spend: Mapping[str, float],
    today: date,
) -> list[ScenarioResult]:
    """Each scenario's completion date next to saving as now.

    A cut can be no larger than what the category costs a month (`category_spend`, by slug):
    you cannot save more on food than you spend on it.
    """
    base = project(goal, today)
    out = []
    for s in scenarios:
        cut = sum(min(max(0.0, amount), max(0.0, category_spend.get(slug, 0.0))) for slug, amount in s.cuts.items())
        added = cut + max(0.0, s.extra)
        p = project(GoalInput(goal.target, goal.saved, goal.target_date, goal.monthly_saving + added), today)
        sooner = (base.completion - p.completion).days if base.completion and p.completion else None
        out.append(ScenarioResult(s.label, added, goal.monthly_saving + added, p.completion, sooner, p.on_track))
    return out


def share_surplus(surplus: float, remaining: Sequence[float]) -> list[float]:
    """Split a monthly surplus equally between the goals that still need money."""
    open_goals = [r for r in remaining if r > 0]
    each = max(0.0, surplus) / len(open_goals) if open_goals else 0.0
    return [each if r > 0 else 0.0 for r in remaining]
