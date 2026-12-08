"""Behaviour insights and proactive coaching: patterns, the weekly summary and nudges."""

from datetime import date, datetime, timedelta

from sqlalchemy import select

from finai.agent import Toolbox
from finai.channels.whatsapp import service
from finai.channels.whatsapp.cloud import FakeCloud
from finai.coaching import BillLine, BudgetLine, GoalLine, History, coach, find_patterns, last_week, nudges, weekly_summary
from finai.coaching.patterns import days_between
from finai.db import _session_factory
from finai.demo import DEMO_EMAIL, seed_demo
from finai.models import User, WhatsAppLink

TODAY = date(2026, 12, 8)  # a Tuesday
END = TODAY - timedelta(days=1)


def _history(spend, days: int = 150, paydays_on: int = 1, rent: float = 0.0) -> History:
    """`spend(d)` -> {slug: amount} for each day of a synthetic history ending yesterday."""
    start = END - timedelta(days=days - 1)
    daily: dict[str, dict[date, float]] = {}
    for d in days_between(start, END):
        for slug, v in spend(d).items():
            if v:
                daily.setdefault(slug, {})[d] = v
        if rent and d.day == 2:
            daily.setdefault("rent", {})[d] = rent
    paydays = [d for d in days_between(start, TODAY) if d.day == paydays_on]
    return History(daily, paydays, start, END, {"dining": "Dining and delivery", "groceries": "Groceries",
                                                 "clothing": "Clothing and shopping"})


def _kinds(h: History) -> dict:
    return {i.kind: i for i in find_patterns(h)}


# ---- patterns ---------------------------------------------------------------------------------------

def test_payday_week_is_found_and_names_where_the_money_goes() -> None:
    h = _history(lambda d: {"groceries": 1000.0, "dining": 1500.0 if d.day <= 7 else 300.0}, rent=40000)
    p = _kinds(h)["payday_week"]
    assert p.tone == "watch" and p.change_pct >= 40
    assert p.category == "dining"
    assert "week after payday" in p.detail and "dining" in p.detail
    # Rent on the 2nd is a fixed payment: it must not make payday look expensive on its own.
    steady = _kinds(_history(lambda d: {"groceries": 1000.0}, rent=40000))
    assert "payday_week" not in steady


def test_weekend_spending_and_its_trend() -> None:
    def spend(d: date) -> dict:
        weekend = d.weekday() >= 5
        late = d > END - timedelta(days=28)
        return {"groceries": 800.0, "dining": (3000.0 if late else 1800.0) if weekend else 200.0}

    k = _kinds(_history(spend))
    assert k["weekend"].tone == "watch" and k["weekend"].change_pct > 100
    assert k["weekend_trend"].title == "Weekend spending is rising"
    assert k["weekend_trend"].figures["recent_per_weekend"] > k["weekend_trend"].figures["before_per_weekend"]


def test_category_rising_and_falling() -> None:
    def spend(d: date) -> dict:
        late = d > END - timedelta(days=28)
        return {"clothing": 900.0 if late else 300.0, "dining": 200.0 if late else 700.0, "groceries": 1000.0}

    k = {(i.kind, i.category): i for i in find_patterns(_history(spend))}
    assert k[("category_rising", "clothing")].tone == "watch"
    assert k[("category_falling", "dining")].tone == "good"
    assert ("category_rising", "groceries") not in k and ("category_falling", "groceries") not in k


def test_steady_spending_has_no_patterns_and_short_history_none_at_all() -> None:
    assert find_patterns(_history(lambda d: {"groceries": 1000.0, "dining": 500.0})) == []
    assert find_patterns(_history(lambda d: {"dining": 5000.0 if d.weekday() >= 5 else 100.0}, days=20)) == []


def test_patterns_are_ranked_by_effect_on_the_month() -> None:
    def spend(d: date) -> dict:
        return {"groceries": 1000.0, "dining": (4000.0 if d.weekday() >= 5 else 300.0) + (300.0 if d.day <= 7 else 0.0)}

    found = find_patterns(_history(spend))
    effects = [abs(i.monthly_effect) for i in found]
    assert effects == sorted(effects, reverse=True)
    assert found[0].kind == "weekend"


# ---- weekly summary -------------------------------------------------------------------------------------

def test_last_week_is_the_previous_monday_to_sunday() -> None:
    assert last_week(date(2026, 12, 8)) == (date(2026, 11, 30), date(2026, 12, 6))
    assert last_week(date(2026, 12, 7)) == (date(2026, 11, 30), date(2026, 12, 6))  # Monday
    assert last_week(date(2026, 12, 13)) == (date(2026, 11, 30), date(2026, 12, 6))  # Sunday


def test_weekly_summary_has_three_lines_change_win_watch() -> None:
    start, end = last_week(TODAY)

    def spend(d: date) -> dict:
        in_week = start <= d <= end
        return {"groceries": 1000.0, "dining": 300.0 if in_week else 800.0, "clothing": 2500.0 if in_week else 400.0}

    h = _history(spend)
    budgets = [BudgetLine("Clothing and shopping", "clothing", "likely_over", 15000, 12000, 18000, 300, 23)]
    w = weekly_summary(h, TODAY, find_patterns(h), budgets, [], [], 0)
    assert len(w.lines) == 3
    assert w.changed.startswith("Last week (30 Nov-6 Dec) you spent Rs 26,600")
    assert "clothing and shopping" in w.changed
    assert w.win == "Win: dining and delivery was Rs 3,500 lower than a usual week."
    assert w.watch.startswith("Watch: Clothing and shopping is heading for Rs 18,000") and "Rs 300 a day" in w.watch


