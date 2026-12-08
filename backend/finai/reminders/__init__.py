"""Reminders the user sets for themself: once, or every day, week or month (milestone 11).

`reminders(session, user_id)` is the per-user store. A reminder is *due* from its time until the user
marks it done: a one-off one is then finished, a repeating one moves to its next time. Snoozing pushes
only the current time back. Times are kept in UTC and shown in the server's time zone (`timezone`
setting, Asia/Karachi by default). The web app shows due reminders; WhatsApp sends each due time once
(`finai.channels.whatsapp.service.send_reminders`).
"""

from __future__ import annotations

import calendar
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.config import get_settings
from finai.models import Reminder

REPEATS = ("none", "daily", "weekly", "monthly")
REPEAT_TEXT = {"none": "", "daily": "every day", "weekly": "every week", "monthly": "every month"}
MAX_TEXT = 200
DONE_SHOWN = 20  # finished reminders listed, newest first
LATE_GRACE = timedelta(minutes=2)  # a one-off time this far in the past still counts as "now"


class ReminderError(ValueError):
    """A reminder that cannot be saved as asked; the message is for the user."""


@lru_cache(maxsize=4)
def _zone(name: str) -> ZoneInfo:
    return ZoneInfo(name)


def zone() -> ZoneInfo:
    return _zone(get_settings().timezone)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def local(dt: datetime) -> datetime:
    return dt.astimezone(zone())


def aware(dt: datetime) -> datetime:
    """A time without a zone is read as the server's local time."""
    return dt.replace(tzinfo=zone()) if dt.tzinfo is None else dt


def when_text(dt: datetime, now: datetime | None = None) -> str:
    """'today at 9:00 am', 'tomorrow at 6:30 pm', 'Mon 15 Dec at 9:00 am' in local time."""
    t, today = local(dt), local(now or utcnow()).date()
    clock = t.strftime("%I:%M %p").lstrip("0").lower()
    if t.date() == today:
        return f"today at {clock}"
    if t.date() == today + timedelta(days=1):
        return f"tomorrow at {clock}"
    if t.date() == today - timedelta(days=1):
        return f"yesterday at {clock}"
    day = f"{t:%a} {t.day} {t:%b}" + (f" {t.year}" if t.year != today.year else "")
    return f"{day} at {clock}"


def rs(amount: Decimal | float) -> str:
    return f"Rs {float(amount):,.0f}"


def step(due: datetime, repeat: str, month_day: int | None) -> datetime:
    """The next time after `due` for a repeating reminder, at the same local clock time."""
    t = local(due)
    if repeat == "daily":
        return (t + timedelta(days=1)).astimezone(timezone.utc)
    if repeat == "weekly":
        return (t + timedelta(days=7)).astimezone(timezone.utc)
    if repeat == "monthly":
        y, m = (t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)
        day = min(month_day or t.day, calendar.monthrange(y, m)[1])
        return t.replace(year=y, month=m, day=day).astimezone(timezone.utc)
    raise ValueError(repeat)


def next_after(due: datetime, repeat: str, month_day: int | None, after: datetime) -> datetime:
    """The first time of a repeating reminder later than `after` (skipping any that were missed)."""
    for _ in range(5000):
        if due > after:
            return due
        due = step(due, repeat, month_day)
    raise ReminderError("That repeat is too far in the past")


@dataclass(frozen=True)
class ReminderView:
    reminder: Reminder
    when: datetime  # when it is (or was) due: the snoozed time if snoozed
    state: str  # due, upcoming, done

    @property
    def label(self) -> str:
        r = self.reminder
        return r.text + (f" ({rs(r.amount)})" if r.amount else "")

    def describe(self, now: datetime | None = None) -> str:
        """'Pay rent (Rs 45,000), Mon 1 Dec at 9:00 am, every month'."""
        repeat = REPEAT_TEXT[self.reminder.repeat]
        return f"{self.label}, {when_text(self.when, now)}" + (f", {repeat}" if repeat else "")


