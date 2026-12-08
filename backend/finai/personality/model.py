"""The money-personality model: cluster centres learned by k-means, and how a user is matched to one.

Training (`train.py`, numpy) writes `model.json`: the mean and spread of each habit number in the
training population and one centre per cluster, in standard units. Matching needs no libraries:
standardise the user's numbers, find the nearest centre, and explain the match with the habits that
set that cluster apart and that the user shares.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from finai.personality.features import FEATURES, Habits

MODEL_PATH = Path(__file__).with_name("model.json")
CLIP = 2.5  # standard units; training and matching both cap habit numbers here
DEFINING = 0.5  # a centre this many standard units from the average on a habit is defined by it
CLEAR_MATCH = 0.75  # nearest distance under this share of the runner-up's: a clear match


@dataclass(frozen=True)
class Kind:
    name: str
    summary: str
    tip: str


# What each cluster is called, chosen from the habit that sets its centre apart most (see `train.name_clusters`).
KINDS: dict[str, Kind] = {
    "steady_saver": Kind("Steady Saver", "You keep a healthy part of what comes in and rarely spend more than you earn.",
                         "Give the surplus a job: set a savings goal so it grows on purpose, not by accident."),
    "stretched": Kind("Stretched Spender", "Most months, what goes out is close to or more than what comes in.",
                      "Pick the one category that grew most and give it a budget; FinAI warns you before you go over."),
    "lifestyle": Kind("Lifestyle Spender", "Eating out, shopping and entertainment take a big share of your money.",
                      "Keep the treats but give them a monthly budget, so the end of the month stays calm."),
    "essentials": Kind("Essentials First", "Your money goes mostly on needs, with little on treats.",
                       "Keep a small fun budget anyway: careful habits are easier to keep with some room in them."),
    "fixed_costs": Kind("Fixed-Cost Carrier", "Rent, bills and family support take most of your money before you choose anything.",
                        "Check Bills and subscriptions for anything to cancel or renegotiate: fixed savings repeat every month."),
    "weekend": Kind("Weekend Spender", "Saturdays and Sundays cost you much more than weekdays.",
                    "Plan the weekend: decide an amount on Friday and check on Monday how close you stayed."),
    "weekday": Kind("Weekday Spender", "Your spending happens on working days; weekends are quiet.",
                    "Look at what weekday spending is for (lunches, rides, top-ups): small daily savings add up."),
    "payday": Kind("Payday Splurger", "The week after money arrives is your most expensive week by far.",
                   "Pay yourself first: on payday move your savings out before you start spending."),
    "impulse": Kind("Impulse Spender", "A lot of your money goes in big one-off purchases rather than everyday amounts.",
                    "Sleep on any unplanned purchase over Rs 5,000 before you buy it."),
    "steady_pacer": Kind("Steady Pacer", "You spend in even, predictable amounts, without big spikes.",
                         "Your steady pace makes budgets easy to keep; a savings goal can turn it into progress."),
    "balanced": Kind("Balanced Spender", "No single habit stands out: your spending is close to the typical mix.",
                     "Pick one goal for the next three months; balanced habits make it easier to reach."),
}

# Which habit, above (+1) or below (-1) average, gives which name.
NAME_FOR: dict[tuple[str, int], str] = {
    ("savings_rate", 1): "steady_saver", ("savings_rate", -1): "stretched",
    ("overspend_months", 1): "stretched", ("overspend_months", -1): "steady_saver",
    ("treats_share", 1): "lifestyle", ("treats_share", -1): "essentials",
    ("fixed_share", 1): "fixed_costs",
    ("weekend_lift", 1): "weekend", ("weekend_lift", -1): "weekday",
    ("payday_lift", 1): "payday", ("payday_lift", -1): "steady_pacer",
    ("big_purchases", 1): "impulse", ("big_purchases", -1): "steady_pacer",
}

LABELS = {
    "savings_rate": "Saved of income",
    "overspend_months": "Months over income",
    "fixed_share": "Fixed costs",
    "treats_share": "Eating out, shopping and fun",
    "weekend_lift": "Weekend day against a weekday",
    "payday_lift": "Payday week against the rest",
    "big_purchases": "Spent in big one-off purchases",
}


@dataclass(frozen=True)
class Reason:
    feature: str
    label: str
    text: str  # one sentence with the user's number and the typical one
    you: float
    typical: float
    pull: float  # how much this habit pulls the user towards the type (standard units)


@dataclass(frozen=True)
class Match:
    key: str
    kind: Kind
    distance: float
    runner_up: str | None
    clear: bool
    reasons: list[Reason]
    used: list[str]  # the habit numbers the match was based on


@dataclass(frozen=True)
class Model:
    features: tuple[str, ...]
    mean: list[float]
    std: list[float]
    typical: dict[str, float]
    keys: list[str]
    centres: list[list[float]]  # standard units
    info: dict

    def standardise(self, values: list[float | None]) -> list[float | None]:
        return [None if v is None else max(-CLIP, min(CLIP, (v - m) / s)) for v, m, s in zip(values, self.mean, self.std)]

    def match(self, h: Habits) -> Match:
        z = self.standardise(h.vector())
        used = [i for i, v in enumerate(z) if v is not None]
        dist = sorted((math.sqrt(sum((z[i] - c[i]) ** 2 for i in used) / len(used)), k)
                      for k, c in zip(range(len(self.keys)), self.centres))
        (best, b), second = dist[0], dist[1] if len(dist) > 1 else None
        clear = second is None or best <= CLEAR_MATCH * second[0]
        key = self.keys[b]
        return Match(key, KINDS[key], best, self.keys[second[1]] if second and not clear else None, clear,
                     self.reasons(h, z, self.centres[b]), [self.features[i] for i in used])

    def reasons(self, h: Habits, z: list[float | None], centre: list[float]) -> list[Reason]:
        """The habits that define this type and that the user shares, strongest first (at most three)."""
        out = []
        for i, f in enumerate(self.features):
            if z[i] is None or abs(centre[i]) < DEFINING:
                continue
            pull = z[i] * math.copysign(1, centre[i])
            if pull <= 0.25:
                continue
            you = getattr(h, f)
            out.append(Reason(f, LABELS[f], describe(f, you, self.typical[f], h.months), you, self.typical[f], pull))
        out.sort(key=lambda r: -r.pull)
        return out[:3]


def describe(feature: str, you: float, typical: float, months: int) -> str:
    """One sentence about a habit with the user's number, saying whether it is above or below the typical one.

    The direction is in words ("well below the typical 58%") because a bare "(typical: 58%)" was read
    the wrong way round by people and by the assistant alike.
    """
    def share(v: float) -> str:
        return f"{round(v * 100)}%"

    def amount(v: float) -> tuple[str, str]:
        """("2.3 times", "as much as") or ("17% more", "than") or ("4% less", "than")."""
        r = math.exp(v)
        if r >= 1.95:
            return f"{r:.1f} times", "as much as"
        return (f"{round((r - 1) * 100)}% more", "than") if r >= 1 else (f"{round((1 - r) * 100)}% less", "than")

    def against(shown: str) -> str:
        gap = you - typical
        if abs(gap) <= 0.15 * abs(typical) + 0.02:
            return f"close to the typical {shown}"
        word = "above" if gap > 0 else "below"
        return f"{'well ' if abs(gap) > 0.4 * abs(typical) + 0.03 else ''}{word} the typical {shown}"

    if feature == "savings_rate":
        if you >= 0:
            return f"You keep {share(you)} of what comes in, {against(share(typical))}."
        most = f"keep about {share(typical)}" if typical >= 0 else f"spend about {share(-typical)} more than comes in"
        return f"You spend {share(-you)} more than comes in, while most people {most}."
    if feature == "overspend_months":
        over = round(you * months)
        return f"You spent more than you earned in {over} of the last {months} months."
    if feature == "fixed_share":
        return (f"{share(you)} of your spending is fixed costs like rent, bills and family support, "
                f"{against(share(typical))}.")
    if feature == "treats_share":
        return f"{share(you)} of your spending is eating out, shopping and entertainment, {against(share(typical))}."
    if feature == "weekend_lift":
        size, link = amount(you)
        return f"A weekend day costs you {size} {link} a weekday, {against(amount(typical)[0])}."
    if feature == "payday_lift":
        size, link = amount(you)
        link = "as" if link == "as much as" else link
        much = " as much" if link == "as" else ""
        return f"In the week after payday you spend {size}{much} a day {link} in the rest of the month, {against(amount(typical)[0])}."
    if feature == "big_purchases":
        return (f"{share(you)} of your everyday spending is big one-off purchases (over three times your usual one), "
                f"{against(share(typical))}.")
    raise KeyError(feature)


@lru_cache(maxsize=1)
def load(path: Path = MODEL_PATH) -> Model | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return from_dict(data)


def from_dict(data: dict) -> Model:
    if tuple(data["features"]) != FEATURES:
        raise ValueError("model.json was trained on different habit numbers; train it again")
    return Model(tuple(data["features"]), data["mean"], data["std"], data["typical"],
                 [t["key"] for t in data["types"]], [t["centre"] for t in data["types"]], data.get("info", {}))
