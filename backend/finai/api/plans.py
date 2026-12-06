"""Budgets and savings goals routes (milestone 5)."""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field, model_validator

from finai.api.deps import CurrentUser, DbSession
from finai.budgets import BudgetError, BudgetStatus, budgets
from finai.goals import GoalError, GoalView, Scenario, goals

router = APIRouter()

Amount = Decimal


# ---- schemas ---------------------------------------------------------------------------

class BudgetIn(BaseModel):
    category_slug: str | None = None  # None: a limit for all spending
    monthly_limit: Amount = Field(gt=0, max_digits=14, decimal_places=2)


class BudgetPatch(BaseModel):
    monthly_limit: Amount = Field(gt=0, max_digits=14, decimal_places=2)


class BudgetOut(BaseModel):
    id: uuid.UUID
    category_slug: str | None
    category_name: str
    monthly_limit: Decimal


class BudgetStatusOut(BudgetOut):
    state: str  # on_track, watch, likely_over, over
    spent: float
    expected_by_today: float
    projected: float
    low: float
    high: float
    chance_over: float
    left_per_day: float
    days_left: int


class SuggestionOut(BaseModel):
    category_slug: str
    category_name: str
    monthly_limit: int
    last_months: list[float]
    already_set: bool


class GoalIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    target_amount: Amount = Field(gt=0, max_digits=14, decimal_places=2)
    target_date: date
    starting_amount: Amount = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)


class GoalPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    target_amount: Amount | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    target_date: date | None = None
    starting_amount: Amount | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)


class ContributionIn(BaseModel):
    amount: Amount | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    contributed_on: date | None = None
    note: str | None = Field(default=None, max_length=200)
    transaction_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _amount_or_transfer(self) -> "ContributionIn":
        if self.amount is None and self.transaction_id is None:
            raise ValueError("Enter an amount or pick a transfer")
        return self


class ContributionOut(BaseModel):
    id: uuid.UUID
    amount: Decimal
    contributed_on: date
    note: str | None
    transaction_id: uuid.UUID | None


class GoalOut(BaseModel):
    id: uuid.UUID
    name: str
    target_amount: Decimal
    target_date: date
    starting_amount: Decimal
    saved: float
    remaining: float
    monthly_saving: float
    projected_date: date | None
    needed_per_month: float
    on_track: bool
    contributions: list[ContributionOut]


class SavingsOut(BaseModel):
    monthly_surplus: float
    months_used: int
    categories: list[dict]  # slug, name, monthly


class CutIn(BaseModel):
    category_slug: str
    amount: float = Field(ge=0)


class ScenarioIn(BaseModel):
    label: str = Field(default="", max_length=120)
    cuts: list[CutIn] = Field(default_factory=list, max_length=20)
    extra: float = Field(default=0, ge=0)


class WhatIfIn(BaseModel):
    scenarios: list[ScenarioIn] = Field(min_length=1, max_length=10)


class ScenarioOut(BaseModel):
    label: str
    added_per_month: float
    monthly_saving: float
    completion: date | None
    days_sooner: int | None
    on_track: bool


class WhatIfOut(BaseModel):
    goal: GoalOut
    scenarios: list[ScenarioOut]


def _budget(b) -> dict:
    return {
        "id": b.id,
        "category_slug": b.category.slug if b.category else None,
        "category_name": b.category.name if b.category else "All spending",
        "monthly_limit": b.monthly_limit,
    }


def _status(s: BudgetStatus) -> BudgetStatusOut:
    a = s.assessment
    return BudgetStatusOut(
        **_budget(s.budget), state=a.state, spent=round(a.spent, 2), expected_by_today=round(a.expected_by_today, 2),
        projected=round(a.projected, 2), low=round(a.low, 2), high=round(a.high, 2),
        chance_over=round(a.chance_over, 3), left_per_day=round(s.left_per_day, 2), days_left=s.days_left,
    )


def _goal(v: GoalView) -> GoalOut:
    g, p = v.goal, v.projection
    return GoalOut(
        id=g.id, name=g.name, target_amount=g.target_amount, target_date=g.target_date,
        starting_amount=g.starting_amount, saved=round(v.saved, 2), remaining=round(p.remaining, 2),
        monthly_saving=round(v.monthly_saving, 2), projected_date=p.completion,
        needed_per_month=round(p.needed_per_month, 2), on_track=p.on_track,
        contributions=[ContributionOut(id=c.id, amount=c.amount, contributed_on=c.contributed_on, note=c.note,
                                       transaction_id=c.transaction_id) for c in g.contributions],
    )


# ---- budgets ---------------------------------------------------------------------------

@router.get("/budgets", response_model=list[BudgetOut], tags=["budgets"])
def list_budgets(user: CurrentUser, session: DbSession) -> list[dict]:
    return [_budget(b) for b in budgets(session, user.id).list()]


@router.post("/budgets", response_model=BudgetOut, status_code=status.HTTP_201_CREATED, tags=["budgets"])
def set_budget(body: BudgetIn, user: CurrentUser, session: DbSession) -> dict:
    try:
        row = budgets(session, user.id).set(body.category_slug, body.monthly_limit)
    except BudgetError as exc:
        raise HTTPException(422, str(exc)) from exc
    session.commit()
    return _budget(row)