class Reminders:
    def __init__(self, session: Session, user_id: uuid.UUID) -> None:
        self._s = session
        self._user_id = user_id

    # -- reading

    def view(self, r: Reminder, now: datetime | None = None) -> ReminderView:
        now = now or utcnow()
        when = r.snoozed_until or r.due_at
        state = "done" if r.done_at else "due" if when <= now else "upcoming"
        return ReminderView(r, when, state)

    def get(self, reminder_id: uuid.UUID) -> Reminder:
        r = self._s.get(Reminder, reminder_id)
        if r is None or r.user_id != self._user_id:
            raise LookupError("reminder")
        return r

    def list(self, now: datetime | None = None, include_done: bool = True) -> list[ReminderView]:
        """Due ones first (oldest first), then upcoming by time, then recently finished ones."""
        now = now or utcnow()
        views = [self.view(r, now) for r in self._s.scalars(select(Reminder).where(Reminder.user_id == self._user_id))]
        open_ = sorted((v for v in views if v.state != "done"), key=lambda v: (v.state != "due", v.when))
        done = sorted((v for v in views if v.state == "done"), key=lambda v: v.reminder.done_at, reverse=True)
        return open_ + (done[:DONE_SHOWN] if include_done else [])

    def due(self, now: datetime | None = None) -> list[ReminderView]:
        return [v for v in self.list(now, include_done=False) if v.state == "due"]

    # -- writing

    def create(self, text: str, due_at: datetime, repeat: str = "none", amount: Decimal | None = None,
               via: str = "web", now: datetime | None = None) -> Reminder:
        now = now or utcnow()
        text, due_at = self._clean(text, repeat, amount), aware(due_at).astimezone(timezone.utc)
        month_day = local(due_at).day if repeat == "monthly" else None
        if repeat == "none" and due_at < now - LATE_GRACE:
            raise ReminderError("That time has already passed. Pick a time in the future.")
        if repeat != "none" and due_at < now - LATE_GRACE:
            due_at = next_after(due_at, repeat, month_day, now)
        r = Reminder(user_id=self._user_id, text=text, amount=amount, due_at=due_at, repeat=repeat,
                     month_day=month_day, created_via=via)
        self._s.add(r)
        self._s.flush()
        return r

    def update(self, reminder_id: uuid.UUID, changes: dict, now: datetime | None = None) -> Reminder:
        """Change text, time, repeat or amount. The reminder starts afresh: not done, not snoozed."""
        now = now or utcnow()
        r = self.get(reminder_id)
        text = changes.get("text", r.text)
        repeat = changes.get("repeat", r.repeat)
        amount = changes["amount"] if "amount" in changes else r.amount
        due_at = aware(changes["due_at"]).astimezone(timezone.utc) if changes.get("due_at") else r.due_at
        r.text = self._clean(text, repeat, amount)
        if repeat == "none" and changes.get("due_at") and due_at < now - LATE_GRACE:
            raise ReminderError("That time has already passed. Pick a time in the future.")
        r.month_day = local(due_at).day if repeat == "monthly" else None
        if repeat != "none" and due_at < now - LATE_GRACE:
            due_at = next_after(due_at, repeat, r.month_day, now)
        r.repeat, r.amount, r.due_at = repeat, amount, due_at
        r.snoozed_until = r.done_at = r.notified_for = None
        self._s.flush()
        return r

    def done(self, reminder_id: uuid.UUID, now: datetime | None = None) -> ReminderView:
        """A one-off reminder is finished; a repeating one moves to its next time after now."""
        now = now or utcnow()
        r = self.get(reminder_id)
        if r.repeat == "none":
            r.done_at = r.done_at or now
        else:
            r.due_at = next_after(r.due_at, r.repeat, r.month_day, max(now, r.due_at))
        r.snoozed_until = None
        self._s.flush()
        return self.view(r, now)

    def snooze(self, reminder_id: uuid.UUID, until: datetime, now: datetime | None = None) -> ReminderView:
        now = now or utcnow()
        r = self.get(reminder_id)
        until = aware(until).astimezone(timezone.utc)
        if r.done_at:
            raise ReminderError("That reminder is already done")
        if until <= now:
            raise ReminderError("Snooze to a time in the future")
        r.snoozed_until = until
        self._s.flush()
        return self.view(r, now)

    def delete(self, reminder_id: uuid.UUID) -> None:
        self._s.delete(self.get(reminder_id))
        self._s.flush()

    @staticmethod
    def _clean(text: str, repeat: str, amount: Decimal | None) -> str:
        text = " ".join((text or "").split())
        if not text:
            raise ReminderError("Say what to remind you about")
        if len(text) > MAX_TEXT:
            raise ReminderError(f"Keep the reminder under {MAX_TEXT} characters")
        if repeat not in REPEATS:
            raise ReminderError("Repeat must be none, daily, weekly or monthly")
        if amount is not None and amount <= 0:
            raise ReminderError("The amount must be more than zero")
        return text


def reminders(session: Session, user_id: uuid.UUID) -> Reminders:
    return Reminders(session, user_id)


def snooze_choices(now: datetime | None = None) -> dict[str, datetime]:
    """The quick snoozes the app and WhatsApp offer: an hour from now, and tomorrow at 9 am."""
    now = now or utcnow()
    tomorrow = (local(now) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    return {"hour": now + timedelta(hours=1), "tomorrow": tomorrow.astimezone(timezone.utc)}


__all__ = ["REPEATS", "REPEAT_TEXT", "ReminderError", "ReminderView", "Reminders", "aware", "local", "next_after",
           "reminders", "rs", "snooze_choices", "step", "utcnow", "when_text", "zone"]
