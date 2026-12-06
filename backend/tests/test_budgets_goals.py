"""Milestone 5: budgets with early warnings, savings goals and what-if."""

from datetime import date, timedelta

from finai.budgets import assess, chance_over, classify, month_shape, suggest_limit
from finai.db import _session_factory
from finai.demo import seed_demo
from finai.goals import GoalInput, Scenario, project, share_surplus, what_if

TODAY = date(2026, 12, 6)


# ---- budgets: pure parts ---------------------------------------------------------------

def _rent_and_food(months: int = 4, end: date = TODAY) -> dict[date, float]:
    """Rent of 20,000 on the 3rd and 500 of food every day."""
    out = {}
    d = end - timedelta(days=30 * months)
    while d <= end:
        out[d] = 500.0 + (20_000.0 if d.day == 3 else 0.0)
        d += timedelta(days=1)
    return out


def test_month_shape_follows_the_categorys_own_pattern() -> None:
    shape = month_shape(_rent_and_food(), TODAY.replace(day=1))
    # by day 3 most of the month is usually spent (the rent), not 3/31 of it
    assert shape[2] > 0.5
    assert shape[29] > 0.95
    assert all(a <= b for a, b in zip(shape, shape[1:]))
    assert month_shape({}, TODAY.replace(day=1))[14] == 0.5


def test_paying_rent_early_is_not_ahead_of_pace() -> None:
    a = assess(_rent_and_food(), limit=37_000, today=TODAY)
    assert a.spent == 20_000 + 6 * 500
    assert a.expected_by_today > 20_000
    assert a.state == "on_track"


def test_overspending_is_flagged_before_the_limit_is_passed() -> None:
    daily = _rent_and_food()
    a = assess(daily, limit=30_000, today=TODAY)  # usual month is about 35,000
    assert a.spent < 30_000
    assert a.state == "likely_over"
    assert assess(daily, limit=22_000, today=TODAY).state == "over"


def test_chance_and_states() -> None:
    assert chance_over(100, 150, 150) == 1.0
    assert 0.45 < chance_over(100, 100, 120) < 0.55
    assert classify(50, 100, 50, 0.1) == "on_track"
    assert classify(50, 100, 50, 0.5) == "watch"
    assert classify(50, 100, 30, 0.1) == "watch"  # well ahead of the usual pace
    assert classify(50, 100, 50, 0.8) == "likely_over"
    assert classify(101, 100, 50, 0.0) == "over"


def test_suggested_limits_are_rounded_up() -> None:
    assert suggest_limit([8_120, 9_400, 7_300]) == 9_000  # median 8,120 plus 5%, up to the next 500
    assert suggest_limit([1_230, 1_510, 990]) == 1_300
    assert suggest_limit([24_500, 24_500, 24_500]) == 26_000
    assert suggest_limit([100, 200, 0]) is None


# ---- goals: pure parts -----------------------------------------------------------------

GOAL = GoalInput(target=300_000, saved=60_000, target_date=date(2027, 12, 1), monthly_saving=20_000)


def test_goal_projection() -> None:
    p = project(GOAL, TODAY)
    assert p.remaining == 240_000
    assert p.months_to_go == 12
    assert p.completion == TODAY + timedelta(days=365)
    assert p.on_track is False  # one week late
    assert 20_000 < p.needed_per_month < 21_000
    assert project(GoalInput(100, 100, TODAY, 0), TODAY).completion == TODAY
    assert project(GoalInput(100, 0, TODAY + timedelta(days=90), 0), TODAY).completion is None


def test_what_if_side_by_side() -> None:
    results = what_if(
        GOAL,
        [Scenario("as now"), Scenario("less food", {"dining": 5_000}), Scenario("more", extra=10_000),
         Scenario("too much", {"dining": 50_000})],
        {"dining": 8_000},
        TODAY,
    )
    now, food, more, capped = results
    assert now.days_sooner == 0 and now.added_per_month == 0
    assert food.added_per_month == 5_000 and food.days_sooner > 60
    assert more.monthly_saving == 30_000 and more.on_track
    assert capped.added_per_month == 8_000  # cannot cut more than the category costs