@router.get("/budgets/status", response_model=list[BudgetStatusOut], tags=["budgets"])
def budget_status(user: CurrentUser, session: DbSession) -> list[BudgetStatusOut]:
    return [_status(s) for s in budgets(session, user.id).status()]


@router.post("/budgets/suggest", response_model=list[SuggestionOut], tags=["budgets"])
def suggest_budgets(user: CurrentUser, session: DbSession) -> list[SuggestionOut]:
    """Proposed limits from the last three months. Nothing is saved; post the ones the user keeps."""
    return [SuggestionOut(**s.__dict__) for s in budgets(session, user.id).suggest()]


@router.patch("/budgets/{budget_id}", response_model=BudgetOut, tags=["budgets"])
def update_budget(budget_id: uuid.UUID, body: BudgetPatch, user: CurrentUser, session: DbSession) -> dict:
    try:
        row = budgets(session, user.id).update(budget_id, body.monthly_limit)
    except LookupError as exc:
        raise HTTPException(404, "No such budget") from exc
    session.commit()
    return _budget(row)


@router.delete("/budgets/{budget_id}", status_code=204, tags=["budgets"])
def delete_budget(budget_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    try:
        budgets(session, user.id).delete(budget_id)
    except LookupError as exc:
        raise HTTPException(404, "No such budget") from exc
    session.commit()
    return Response(status_code=204)


# ---- goals -----------------------------------------------------------------------------

@router.get("/goals", response_model=list[GoalOut], tags=["goals"])
def list_goals(user: CurrentUser, session: DbSession) -> list[GoalOut]:
    return [_goal(v) for v in goals(session, user.id).list()]


@router.get("/goals/savings", response_model=SavingsOut, tags=["goals"])
def savings(user: CurrentUser, session: DbSession) -> SavingsOut:
    """The real monthly surplus goals are paced on, and monthly spending per category for what-if."""
    s = goals(session, user.id).savings()
    cats = sorted(({"slug": k, "name": s.category_names.get(k, k), "monthly": v} for k, v in s.category_spend.items()),
                  key=lambda c: -c["monthly"])
    return SavingsOut(monthly_surplus=s.monthly_surplus, months_used=s.months_used, categories=cats)


@router.post("/goals", response_model=GoalOut, status_code=status.HTTP_201_CREATED, tags=["goals"])
def create_goal(body: GoalIn, user: CurrentUser, session: DbSession) -> GoalOut:
    store = goals(session, user.id)
    row = store.create(body.name, body.target_amount, body.target_date, body.starting_amount)
    session.commit()
    return _goal(store.view(row.id))


@router.get("/goals/{goal_id}", response_model=GoalOut, tags=["goals"])
def get_goal(goal_id: uuid.UUID, user: CurrentUser, session: DbSession) -> GoalOut:
    try:
        return _goal(goals(session, user.id).view(goal_id))
    except LookupError as exc:
        raise HTTPException(404, "No such goal") from exc


@router.patch("/goals/{goal_id}", response_model=GoalOut, tags=["goals"])
def update_goal(goal_id: uuid.UUID, body: GoalPatch, user: CurrentUser, session: DbSession) -> GoalOut:
    store = goals(session, user.id)
    try:
        store.update(goal_id, body.model_dump(exclude_unset=True))
    except LookupError as exc:
        raise HTTPException(404, "No such goal") from exc
    session.commit()
    return _goal(store.view(goal_id))


@router.delete("/goals/{goal_id}", status_code=204, tags=["goals"])
def delete_goal(goal_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    try:
        goals(session, user.id).delete(goal_id)
    except LookupError as exc:
        raise HTTPException(404, "No such goal") from exc
    session.commit()
    return Response(status_code=204)


@router.post("/goals/{goal_id}/contributions", response_model=GoalOut, status_code=status.HTTP_201_CREATED,
             tags=["goals"])
def add_contribution(goal_id: uuid.UUID, body: ContributionIn, user: CurrentUser, session: DbSession) -> GoalOut:
    store = goals(session, user.id)
    try:
        store.contribute(goal_id, body.amount, body.contributed_on, body.note, body.transaction_id)
    except LookupError as exc:
        raise HTTPException(404, f"No such {exc.args[0] if exc.args else 'goal'}") from exc
    except GoalError as exc:
        raise HTTPException(422, str(exc)) from exc
    session.commit()
    return _goal(store.view(goal_id))


@router.post("/goals/{goal_id}/what-if", response_model=WhatIfOut, tags=["goals"])
def goal_what_if(goal_id: uuid.UUID, body: WhatIfIn, user: CurrentUser, session: DbSession) -> WhatIfOut:
    scenarios = [Scenario(s.label, {c.category_slug: c.amount for c in s.cuts}, s.extra) for s in body.scenarios]
    try:
        view, results = goals(session, user.id).what_if(goal_id, scenarios)
    except LookupError as exc:
        raise HTTPException(404, "No such goal") from exc
    return WhatIfOut(goal=_goal(view), scenarios=[ScenarioOut(**r.__dict__) for r in results])
