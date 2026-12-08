"""Behaviour insights and coaching routes: patterns, money personality, the weekly summary and nudges."""

from datetime import date

from pydantic import BaseModel
from fastapi import APIRouter

from finai.api.deps import CurrentUser, DbSession
from finai.coaching import MIN_DAYS_NOTE, coach
from finai.personality import KINDS, LABELS, load, personality
from finai.personality.model import describe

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


class TypeOut(BaseModel):
    key: str
    name: str
    summary: str
    tip: str


class HabitOut(BaseModel):
    feature: str
    label: str
    text: str
    you: float
    typical: float


class PersonalityOut(BaseModel):
    available: bool
    note: str | None
    type: TypeOut | None
    clear: bool  # a clear match, or close to a second type too
    also_close: TypeOut | None
    reasons: list[HabitOut]  # the habits that put the user in this type, strongest first
    habits: list[HabitOut]  # every habit number that could be worked out
    types: list[TypeOut]  # every type the model knows
    model: dict  # how it was trained and how well it holds up


def _type(key: str) -> TypeOut:
    k = KINDS[key]
    return TypeOut(key=key, name=k.name, summary=k.summary, tip=k.tip)


@router.get("/insights/personality", response_model=PersonalityOut)
def money_personality(user: CurrentUser, session: DbSession) -> PersonalityOut:
    model = load()
    p = personality(session, user.id)
    types = [_type(k) for k in model.keys] if model else []
    info = {k: v for k, v in (model.info if model else {}).items()
            if k in ("users", "k", "silhouette", "held_out_silhouette", "stability_ari", "trained_on")}
    if p.match is None:
        return PersonalityOut(available=False, note=p.note, type=None, clear=False, also_close=None, reasons=[],
                              habits=[], types=types, model=info)
    m, h = p.match, p.habits
    habits = [HabitOut(feature=f, label=LABELS[f], text=describe(f, v, model.typical[f], h.months), you=round(v, 4),
                       typical=round(model.typical[f], 4))
              for f, v in zip(model.features, h.vector()) if v is not None]
    return PersonalityOut(
        available=True, note=None, type=_type(m.key), clear=m.clear,
        also_close=_type(m.runner_up) if m.runner_up else None,
        reasons=[HabitOut(feature=r.feature, label=r.label, text=r.text, you=round(r.you, 4), typical=round(r.typical, 4))
                 for r in m.reasons],
        habits=habits, types=types, model=info,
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
