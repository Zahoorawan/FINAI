"""Reminders routes (milestone 11): list, create, change, delete, done and snooze."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, model_validator

from finai.api.deps import CurrentUser, DbSession
from finai.reminders import REPEAT_TEXT, ReminderError, ReminderView, reminders, snooze_choices, utcnow, when_text

router = APIRouter(tags=["reminders"])

Repeat = Literal["none", "daily", "weekly", "monthly"]


class ReminderIn(BaseModel):
    text: str = Field(min_length=1, max_length=200)
    due_at: datetime  # with an offset; without one it is read as the server's local time
    repeat: Repeat = "none"
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)


class ReminderPatch(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=200)
    due_at: datetime | None = None
    repeat: Repeat | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)


class SnoozeIn(BaseModel):
    choice: Literal["hour", "tomorrow"] | None = None
    until: datetime | None = None

    @model_validator(mode="after")
    def one_of(self) -> "SnoozeIn":
        if (self.choice is None) == (self.until is None):
            raise ValueError("Give either choice or until")
        return self


class ReminderOut(BaseModel):
    id: uuid.UUID
    text: str
    amount: Decimal | None
    due_at: datetime  # the next (or only) time
    when: datetime  # when it is due now: the snoozed time if snoozed
    when_text: str  # "today at 9:00 am"
    repeat: str
    repeat_text: str
    state: str  # due, upcoming, done
    snoozed: bool
    done_at: datetime | None
    created_via: str

    @classmethod
    def of(cls, v: ReminderView) -> "ReminderOut":
        r = v.reminder
        return cls(id=r.id, text=r.text, amount=r.amount, due_at=r.due_at, when=v.when, when_text=when_text(v.when),
                   repeat=r.repeat, repeat_text=REPEAT_TEXT[r.repeat], state=v.state, snoozed=r.snoozed_until is not None,
                   done_at=r.done_at, created_via=r.created_via)


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(422, str(exc)) if isinstance(exc, ReminderError) else HTTPException(404, "Reminder not found")


@router.get("/reminders", response_model=list[ReminderOut])
def list_reminders(user: CurrentUser, session: DbSession) -> list[ReminderOut]:
    return [ReminderOut.of(v) for v in reminders(session, user.id).list()]


@router.post("/reminders", response_model=ReminderOut, status_code=201)
def create_reminder(body: ReminderIn, user: CurrentUser, session: DbSession) -> ReminderOut:
    store = reminders(session, user.id)
    try:
        r = store.create(body.text, body.due_at, body.repeat, body.amount, via="web")
    except ReminderError as exc:
        raise _bad(exc) from exc
    session.commit()
    return ReminderOut.of(store.view(r))


@router.patch("/reminders/{reminder_id}", response_model=ReminderOut)
def update_reminder(reminder_id: uuid.UUID, body: ReminderPatch, user: CurrentUser, session: DbSession) -> ReminderOut:
    store = reminders(session, user.id)
    changes = body.model_dump(exclude_unset=True)
    try:
        r = store.update(reminder_id, changes)
    except (ReminderError, LookupError) as exc:
        raise _bad(exc) from exc
    session.commit()
    return ReminderOut.of(store.view(r))


@router.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    try:
        reminders(session, user.id).delete(reminder_id)
    except LookupError as exc:
        raise _bad(exc) from exc
    session.commit()
    return Response(status_code=204)


@router.post("/reminders/{reminder_id}/done", response_model=ReminderOut)
def reminder_done(reminder_id: uuid.UUID, user: CurrentUser, session: DbSession) -> ReminderOut:
    try:
        v = reminders(session, user.id).done(reminder_id)
    except LookupError as exc:
        raise _bad(exc) from exc
    session.commit()
    return ReminderOut.of(v)


@router.post("/reminders/{reminder_id}/snooze", response_model=ReminderOut)
def snooze_reminder(reminder_id: uuid.UUID, body: SnoozeIn, user: CurrentUser, session: DbSession) -> ReminderOut:
    until = body.until or snooze_choices(utcnow())[body.choice]
    try:
        v = reminders(session, user.id).snooze(reminder_id, until)
    except (ReminderError, LookupError) as exc:
        raise _bad(exc) from exc
    session.commit()
    return ReminderOut.of(v)