def test_weekly_summary_falls_back_to_bills_and_goals() -> None:
    h = _history(lambda d: {"groceries": 1000.0})
    bills = [BillLine("K-Electric", 6500, TODAY + timedelta(days=2)), BillLine("PTCL", 3000, TODAY + timedelta(days=5)),
             BillLine("Far away", 999, TODAY + timedelta(days=20))]
    w = weekly_summary(h, TODAY, [], [], bills, [GoalLine("Hajj", True)], 0)
    assert w.win == "Win: you are on track for your Hajj goal."
    assert w.watch == "Watch: 2 bills are due this week, Rs 9,500 in all (K-Electric, PTCL)."


def test_weekly_summary_without_any_data_is_none() -> None:
    empty = History({}, [], TODAY, END)
    assert weekly_summary(empty, TODAY, [], [], [], [], 0) is None


# ---- nudges ---------------------------------------------------------------------------------------------

def _payday_and_weekend_history() -> History:
    return _history(lambda d: {"groceries": 1000.0,
                               "dining": (1500.0 if d.day <= 7 else 300.0) + (2500.0 if d.weekday() >= 5 else 0.0)})


def test_payday_nudge_when_salary_just_arrived() -> None:
    h = _payday_and_weekend_history()
    on_payday = [n for n in nudges(h, date(2026, 12, 2), find_patterns(h), [], []) if n.kind == "payday"]
    assert len(on_payday) == 1 and on_payday[0].key == "nudge:payday:2026-12-01"
    assert "salary came in" in on_payday[0].text and "dining" in on_payday[0].text
    assert not [n for n in nudges(h, date(2026, 12, 10), find_patterns(h), [], []) if n.kind == "payday"]


def test_weekend_nudge_only_on_friday_and_saturday() -> None:
    h = _payday_and_weekend_history()
    pats = find_patterns(h)
    friday, saturday, tuesday = date(2026, 12, 11), date(2026, 12, 12), date(2026, 12, 8)
    keys = [n.key for n in nudges(h, friday, pats, [], []) if n.kind == "weekend"]
    assert keys == ["nudge:weekend:2026-12-12"]
    assert [n.key for n in nudges(h, saturday, pats, [], []) if n.kind == "weekend"] == keys  # same weekend, same key
    assert not [n for n in nudges(h, tuesday, pats, [], []) if n.kind == "weekend"]


def test_budget_and_bill_nudges_come_first_when_money_is_at_risk() -> None:
    h = _history(lambda d: {"groceries": 1000.0})
    budgets = [BudgetLine("Groceries", "groceries", "likely_over", 20000, 15000, 23000, 333.33, 15),
               BudgetLine("Dining and delivery", "dining", "on_track", 8000, 1000, 6000, 466, 15)]
    bills = [BillLine("K-Electric", 6500, TODAY + timedelta(days=1)), BillLine("SSGC", 2500, TODAY + timedelta(days=3))]
    out = nudges(h, TODAY, [], budgets, bills)
    assert [n.kind for n in out] == ["budget", "bills"]
    assert out[0].level == "warning" and "Keep to Rs 333 a day for the next 15 days" in out[0].text
    assert out[1].text.startswith("2 bills are due in the next three days, Rs 9,000 in all")


# ---- on the demo account: API, the assistant's tools and WhatsApp --------------------------------------------

def _demo(today: date) -> User:
    with _session_factory()() as session:
        seed_demo(session, today=today)
        session.commit()
        return session.scalar(select(User).where(User.email == DEMO_EMAIL))


def test_coaching_endpoints_on_the_demo(client) -> None:
    _demo(date.today())
    token = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "12345678"}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"

    p = client.get("/api/insights/patterns").json()
    assert p["enough_history"] is True and p["days_of_history"] > 100
    assert all(i["tone"] in ("watch", "good", "info") and i["detail"] for i in p["patterns"])

    w = client.get("/api/coaching/weekly").json()
    assert len(w["lines"]) == 3 and w["lines"][1].startswith("Win:") and w["lines"][2].startswith("Watch:")
    assert date.fromisoformat(w["end"]).weekday() == 6

    n = client.get("/api/coaching/nudges")
    assert n.status_code == 200 and all(x["level"] in ("warning", "heads_up") for x in n.json())


def test_coaching_is_private_and_empty_for_a_new_user(auth_client) -> None:
    p = auth_client.get("/api/insights/patterns").json()
    assert p == {"days_of_history": 0, "enough_history": False, "note": p["note"], "patterns": []} and p["note"]
    assert auth_client.get("/api/coaching/weekly").json() is None
    assert auth_client.get("/api/coaching/nudges").json() == []
    auth_client.headers.pop("Authorization")
    assert auth_client.get("/api/insights/patterns").status_code == 401


def test_assistant_tools_on_the_demo(client) -> None:
    user = _demo(date.today())
    with _session_factory()() as session:
        box = Toolbox(session, user.id)
        pats = box.run("spending_patterns", {})
        week = box.run("weekly_summary", {})
    assert pats["days_of_history"] > 100 and isinstance(pats["patterns"], list)
    assert len(week["summary"]) == 3 and isinstance(week["right_now"], list)


def test_whatsapp_sends_the_weekly_summary_once(client) -> None:
    user = _demo(date.today())
    cloud = FakeCloud()
    with _session_factory()() as session:
        session.add(WhatsAppLink(user_id=user.id, wa_id="923001234567", alerts=True, alerts_sent=[],
                                 last_inbound_at=datetime.now(service.UTC)))
        session.commit()
        service.send_alerts(session, cloud)
        weekly = [m for m in cloud.sent if m.get("text", "").startswith("Your week with FinAI\n")]
        assert len(weekly) == 1 and weekly[0]["text"].count("\n") == 3
        before = len(cloud.sent)
        service.send_alerts(session, cloud)
        assert len(cloud.sent) == before  # nothing new, nothing sent twice
