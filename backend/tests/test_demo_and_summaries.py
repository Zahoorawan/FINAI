from datetime import date
from decimal import Decimal

from pakledger.generator import Generator

from finai.db import _session_factory
from finai.demo import seed_demo


def test_generator_is_reproducible() -> None:
    a = Generator(seed=3).generate(date(2026, 1, 1), date(2026, 3, 31))
    b = Generator(seed=3).generate(date(2026, 1, 1), date(2026, 3, 31))
    assert [(e.txn_date, e.description, e.amount) for e in a] == [(e.txn_date, e.description, e.amount) for e in b]
    assert any(e.anomaly for e in a)
    assert sum(1 for e in a if e.category == "salary") == 3


def test_demo_account_signs_in_and_has_history(client) -> None:
    with _session_factory()() as session:
        assert seed_demo(session, today=date(2026, 12, 6)) > 200
        session.commit()
    token = client.post("/api/auth/login", json={"email": "test@gmail.com", "password": "12345678"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    months = client.get("/api/summary/months", params={"count": 6}, headers=headers).json()
    assert len(months) == 6
    assert all(Decimal(m["income"]) >= Decimal("185000") for m in months[:-1])  # salary plus money from friends
    daily = client.get("/api/summary/daily", params={"start": "2026-11-01", "end": "2026-11-30"}, headers=headers).json()
    assert len(daily) >= 25
    summary = client.get("/api/summary/month", params={"year": 2026, "month": 11}, headers=headers).json()
    assert "transfer_own" not in {c["slug"] for c in summary["categories"]}
    assert Decimal(summary["income"]) >= Decimal("185000")
