"""Train the money-personality model: k-means on the habit numbers of a synthetic population.

    python -m finai.cli train-personality [--users 400] [--seed 7]

1. Population. PakLedger's four personas, each varied many times: how much of income is spent,
   how much goes on treats, how strongly spending pulls to weekends and to payday week, and how
   uneven purchase sizes are. Six months each. The "planted" settings are kept for the evaluation.
2. Features. The same seven habit numbers the app computes for a real user (`features.habits`).
3. Clustering. Standardise (capped at +-2.5 standard units), then k-means (k-means++ start, 30
   restarts) for k = 4..8. Silhouette alone barely changes with k here, so among the k whose
   silhouette is within 0.01 of the best (and whose smallest cluster holds 4% of users) keep the
   most stable one: the k whose clusters other populations reproduce best (adjusted Rand index).
4. Names. Each cluster is named after the habit that sets its centre apart most (`name_clusters`).
5. Evaluation (`docs/results/personality.md`): silhouette per k, a held-out check, stability
   across populations (adjusted Rand index), whether the features recover the planted habits,
   and where the four standard personas land.

numpy is needed here only; the app matches users with plain Python (`model.py`).
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np

from finai.coaching.patterns import FIXED, History
from finai.personality.features import FEATURES, Habits, habits
from finai.personality.model import CLIP, KINDS, LABELS, MODEL_PATH, NAME_FOR, from_dict
from finai.reference_data import CATEGORIES

START, END = date(2026, 6, 1), date(2026, 11, 30)  # six complete months
K_RANGE = range(4, 9)
MIN_CLUSTER = 0.04
NEAR_BEST = 0.01  # silhouettes this close count as a tie, broken by stability
OTHER_POPULATIONS = 3
NAME_AT = 0.35  # a centre must be this far from average on a habit to be named after it
KIND_OF = {slug: kind for slug, _, kind, _ in CATEGORIES}
RESULTS = Path(__file__).resolve().parents[3] / "docs" / "results" / "personality.md"


@dataclass(frozen=True)
class Planted:
    persona: str
    spend_ratio: float  # monthly consumption budget / monthly income
    treats: float  # multiplier on eating out, clothing and recreation
    weekend_pull: float
    payday_pull: float
    lumpiness: float


# ---- population ------------------------------------------------------------------------------------

def population(n: int, seed: int, varied: bool = True) -> list[tuple[Planted, Habits]]:
    """n synthetic users and their habit numbers. varied=False gives the four standard personas."""
    from pakledger.generator import Generator
    from pakledger.personas import PERSONAS

    bases = list(PERSONAS.values())
    out = []
    for i in range(n if varied else len(bases)):
        base = bases[i % len(bases)]
        if varied:
            r = random.Random(f"personality:{seed}:{i}")
            treats = math.exp(r.uniform(math.log(0.35), math.log(2.8)))
            planted = Planted(
                base.key,
                spend_ratio=r.uniform(0.4, 1.0),
                treats=treats,
                weekend_pull=math.exp(r.uniform(math.log(0.4), math.log(4.0))),
                payday_pull=0.0 if r.random() < 0.35 else math.exp(r.uniform(math.log(0.5), math.log(5.0))),
                lumpiness=r.uniform(0.3, 1.5),
            )
            tilt = dict(base.tilt)
            for group in ("restaurants", "recreation", "clothing"):
                tilt[group] = tilt.get(group, 1.0) * treats
            persona = replace(base, key=f"{base.key}-{seed}-{i}", tilt=tilt,
                              monthly_spend=round(base.monthly_income * planted.spend_ratio),
                              weekend_pull=planted.weekend_pull, payday_pull=planted.payday_pull,
                              lumpiness=planted.lumpiness, rent_fraction=r.uniform(0.4, 0.9))
            events = Generator(persona, seed=i).generate(START, END)
        else:
            planted = Planted(base.key, base.monthly_spend / base.monthly_income, 1.0, base.weekend_pull,
                              base.payday_pull, base.lumpiness)
            events = Generator(base, seed=seed).generate(START, END)
        h, income, purchases = history_of(events)
        found = habits(h, income, purchases)
        if found is not None:
            out.append((planted, found))
    return out


def history_of(events) -> tuple[History, dict[tuple[int, int], float], list[tuple[date, float]]]:
    """The coaching History, income per month and everyday purchase amounts, as the app gets them."""
    daily: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    income: dict[tuple[int, int], float] = defaultdict(float)
    best: dict[tuple[int, int], tuple[bool, float, date]] = {}
    purchases: list[tuple[date, float]] = []
    for e in events:
        kind = KIND_OF.get(e.category, "expense")
        if e.direction == "debit" and kind == "expense":
            daily[e.category][e.txn_date] += float(e.amount)
            if e.category not in FIXED:
                purchases.append((e.txn_date, float(e.amount)))
        elif e.direction == "credit" and kind == "income":
            k = (e.txn_date.year, e.txn_date.month)
            income[k] += float(e.amount)
            cand = (e.category == "salary", float(e.amount), e.txn_date)
            if k not in best or cand[:2] > best[k][:2]:
                best[k] = cand
    paydays = sorted(v[2] for v in best.values())
    return History({s: dict(d) for s, d in daily.items()}, paydays, START, END), dict(income), purchases


# ---- clustering ------------------------------------------------------------------------------------

def matrix(rows: list[Habits]) -> np.ndarray:
    """Habit numbers as a matrix; a missing number becomes the column mean (zero once standardised)."""
    x = np.array([[np.nan if v is None else v for v in h.vector()] for h in rows], dtype=float)
    means = np.nanmean(x, axis=0)
    idx = np.where(np.isnan(x))
    x[idx] = np.take(means, idx[1])
    return x


def kmeans(x: np.ndarray, k: int, rng: np.random.Generator, restarts: int = 30, iters: int = 200):
    """Lloyd's k-means with k-means++ starts; the run with the lowest inertia wins."""
    n = len(x)
    best = None
    for _ in range(restarts):
        centres = [x[rng.integers(n)]]
        for _ in range(k - 1):
            d2 = np.min(((x[:, None, :] - np.array(centres)[None]) ** 2).sum(-1), axis=1)
            centres.append(x[rng.choice(n, p=d2 / d2.sum())])
        c = np.array(centres)
        for _ in range(iters):
            labels = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
            new = np.array([x[labels == j].mean(0) if (labels == j).any() else c[j] for j in range(k)])
            if np.allclose(new, c):
                break
            c = new
        labels = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        inertia = float(((x - c[labels]) ** 2).sum())
        if best is None or inertia < best[2]:
            best = (c, labels, inertia)
    return best


