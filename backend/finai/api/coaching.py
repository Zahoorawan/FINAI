"""Behaviour insights and coaching routes: patterns, the weekly summary and nudges."""

from datetime import date

from pydantic import BaseModel
from fastapi import APIRouter

from finai.api.deps import CurrentUser, DbSession
from finai.coaching import MIN_DAYS_NOTE, coach

router = APIRouter(tags=["coaching"])


class InsightOut(BaseModel):
    kind: str
    tone: str  # watch, good, info
    title: str
    detail: str
    change_pct: int
    monthly_effect: float
    category: str | None
    figures: dict


class PatternsOut(BaseModel):
    days_of_history: int
    enough_history: bool
    note: str | None
    patterns: list[InsightOut]


class WeeklyOut(BaseModel):
    start: date
    end: date
    spent: float
    everyday: float
    usual: float | None
    top_category: str | None
    lines: list[str]


class NudgeOut(BaseModel):
    key: str
    kind: str  # budget, payday, weekend, bills
    level: str  # warning, heads_up
    text: str


@router.get("/insights/patterns", response_model=PatternsOut)
def patterns(user: CurrentUser, session: DbSession) -> PatternsOut:
    c = coach(session, user.id)
    days = c.history().days
    found = c.patterns()
    enough = days >= 28
    return PatternsOut(
        days_of_history=days, enough_history=enough,
        note=None if enough else MIN_DAYS_NOTE,
        patterns=[InsightOut(kind=i.kind, tone=i.tone, title=i.title, detail=i.detail, change_pct=i.change_pct,
                             monthly_effect=round(i.monthly_effect, 2), category=i.category, figures=i.figures)
                  for i in found],
    )


@router.get("/coaching/weekly", response_model=WeeklyOut | None)
def weekly(user: CurrentUser, session: DbSession) -> WeeklyOut | None:
    w = coach(session, user.id).weekly()
    if w is None:
        return None
    return WeeklyOut(start=w.start, end=w.end, spent=w.spent, everyday=w.everyday, usual=w.usual,
                     top_category=w.top_category, lines=w.lines)


@router.get("/coaching/nudges", response_model=list[NudgeOut])
def nudges(user: CurrentUser, session: DbSession) -> list[NudgeOut]:
    return [NudgeOut(**n.__dict__) for n in coach(session, user.id).nudges()]