def test_surplus_is_shared_between_open_goals() -> None:
    assert share_surplus(30_000, [100, 0, 50]) == [15_000, 0, 15_000]
    assert share_surplus(-5_000, [100]) == [0]


# ---- API ---------------------------------------------------------------------------------

def _demo(client) -> dict[str, str]:
    with _session_factory()() as session:
        seed_demo(session, today=TODAY)
        session.commit()
    token = client.post("/api/auth/login", json={"email": "test@gmail.com", "password": "12345678"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_budget_endpoints(client) -> None:
    h = _demo(client)
    seeded = client.get("/api/budgets/status", headers=h).json()
    assert seeded and any(s["state"] == "likely_over" for s in seeded)
    suggestions = client.post("/api/budgets/suggest", headers=h).json()
    assert suggestions and all(s["monthly_limit"] % 100 == 0 for s in suggestions)

    created = client.post("/api/budgets", json={"category_slug": None, "monthly_limit": "250000"}, headers=h)
    assert created.status_code == 201 and created.json()["category_name"] == "All spending"
    bid = created.json()["id"]
    again = client.post("/api/budgets", json={"monthly_limit": "260000"}, headers=h).json()
    assert again["id"] == bid  # one overall budget, updated in place
    assert float(client.patch(f"/api/budgets/{bid}", json={"monthly_limit": "270000"}, headers=h).json()["monthly_limit"]) == 270000
    status = {s["id"]: s for s in client.get("/api/budgets/status", headers=h).json()}
    assert status[bid]["spent"] > 0 and status[bid]["days_left"] >= 0
    assert client.post("/api/budgets", json={"category_slug": "salary", "monthly_limit": "1"}, headers=h).status_code == 422
    assert client.delete(f"/api/budgets/{bid}", headers=h).status_code == 204


def test_goal_endpoints(client) -> None:
    h = _demo(client)
    seeded = client.get("/api/goals", headers=h).json()
    assert len(seeded) == 2
    savings = client.get("/api/goals/savings", headers=h).json()
    assert savings["months_used"] == 3 and savings["categories"]

    goal = client.post("/api/goals", json={"name": "New phone", "target_amount": "90000", "target_date": "2027-06-30",
                                           "starting_amount": "10000"}, headers=h).json()
    assert goal["saved"] == 10_000 and goal["remaining"] == 80_000
    after = client.post(f"/api/goals/{goal['id']}/contributions", json={"amount": "5000"}, headers=h).json()
    assert after["saved"] == 15_000 and len(after["contributions"]) == 1
    assert client.post(f"/api/goals/{goal['id']}/contributions", json={}, headers=h).status_code == 422

    top = savings["categories"][0]["slug"]
    w = client.post(f"/api/goals/{goal['id']}/what-if", headers=h, json={"scenarios": [
        {"extra": 0}, {"cuts": [{"category_slug": top, "amount": 3000}]}, {"extra": 10000}]}).json()
    labels = [s["label"] for s in w["scenarios"]]
    assert labels[0] == "As now" and labels[1].startswith("Spend Rs 3,000 less on")
    assert w["scenarios"][2]["days_sooner"] is None or w["scenarios"][2]["days_sooner"] >= 0

    renamed = client.patch(f"/api/goals/{goal['id']}", json={"name": "Phone"}, headers=h).json()
    assert renamed["name"] == "Phone"
    assert client.delete(f"/api/goals/{goal['id']}", headers=h).status_code == 204
    assert client.get(f"/api/goals/{goal['id']}", headers=h).status_code == 404


def test_goals_are_private(auth_client) -> None:
    assert auth_client.get("/api/goals").json() == []
    assert auth_client.get("/api/budgets/status").json() == []
    missing = "00000000-0000-0000-0000-000000000000"
    assert auth_client.post(f"/api/goals/{missing}/what-if", json={"scenarios": [{}]}).status_code == 404
    assert auth_client.patch(f"/api/budgets/{missing}", json={"monthly_limit": "5"}).status_code == 404
