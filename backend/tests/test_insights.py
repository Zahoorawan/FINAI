"""Milestone 4: forecasts, recurring payments and unusual activity."""

from datetime import date, time, timedelta

from finai.anomalies.detect import Item, find_anomalies
from finai.db import _session_factory
from finai.demo import seed_demo
from finai.forecasting import MovingAverage, Naive, SeasonalNaive, choose, project_month
from finai.forecasting.models import MonthlyProfile, days_between
from finai.recurring.detect import Payment, detect

TODAY = date(2026, 12, 6)


# ---- forecasting ---------------------------------------------------------------------

def _daily(days: int, end: date = TODAY) -> dict[date, float]:
    """A weekly pattern: 1,000 on weekdays, 3,000 on Saturdays."""
    return {d: 3000.0 if d.weekday() == 5 else 1000.0 for d in days_between(end - timedelta(days=days - 1), end)}


def test_baselines_predict_the_obvious() -> None:
    dates = list(_daily(56))
    y = [_daily(56)[d] for d in dates]
    future = days_between(TODAY + timedelta(days=1), TODAY + timedelta(days=7))
    assert Naive().fit(dates, y).predict(future) == [y[-1]] * 7
    weekly = SeasonalNaive().fit(dates, y).predict(future)
    assert weekly == [3000.0 if d.weekday() == 5 else 1000.0 for d in future]
    assert abs(sum(MovingAverage().fit(dates, y).predict(future)) - 7 * sum(y[-28:]) / 28) < 1e-6


def test_short_history_falls_back_to_a_baseline() -> None:
    assert isinstance(choose(10), MovingAverage)
    assert isinstance(choose(3), MovingAverage)  # averages whatever days there are
    assert not isinstance(choose(30), MonthlyProfile)


def test_month_projection_adds_spent_and_forecast() -> None:
    daily = _daily(200)
    p = project_month(daily, TODAY, ("Moving average (28 days)",))
    spent = sum(v for d, v in daily.items() if d >= TODAY.replace(day=1))
    assert p.spent_so_far == spent
    assert p.low <= p.projected_total <= p.high
    assert len(p.days) == 31
    assert all(d.forecast is None for d in p.days[:6]) and all(d.actual is None for d in p.days[6:])
    # cached on the same history
    assert project_month(daily, TODAY, ("Moving average (28 days)",)) is p


def test_month_projection_with_no_history() -> None:
    p = project_month({}, TODAY)
    assert p.spent_so_far == 0 and p.projected_total == 0


# ---- recurring -----------------------------------------------------------------------

def _monthly(key: str, amounts: list[float], start: date = date(2026, 1, 5), category: str = "subscriptions") -> list[Payment]:
    out, d = [], start
    for a in amounts:
        out.append(Payment(d, a, key, key.title(), "debit", category, "card"))
        d = (d.replace(day=1) + timedelta(days=32)).replace(day=start.day)
    return out


def test_detects_monthly_series_next_due_and_price_change() -> None:
    payments = _monthly("netflix", [1100] * 6 + [1300] * 2)
    payments += [Payment(date(2026, 3, d), 300 + d, "pizza", "Pizza", "debit", "dining", "card") for d in (2, 19)]
    found = detect(payments, today=date(2026, 9, 1))
    assert [s.key for s in found] == ["netflix"]
    s = found[0]
    assert s.interval == "monthly"
    assert s.next_due == date(2026, 9, 5)
    assert s.expected_amount == 1300
    assert s.recent_price_change and s.recent_price_change.old == 1100


def test_weekly_series() -> None:
    payments = [Payment(date(2026, 10, 3) + timedelta(days=7 * i), 1500, "milk", "Milk", "debit", "groceries", "cash")
                for i in range(8)]
    (s,) = detect(payments, today=date(2026, 11, 25))
    assert s.interval == "weekly"
    assert abs(s.monthly_amount - 1500 * 52 / 12) < 1e-6


# ---- anomalies -----------------------------------------------------------------------

def _items() -> list[Item]:
    items = []
    for i in range(120):
        d = date(2026, 6, 1) + timedelta(days=i)
        items.append(Item(i, d, time(13, 0), 800 + (i % 7) * 50, "imtiaz", "Imtiaz", "groceries", "a"))
    return items


def test_duplicate_and_large_charge_are_flagged() -> None:
    items = _items()
    items.append(Item("dup", items[-1].day, time(13, 0), items[-1].amount, "imtiaz", "Imtiaz", "groceries", "a"))
    items.append(Item("big", date(2026, 10, 1), time(14, 0), 9000, "imtiaz", "Imtiaz", "groceries", "a"))
    flags = {f.ref: f for f in find_anomalies(items, "rules")}
    assert flags["dup"].reason == "duplicate"
    assert "big" in flags
    assert len(flags) == 2


def test_steady_payments_are_not_flagged() -> None:
    assert find_anomalies(_items(), "rules") == []


# ---- API -----------------------------------------------------------------------------

def _demo_headers(client) -> dict[str, str]:
    with _session_factory()() as session:
        seed_demo(session, today=TODAY)
        session.commit()
    token = client.post("/api/auth/login", json={"email": "test@gmail.com", "password": "12345678"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_insight_endpoints_on_the_demo(client) -> None:
    headers = _demo_headers(client)

    month = client.get("/api/forecast/month", params={"year": 2026, "month": 11}, headers=headers).json()
    assert month["projected_total"] >= month["spent_so_far"] > 0
    assert month["low"] <= month["projected_total"] <= month["high"]
    assert len(month["days"]) == 30
    categories = client.get("/api/forecast/categories", headers=headers).json()
    assert categories and categories[0]["projected_total"] >= categories[-1]["projected_total"]

    bills = client.get("/api/recurring", headers=headers).json()
    labels = {b["label"] for b in bills}
    assert "Netflix" in labels or "Spotify" in labels
    assert all(b["next_due"] >= b["last_date"] for b in bills)
    one = bills[0]["id"]
    changed = client.patch(f"/api/recurring/{one}", json={"status": "dismissed"}, headers=headers).json()
    assert changed["status"] == "dismissed"
    again = {b["id"]: b for b in client.get("/api/recurring", headers=headers).json()}
    assert again[one]["status"] == "dismissed"  # kept across refreshes

    flags = client.get("/api/anomalies", headers=headers).json()
    assert flags, "the demo has a few injected anomalies"
    first = flags[0]
    txn = client.get(f"/api/transactions/{first['transaction']['id']}", headers=headers).json()
    assert txn["anomaly"] == first["detail"]
    client.post(f"/api/anomalies/{first['id']}/dismiss", headers=headers)
    left = client.get("/api/anomalies", headers=headers).json()
    assert first["id"] not in {f["id"] for f in left}
    assert client.get(f"/api/transactions/{first['transaction']['id']}", headers=headers).json()["anomaly"] is None


def test_insights_are_private(auth_client, client) -> None:
    missing = auth_client.patch("/api/recurring/00000000-0000-0000-0000-000000000000", json={"status": "confirmed"})
    assert missing.status_code == 404
    empty = auth_client.get("/api/forecast/month").json()
    assert empty["spent_so_far"] == 0
    assert auth_client.get("/api/recurring").json() == []
    assert auth_client.get("/api/anomalies").json() == []