def silhouette(x: np.ndarray, labels: np.ndarray) -> float:
    d = np.sqrt(((x[:, None, :] - x[None]) ** 2).sum(-1))
    scores = []
    for i in range(len(x)):
        own = labels == labels[i]
        if own.sum() <= 1:
            scores.append(0.0)
            continue
        a = d[i, own].sum() / (own.sum() - 1)
        b = min(d[i, labels == j].mean() for j in set(labels.tolist()) if j != labels[i])
        scores.append((b - a) / max(a, b))
    return float(np.mean(scores))


def adjusted_rand(a: np.ndarray, b: np.ndarray) -> float:
    def comb2(v):
        return v * (v - 1) / 2

    table = np.zeros((a.max() + 1, b.max() + 1))
    for i, j in zip(a, b):
        table[i, j] += 1
    index = comb2(table).sum()
    rows, cols, total = comb2(table.sum(1)).sum(), comb2(table.sum(0)).sum(), comb2(len(a))
    expected = rows * cols / total
    top = (rows + cols) / 2
    return float((index - expected) / (top - expected)) if top != expected else 1.0


def name_clusters(centres: np.ndarray) -> list[str]:
    """Name each cluster after its most distinctive habit; each name is used once, strongest first."""
    candidates = sorted(((abs(c[f]), j, NAME_FOR[(FEATURES[f], 1 if c[f] > 0 else -1)])
                         for j, c in enumerate(centres) for f in range(len(FEATURES))
                         if (FEATURES[f], 1 if c[f] > 0 else -1) in NAME_FOR), reverse=True)
    names: dict[int, str] = {}
    for strength, j, key in candidates:
        if j not in names and key not in names.values() and strength >= NAME_AT:
            names[j] = key
    for j in range(len(centres)):
        names.setdefault(j, "balanced" if "balanced" not in names.values() else
                         next(k for _, jj, k in candidates if jj == j and k not in names.values()))
    return [names[j] for j in range(len(centres))]


# ---- training and evaluation -------------------------------------------------------------------------

