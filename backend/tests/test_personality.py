"""Money personality: habit numbers, k-means and naming, matching, the shipped model, API and assistant tool."""

import math
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pytest
from sqlalchemy import select

from finai.agent import Toolbox
from finai.coaching import History
from finai.coaching.patterns import days_between
from finai.db import _session_factory
from finai.demo import DEMO_EMAIL, seed_demo
from finai.models import User
from finai.personality import FEATURES, KINDS, LABELS, habits, load
from finai.personality.features import complete_months
from finai.personality.model import CLIP, Model, describe, from_dict
from finai.personality.train import START, END, adjusted_rand, history_of, kmeans, name_clusters, silhouette

H_START, H_END = date(2026, 6, 1), date(2026, 9, 30)  # four complete months


def _history(everyday, fixed: float = 0.0) -> tuple[History, list[tuple[date, float]]]:
    """`everyday(d)` -> amount of one everyday (dining) purchase that day, plus rent on the 2nd."""
    daily: dict[str, dict[date, float]] = {}
    purchases = []
    for d in days_between(H_START, H_END):
        v = everyday(d)
        if v:
            daily.setdefault("dining", {})[d] = v
            purchases.append((d, v))
        if fixed and d.day == 2:
            daily.setdefault("rent", {})[d] = fixed
    paydays = [d for d in days_between(H_START, H_END) if d.day == 1]
    return History(daily, paydays, H_START, H_END), purchases


INCOME = {(2026, m): 100_000.0 for m in range(6, 10)}


# ---- habit numbers ------------------------------------------------------------------------------------

def test_habit_numbers_from_a_simple_history() -> None:
    h, purchases = _history(lambda d: 1_000.0, fixed=30_000)
    found = habits(h, INCOME, purchases)
    assert found.months == 4 and found.days == 122
    assert found.savings_rate == pytest.approx(1 - (4 * 30_000 + 122 * 1_000) / 400_000)
    assert found.overspend_months == 0
    assert found.fixed_share == pytest.approx(120_000 / (120_000 + 122_000))
    assert found.treats_share == pytest.approx(122_000 / (120_000 + 122_000))  # dining is a treat
    assert found.weekend_lift == pytest.approx(0.0) and found.payday_lift == pytest.approx(0.0)
    assert found.big_purchases == 0.0


def test_weekend_and_payday_habits_are_measured() -> None:
    h, purchases = _history(lambda d: 2_000.0 if d.weekday() >= 5 else 1_000.0)
    found = habits(h, INCOME, purchases)
    assert math.exp(found.weekend_lift) == pytest.approx(2.0)

    h, purchases = _history(lambda d: 3_000.0 if d.day <= 7 else 1_000.0)
    assert habits(h, INCOME, purchases).payday_lift > math.log(2.5)


def test_one_huge_purchase_does_not_make_a_weekend_spender() -> None:
    # Steady 1,000 a day, plus one 200,000 purchase on a Saturday.
    h, purchases = _history(lambda d: 201_000.0 if d == date(2026, 7, 4) else 1_000.0)
    found = habits(h, INCOME, purchases)
    assert math.exp(found.weekend_lift) < 1.2  # capped at three times the usual purchase
    assert found.big_purchases > 0.5  # but it is a big one-off purchase


def test_missing_income_and_short_history() -> None:
    h, purchases = _history(lambda d: 1_000.0)
    found = habits(h, {}, purchases)
    assert found.savings_rate is None and found.overspend_months is None
    assert found.fixed_share == 0.0 and found.weekend_lift is not None

    short = History(h.daily, h.paydays, H_START, H_START + timedelta(days=30))
    assert habits(short, INCOME, purchases) is None
    assert habits(h, INCOME, purchases[:5]).big_purchases is None  # too few purchases to judge


def test_complete_months_skip_partial_ones() -> None:
    assert complete_months(date(2026, 6, 15), date(2026, 9, 10)) == [(2026, 7), (2026, 8)]
    assert complete_months(date(2026, 6, 1), date(2026, 6, 30)) == [(2026, 6)]


def test_overspending_months_are_counted() -> None:
    h, purchases = _history(lambda d: 4_000.0 if d.month == 7 else 1_000.0)
    assert habits(h, INCOME, purchases).overspend_months == pytest.approx(0.25)  # July only


# ---- clustering, naming and matching ------------------------------------------------------------------

def test_kmeans_silhouette_and_rand_index_on_clear_blobs() -> None:
    rng = np.random.default_rng(1)
    truth = np.repeat([0, 1, 2], 40)
    x = np.array([[0, 0], [6, 0], [0, 6]])[truth] + rng.normal(0, 0.5, (120, 2))
    _, labels, _ = kmeans(x, 3, rng, restarts=5)
    assert adjusted_rand(truth, labels) == pytest.approx(1.0)
    assert silhouette(x, labels) > 0.7
    assert adjusted_rand(truth, rng.permutation(truth)) < 0.1


