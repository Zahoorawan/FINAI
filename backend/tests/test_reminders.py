"""Milestone 11: reminders. The store, the API, WhatsApp delivery with Done/Snooze, and the assistant tool."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from finai.agent import Toolbox, ToolError
from finai.auth.service import register
from finai.channels.whatsapp import service
from finai.db import _session_factory
from finai.models import Reminder, User
from finai.reminders import ReminderError, local, reminders, snooze_choices, step, zone

from .test_whatsapp import ME, _link, wa_app  # noqa: F401  (fixture)

NOW = datetime(2026, 12, 9, 6, 0, tzinfo=UTC)  # 11:00 am in Karachi


@pytest.fixture
def people(client):
    with _session_factory()() as session:
        me = register(session, "me@example.com", "a long password", "Me")
        other = register(session, "other@example.com", "a long password", "Other")
        session.commit()
        yield session, me, other


def _at(day: int, hour: int, month: int = 12, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, 0, tzinfo=zone())


# ---- the store ------------------------------------------------------------------------------------------


def test_a_one_off_reminder_goes_from_upcoming_to_due_to_done(people) -> None:
    session, me, _ = people
    store = reminders(session, me.id)
    r = store.create("Pay the electricity bill", _at(10, 9), amount=Decimal("6000"), now=NOW)
    assert store.view(r, NOW).state == "upcoming"
    later = NOW + timedelta(days=1)
    assert [v.reminder.id for v in store.due(later)] == [r.id]
    assert store.view(r, later).label == "Pay the electricity bill (Rs 6,000)"
    assert store.done(r.id, later).state == "done"
    assert store.due(later) == []
    assert store.list(later)[-1].state == "done"


def test_a_monthly_reminder_moves_on_and_keeps_its_day(people) -> None:
    session, me, _ = people
    store = reminders(session, me.id)
    r = store.create("Pay rent", _at(31, 9), repeat="monthly", now=NOW)
    after = local(store.done(r.id, NOW + timedelta(days=23)).when)
    assert (after.month, after.day, after.hour) == (1, 31, 9)
    feb = local(step(r.due_at, "monthly", r.month_day))
    assert (feb.month, feb.day) == (2, 28)  # clamped to the short month...
    mar = local(step(step(r.due_at, "monthly", r.month_day), "monthly", r.month_day))
    assert (mar.month, mar.day) == (3, 31)  # ...and back to the 31st after it


def test_snooze_moves_the_time_and_update_starts_afresh(people) -> None:
    session, me, _ = people
    store = reminders(session, me.id)
    r = store.create("Call the bank", _at(9, 11), now=NOW)  # due right now
    v = store.snooze(r.id, snooze_choices(NOW)["tomorrow"], NOW)
    assert v.state == "upcoming" and local(v.when).hour == 9 and local(v.when).day == 10
    with pytest.raises(ReminderError):
        store.snooze(r.id, NOW - timedelta(minutes=5), NOW)
    store.update(r.id, {"text": "Call the bank about the card", "due_at": _at(12, 15)}, NOW)
    assert r.snoozed_until is None and r.text == "Call the bank about the card"


def test_past_times_and_bad_input_are_refused(people) -> None:
    session, me, _ = people
    store = reminders(session, me.id)
    with pytest.raises(ReminderError, match="already passed"):
        store.create("Too late", _at(1, 9), now=NOW)
    weekly = store.create("Top up", _at(1, 9), repeat="weekly", now=NOW)
    assert weekly.due_at > NOW  # a repeating one rolls forward instead
    for bad in ({"text": "  "}, {"text": "x", "repeat": "yearly"}, {"text": "x", "amount": Decimal("-5")}):
        with pytest.raises(ReminderError):
            store.create(bad["text"], _at(20, 9), repeat=bad.get("repeat", "none"), amount=bad.get("amount"), now=NOW)


def test_one_user_cannot_touch_anothers_reminder(people) -> None:
    session, me, other = people
    r = reminders(session, me.id).create("Mine", _at(20, 9), now=NOW)
    theirs = reminders(session, other.id)
    assert theirs.list(NOW) == []
    for act in (lambda: theirs.done(r.id), lambda: theirs.delete(r.id), lambda: theirs.update(r.id, {"text": "x"})):
        with pytest.raises(LookupError):
            act()


# ---- the API --------------------------------------------------------------------------------------------


def test_the_reminders_api(auth_client, client) -> None:
    soon = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    made = auth_client.post("/api/reminders", json={"text": "Pay Netflix", "due_at": soon, "repeat": "monthly",
                                                    "amount": "1100"})
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["state"] == "upcoming" and body["repeat_text"] == "every month" and Decimal(body["amount"]) == 1100
    rid = body["id"]
    assert [r["id"] for r in auth_client.get("/api/reminders").json()] == [rid]
    changed = auth_client.patch(f"/api/reminders/{rid}", json={"text": "Pay Netflix and Spotify"}).json()
    assert changed["text"] == "Pay Netflix and Spotify"
    snoozed = auth_client.post(f"/api/reminders/{rid}/snooze", json={"choice": "tomorrow"}).json()
    assert snoozed["snoozed"] is True
    done = auth_client.post(f"/api/reminders/{rid}/done").json()
    assert done["state"] == "upcoming" and done["snoozed"] is False  # monthly: moved to next month
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert auth_client.post("/api/reminders", json={"text": "x", "due_at": past}).status_code == 422
    assert auth_client.delete(f"/api/reminders/{rid}").status_code == 204
    assert auth_client.post(f"/api/reminders/{uuid.uuid4()}/done").status_code == 404
    del auth_client.headers["Authorization"]
    assert auth_client.get("/api/reminders").status_code == 401


# ---- WhatsApp -------------------------------------------------------------------------------------------


def _mine(session) -> User:
    return session.scalar(select(User).where(User.email == "sana@example.com"))


def test_due_reminders_go_to_whatsapp_once_with_buttons(wa_app) -> None:  # noqa: F811
    h = wa_app
    _link(h)
    with _session_factory()() as session:
        user = _mine(session)
        now = datetime.now(UTC)
        r = reminders(session, user.id).create("Pay rent", now - timedelta(minutes=1), amount=Decimal("45000"), now=now)
        late = reminders(session, user.id).create("Old one", now + timedelta(minutes=1), now=now)
        late.due_at = now - timedelta(days=2)  # a server that was off: not sent
        session.commit()
        assert service.send_reminders(session, h.cloud, now=now) == 1
        msg = h.last()
        assert msg["type"] == "buttons" and msg["text"] == "Reminder: Pay rent (Rs 45,000)"
        assert msg["buttons"] == [(f"rem:{r.id}:d", "Done"), (f"rem:{r.id}:s", "Snooze 1 hour")]
        assert service.send_reminders(session, h.cloud, now=now) == 0  # not twice
        rid = r.id

    h.button(f"rem:{rid}:s")
    assert h.last()["text"].startswith("Snoozed: I will remind you again")
    with _session_factory()() as session:
        snoozed = session.get(Reminder, rid)
        assert snoozed.snoozed_until is not None
        assert service.send_reminders(session, h.cloud, now=snoozed.snoozed_until + timedelta(minutes=1)) == 1

    h.button(f"rem:{rid}:d")
    assert h.last()["text"] == "Done: Pay rent."
    with _session_factory()() as session:
        assert session.get(Reminder, rid).done_at is not None
    h.button(f"rem:{uuid.uuid4()}:d")
    assert h.last()["text"] == "That reminder was deleted."


def test_outside_the_window_reminders_need_a_template(wa_app) -> None:  # noqa: F811
    h = wa_app
    _link(h)
    with _session_factory()() as session:
        user = _mine(session)
        later = datetime.now(UTC) + timedelta(hours=30)
        reminders(session, user.id).create("Renew car insurance", later - timedelta(minutes=1), repeat="weekly",
                                           now=later)
        session.commit()
        assert service.send_reminders(session, h.cloud, now=later) == 0
        assert service.send_reminders(session, h.cloud, template="finai_alert", now=later) == 1
        assert h.last() == {"to": ME, "type": "template", "name": "finai_alert",
                            "params": ["Reminder: Renew car insurance"]}


# ---- the assistant --------------------------------------------------------------------------------------


def test_the_assistant_proposes_then_sets_a_reminder(people) -> None:
    session, me, _ = people
    box = Toolbox(session, me.id, local(datetime.now(UTC)).date())
    tomorrow = (local(datetime.now(UTC)) + timedelta(days=1)).date().isoformat()
    clean, summary = box.propose("set_reminder", {"text": "Pay the gas bill", "when": tomorrow, "amount": 2500})
    assert summary == "Remind you: Pay the gas bill (Rs 2,500), tomorrow at 9:00 am"
    assert clean["repeat"] == "none" and Decimal(clean["amount"]) == 2500 and clean["when"].startswith(f"{tomorrow}T09:00")
    made = box.apply("set_reminder", clean)
    r = session.get(Reminder, uuid.UUID(made["reminder_id"]))
    assert r.created_via == "assistant" and r.text == "Pay the gas bill"
    listed = box.run("list_reminders", {})["reminders"]
    assert listed[0]["what"] == "Pay the gas bill (Rs 2,500)" and listed[0]["due_now"] is False
    with pytest.raises(ToolError, match="passed"):
        box.propose("set_reminder", {"text": "x", "when": "2020-01-01 09:00"})
    with pytest.raises(ToolError):
        box.propose("set_reminder", {"text": "x", "when": tomorrow, "repeat": "hourly"})