def train(users: int = 400, seed: int = 7, out: Path = MODEL_PATH, report: Path | None = RESULTS) -> dict:
    rng = np.random.default_rng(seed)
    pop = population(users, seed)
    planted = [p for p, _ in pop]
    raw = matrix([h for _, h in pop])

    order = rng.permutation(len(raw))
    held = order[: len(raw) // 5]
    fit = order[len(raw) // 5:]
    mean, std = raw[fit].mean(0), raw[fit].std(0)
    std[std == 0] = 1.0
    z = np.clip((raw - mean) / std, -CLIP, CLIP)  # a few extreme users must not get a cluster of their own

    # Other populations, each standardised on its own, to check which clusterings come back.
    others = []
    for other in range(seed + 1, seed + 1 + OTHER_POPULATIONS):
        o_raw = matrix([h for _, h in population(users // 2, other)])
        o_mean, o_std = o_raw.mean(0), o_raw.std(0)
        o_std[o_std == 0] = 1.0
        others.append((other, np.clip((o_raw - o_mean) / o_std, -CLIP, CLIP),
                       np.clip((raw[held] - o_mean) / o_std, -CLIP, CLIP)))

    def nearest(x, c):
        return ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)

    by_k = {}
    for k in K_RANGE:
        c, labels, inertia = kmeans(z[fit], k, rng)
        sizes = np.bincount(labels, minlength=k)
        mine = nearest(z[held], c)
        aris = [adjusted_rand(mine, nearest(held_z, kmeans(o_z, k, np.random.default_rng(o))[0]))
                for o, o_z, held_z in others]
        by_k[k] = dict(centres=c, labels=labels, inertia=inertia, silhouette=silhouette(z[fit], labels),
                       smallest=float(sizes.min() / len(fit)), stability=float(np.mean(aris)),
                       names=name_clusters(c))
    allowed = [k for k in K_RANGE if by_k[k]["smallest"] >= MIN_CLUSTER] or list(K_RANGE)
    best = max(by_k[k]["silhouette"] for k in allowed)
    near = [k for k in allowed if by_k[k]["silhouette"] >= best - NEAR_BEST]
    k = max(near, key=lambda kk: (round(by_k[kk]["stability"], 2), kk))
    centres, labels = by_k[k]["centres"], by_k[k]["labels"]
    keys = name_clusters(centres)

    typical = {f: float(np.median(raw[fit][:, i])) for i, f in enumerate(FEATURES)}
    info = dict(users=len(pop), fit=len(fit), held_out=len(held), k=k, seed=seed,
                silhouette=round(by_k[k]["silhouette"], 3), trained_on=f"PakLedger v2, {START} to {END}")
    model = dict(version=1, features=list(FEATURES), mean=mean.tolist(), std=std.tolist(), typical=typical,
                 types=[dict(key=key, centre=[round(v, 4) for v in c.tolist()],
                             size=int((labels == j).sum())) for j, (key, c) in enumerate(zip(keys, centres))],
                 info=info)

    # Held-out users, matched by the app's own code.
    app_model = from_dict(model)
    held_labels = np.array([app_model.keys.index(app_model.match(pop[i][1]).key) for i in held])
    info["held_out_silhouette"] = round(silhouette(z[held], held_labels), 3)

    # Stability of the chosen model: other populations' clusters against the app's own matches.
    stability = [adjusted_rand(held_labels, nearest(held_z, kmeans(o_z, k, np.random.default_rng(o))[0]))
                 for o, o_z, held_z in others]
    info["stability_ari"] = round(float(np.mean(stability)), 3)

    out.write_text(json.dumps(model, indent=1) + "\n", encoding="utf-8")
    load_cache_clear()
    if report:
        report.write_text(_report(model, by_k, k, pop, planted, raw, fit, labels, keys, stability), encoding="utf-8")
    return info


def load_cache_clear() -> None:
    from finai.personality.model import load

    load.cache_clear()


def _report(model, by_k, k, pop, planted, raw, fit, labels, keys, stability) -> str:
    info = model["info"]
    lines = ["# Money personality: k-means on habit numbers", "",
             f"Generated by `python -m finai.cli train-personality` (seed {info['seed']}). "
             f"{info['users']} synthetic users ({info['trained_on']}), {info['fit']} to fit and "
             f"{info['held_out']} held out.", "",
             "## Choosing k", "",
             "| k | Silhouette | Stability (ARI) | Smallest cluster | Inertia | Types |",
             "| ---: | ---: | ---: | ---: | ---: | --- |"]
    for kk in K_RANGE:
        b = by_k[kk]
        mark = " **(chosen)**" if kk == k else ""
        lines.append(f"| {kk}{mark} | {b['silhouette']:.3f} | {b['stability']:.2f} | {b['smallest']:.0%} | "
                     f"{b['inertia']:.0f} | {', '.join(KINDS[n].name for n in b['names'])} |")
    lines += ["", f"Among the k whose silhouette is within {NEAR_BEST} of the best and whose smallest cluster holds at "
              f"least {MIN_CLUSTER:.0%} of users, the most stable one is kept. Stability: k-means on "
              f"{OTHER_POPULATIONS} other synthetic populations, compared on the held-out users.", "",
              "## The types (cluster centres in real units)", "",
              "| Type | Users | " + " | ".join(LABELS[f] for f in FEATURES) + " |",
              "| --- | ---: | " + " | ".join("---:" for _ in FEATURES) + " |"]
    fit_raw = raw[fit]
    for j, key in enumerate(keys):
        members = fit_raw[labels == j]
        cells = [_fmt(f, float(np.median(members[:, i]))) for i, f in enumerate(FEATURES)]
        lines.append(f"| {KINDS[key].name} | {len(members)} | " + " | ".join(cells) + " |")
    lines.append("| *All users (median)* | " + str(len(fit_raw)) + " | " +
                 " | ".join(_fmt(f, model["typical"][f]) for f in FEATURES) + " |")

    lines += ["", "## Checks", "",
              f"- Silhouette on the training users: {info['silhouette']}.",
              f"- Held-out users, matched by the app's own code: silhouette {info['held_out_silhouette']}.",
              f"- Stability: models trained on three other populations agree with this one on the held-out users "
              f"with an adjusted Rand index of {info['stability_ari']} (each: "
              + ", ".join(f"{s:.2f}" for s in stability) + "; 1 is identical, 0 is chance).", "",
              "## Do the habit numbers measure the planted habits?", "",
              "Correlation between a setting PakLedger was given and the number FinAI measures from the ledger alone:", "",
              "| Planted setting | Measured habit | Correlation |", "| --- | --- | ---: |"]
    fit_planted = [planted[i] for i in fit]
    checks = [("spend_ratio", "savings_rate"), ("treats", "treats_share"), ("weekend_pull", "weekend_lift"),
              ("payday_pull", "payday_lift"), ("lumpiness", "big_purchases")]
    for p_name, f in checks:
        a = np.array([math.log(getattr(p, p_name) + (1 if p_name == "payday_pull" else 0)) for p in fit_planted])
        b = fit_raw[:, FEATURES.index(f)]
        lines.append(f"| {p_name} | {LABELS[f]} | {np.corrcoef(a, b)[0, 1]:+.2f} |")

    lines += ["", "## Planted habits by type (average)", "",
              "| Type | Spend / income | Treats | Weekend pull | Payday pull | Lumpiness |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for j, key in enumerate(keys):
        ps = [p for p, lab in zip(fit_planted, labels) if lab == j]
        avg = lambda name: sum(getattr(p, name) for p in ps) / len(ps)  # noqa: E731
        lines.append(f"| {KINDS[key].name} | {avg('spend_ratio'):.2f} | {avg('treats'):.2f} | "
                     f"{avg('weekend_pull'):.2f} | {avg('payday_pull'):.2f} | {avg('lumpiness'):.2f} |")

    app_model = from_dict(model)
    lines += ["", "## The four standard personas", "", "| Persona | Type | Clear match |", "| --- | --- | --- |"]
    for p, h in population(0, info["seed"], varied=False):
        m = app_model.match(h)
        lines.append(f"| {p.persona} | {m.kind.name} | {'yes' if m.clear else 'close to ' + KINDS[m.runner_up].name} |")
    lines += ["", "PakLedger is synthetic, so these numbers show the method works and is stable; the types "
              "real users fall into should be checked again once there are enough of them.", ""]
    return "\n".join(lines)


def _fmt(feature: str, v: float) -> str:
    if feature in ("weekend_lift", "payday_lift"):
        return f"{math.exp(v):.2f}x"
    return f"{v:.0%}"