def test_clusters_are_named_after_their_strongest_habit_once_each() -> None:
    centres = np.zeros((4, len(FEATURES)))
    centres[0, FEATURES.index("payday_lift")] = 2.0
    centres[1, FEATURES.index("payday_lift")] = 1.0  # also payday, but weaker: gets its next habit
    centres[1, FEATURES.index("treats_share")] = 0.8
    centres[2, FEATURES.index("savings_rate")] = -1.5
    names = name_clusters(centres)  # cluster 3 stands out on nothing
    assert names == ["payday", "lifestyle", "stretched", "balanced"]


def _toy_model() -> Model:
    n = len(FEATURES)
    saver = [0.0] * n
    saver[FEATURES.index("savings_rate")] = 1.5
    spender = [0.0] * n
    spender[FEATURES.index("treats_share")] = 1.5
    return from_dict({"features": list(FEATURES), "mean": [0.0] * n, "std": [1.0] * n,
                      "typical": {f: 0.0 for f in FEATURES}, "info": {},
                      "types": [{"key": "steady_saver", "centre": saver}, {"key": "lifestyle", "centre": spender}]})


def _habits(**values) -> object:
    from finai.personality.features import Habits

    base = dict.fromkeys(FEATURES, 0.0) | {"months": 4, "days": 120}
    return Habits(**(base | values))


def test_matching_picks_the_nearest_type_and_explains_it() -> None:
    model = _toy_model()
    m = model.match(_habits(savings_rate=1.4))
    assert m.key == "steady_saver" and m.clear and m.runner_up is None
    assert [r.feature for r in m.reasons] == ["savings_rate"]
    assert "You keep" in m.reasons[0].text

    between = model.match(_habits(savings_rate=0.8, treats_share=0.7))
    assert not between.clear and between.runner_up == "lifestyle"


def test_matching_ignores_missing_numbers_and_caps_extremes() -> None:
    model = _toy_model()
    m = model.match(_habits(savings_rate=None, overspend_months=None, treats_share=1.6))
    assert m.key == "lifestyle" and "savings_rate" not in m.used
    assert model.standardise([99.0] + [0.0] * (len(FEATURES) - 1))[0] == CLIP


def test_every_habit_has_a_label_and_a_sentence() -> None:
    for f in FEATURES:
        assert LABELS[f] and describe(f, 0.3, 0.2, 4).endswith(".")
    assert describe("savings_rate", -0.2, 0.1, 4) == "You spend 20% more than comes in, while most people keep about 10%."
    assert describe("weekend_lift", math.log(2.5), math.log(2.0), 4) == \
        "A weekend day costs you 2.5 times as much as a weekday, above the typical 2.0 times."
    # The direction is spelled out: a low share must not read like a high one.
    assert describe("big_purchases", 0.26, 0.58, 4).endswith("well below the typical 58%.")
    assert describe("fixed_share", 0.40, 0.38, 4).endswith("close to the typical 38%.")


# ---- the shipped model and the synthetic population ---------------------------------------------------

def test_shipped_model_loads_and_is_consistent() -> None:
    model = load()
    assert model is not None and model.features == FEATURES
    assert 4 <= len(model.keys) <= 8 and len(set(model.keys)) == len(model.keys)
    assert all(k in KINDS for k in model.keys)
    assert model.info["stability_ari"] > 0.5  # the types come back when retrained on other data
    assert model.info["held_out_silhouette"] > 0.1


def test_planted_habits_show_up_in_the_measured_numbers() -> None:
    from pakledger.generator import Generator
    from pakledger.personas import SALARIED

    def measured(**knobs):
        events = Generator(replace(SALARIED, **knobs), seed=3).generate(START, END)
        h, income, purchases = history_of(events)
        return habits(h, income, purchases)

    plain, payday, weekend = measured(), measured(payday_pull=4.0), measured(weekend_pull=4.0)
    assert payday.payday_lift > plain.payday_lift + 0.3
    assert weekend.weekend_lift > plain.weekend_lift + 0.3
    assert measured(monthly_spend=180_000).savings_rate < plain.savings_rate


# ---- API and assistant ----------------------------------------------------------------------------------

def _demo() -> User:
    with _session_factory()() as session:
        seed_demo(session, today=date.today())
        session.commit()
        return session.scalar(select(User).where(User.email == DEMO_EMAIL))


def test_personality_endpoint_on_the_demo(client) -> None:
    _demo()
    token = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "12345678"}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    p = client.get("/api/insights/personality").json()
    assert p["available"] is True and p["type"]["key"] in KINDS and p["type"]["tip"]
    assert p["habits"] and all(h["text"] for h in p["habits"] + p["reasons"])
    assert len(p["types"]) == p["model"]["k"] and p["model"]["users"] > 100
    assert p["clear"] or p["also_close"]["key"] in KINDS


def test_personality_for_a_new_user_and_privacy(auth_client) -> None:
    p = auth_client.get("/api/insights/personality").json()
    assert p["available"] is False and "two months" in p["note"] and p["type"] is None
    auth_client.headers.pop("Authorization")
    assert auth_client.get("/api/insights/personality").status_code == 401


def test_assistant_tool_on_the_demo(client) -> None:
    user = _demo()
    with _session_factory()() as session:
        out = Toolbox(session, user.id).run("money_personality", {})
    assert out["type"] in {k.name for k in KINDS.values()} and out["tip"] and isinstance(out["why"], list)
