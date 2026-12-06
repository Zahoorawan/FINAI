import csv
import io
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select

from finai.api.deps import CurrentUser, DbSession, UserImports, UserLedger
from finai.anomalies import alerts
from finai.api.schemas import (
    AccountIn,
    AccountOut,
    AnomalyOut,
    CategoryForecastOut,
    MonthForecastOut,
    RecurringOut,
    RecurringPatch,
    CategoryOut,
    CommitIn,
    CommitOut,
    ImportOut,
    LoginIn,
    ProfileIn,
    RegisterIn,
    SmsImportIn,
    TokenOut,
    TransactionIn,
    TransactionOut,
    TransactionPatch,
    UserOut,
)
from finai.auth import service as auth
from finai.forecasting import project_categories, project_month
from finai.forecasting.calendar import month_end
from finai.ingestion.service import ImportClosed, RowEdit
from finai.ingestion.statements import StatementError
from finai.ingestion.types import ParsedTxn
from finai.ledger import NotFound
from finai.models import Category
from finai.recurring import recurring_bills

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

router = APIRouter()


def _not_found(exc: NotFound) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"No such {exc}")


# ---- auth and profile -------------------------------------------------------------


@router.post("/auth/register", response_model=TokenOut, status_code=201, tags=["auth"])
def register(body: RegisterIn, session: DbSession) -> TokenOut:
    try:
        user = auth.register(session, body.email, body.password, body.full_name)
    except auth.AuthError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    session.commit()
    return TokenOut(access_token=auth.issue_token(user.id))


@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: LoginIn, session: DbSession) -> TokenOut:
    try:
        user = auth.authenticate(session, body.email, body.password)
    except auth.AuthError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc
    return TokenOut(access_token=auth.issue_token(user.id))


@router.get("/me", response_model=UserOut, tags=["auth"])
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut, tags=["auth"])
def update_me(body: ProfileIn, user: CurrentUser, session: DbSession) -> UserOut:
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    session.commit()
    return UserOut.model_validate(user)


@router.delete("/me", status_code=204, tags=["auth"])
def delete_me(user: CurrentUser, session: DbSession) -> Response:
    """Delete the account and, by cascade, all of the user's data (FR-29)."""
    session.delete(user)
    session.commit()
    return Response(status_code=204)


# ---- reference data and accounts ---------------------------------------------------


@router.get("/categories", response_model=list[CategoryOut], tags=["ledger"])
def categories(session: DbSession, _: CurrentUser) -> list[CategoryOut]:
    rows = session.scalars(select(Category).order_by(Category.kind, Category.name))
    return [CategoryOut.model_validate(c) for c in rows]


@router.get("/accounts", response_model=list[AccountOut], tags=["ledger"])
def accounts(ledger: UserLedger) -> list[AccountOut]:
    return [AccountOut.of(a) for a in ledger.accounts()]


@router.post("/accounts", response_model=AccountOut, status_code=201, tags=["ledger"])
def add_account(body: AccountIn, ledger: UserLedger, session: DbSession) -> AccountOut:
    account = ledger.add_account(body.kind, body.institution, body.last4, body.nickname)
    session.commit()
    return AccountOut.of(account)


# ---- transactions ------------------------------------------------------------------


@router.get("/transactions", response_model=list[TransactionOut], tags=["ledger"])
def list_transactions(
    ledger: UserLedger,
    start: date | None = None,
    end: date | None = None,
    category: str | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, le=500),
    offset: int = Query(default=0, ge=0),
    low_confidence: bool = False,
) -> list[TransactionOut]:
    rows = ledger.find(start, end, category, q, limit, offset, low_confidence=low_confidence)
    return [TransactionOut.of(t) for t in rows]


@router.post("/transactions", response_model=TransactionOut, status_code=201, tags=["ledger"])
def add_transaction(body: TransactionIn, ledger: UserLedger, session: DbSession) -> TransactionOut:
    txn = ParsedTxn(
        txn_date=body.txn_date,
        txn_time=body.txn_time,
        amount=body.amount,
        direction=body.direction,
        channel=body.channel,
        merchant_raw=body.merchant_raw,
        note=body.note,
    )
    try:
        row = ledger.add_manual(txn, body.account_id, body.category_slug)
    except NotFound as exc:
        raise _not_found(exc) from exc
    except KeyError as exc:
        raise HTTPException(422, "Unknown category") from exc
    session.commit()
    return TransactionOut.of(row)


@router.get("/transactions/export.csv", tags=["ledger"])
def export_csv(ledger: UserLedger) -> Response:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["date", "time", "account", "direction", "amount", "category", "merchant", "note", "channel", "source"])
    offset = 0
    while batch := ledger.find(limit=500, offset=offset):
        for t in batch:
            o = TransactionOut.of(t)
            writer.writerow([o.txn_date, o.txn_time or "", o.account_name, o.direction, o.amount,
                             o.category_name, o.merchant or "", o.note or "", o.channel, o.created_via])
        offset += len(batch)
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="finai-transactions.csv"'})


@router.get("/transactions/{txn_id}", response_model=TransactionOut, tags=["ledger"])
def get_transaction(txn_id: uuid.UUID, ledger: UserLedger) -> TransactionOut:
    try:
        return TransactionOut.of(ledger.get(txn_id))
    except NotFound as exc:
        raise _not_found(exc) from exc


@router.patch("/transactions/{txn_id}", response_model=TransactionOut, tags=["ledger"])
def update_transaction(txn_id: uuid.UUID, body: TransactionPatch, ledger: UserLedger, session: DbSession) -> TransactionOut:
    try:
        row = ledger.update(txn_id, body.model_dump(exclude_unset=True))
    except NotFound as exc:
        raise _not_found(exc) from exc
    except KeyError as exc:
        raise HTTPException(422, "Unknown category") from exc
    session.commit()
    session.refresh(row)
    return TransactionOut.of(row)


@router.delete("/transactions/{txn_id}", status_code=204, tags=["ledger"])
def delete_transaction(txn_id: uuid.UUID, ledger: UserLedger, session: DbSession) -> Response:
    try:
        ledger.delete(txn_id)
    except NotFound as exc:
        raise _not_found(exc) from exc
    session.commit()
    return Response(status_code=204)


@router.get("/summary/month", tags=["insights"])
def month_summary(ledger: UserLedger, year: int | None = None, month: int | None = Query(default=None, ge=1, le=12)) -> dict:
    today = date.today()
    return ledger.month_summary(year or today.year, month or today.month)


@router.get("/summary/daily", tags=["insights"])
def daily_summary(ledger: UserLedger, start: date, end: date) -> dict[str, str]:
    if (end - start).days > 400:
        raise HTTPException(422, "Ask for at most about a year at a time")
    return ledger.daily_spend(start, end)


@router.get("/summary/months", tags=["insights"])
def months_summary(ledger: UserLedger, count: int = Query(default=6, ge=1, le=24)) -> list[dict]:
    return ledger.monthly_totals(count)


# ---- imports -------------------------------------------------------------------------


@router.post("/imports/sms", response_model=ImportOut, status_code=201, tags=["imports"])
def import_sms(body: SmsImportIn, imports: UserImports, session: DbSession) -> ImportOut:
    batch = imports.preview_sms(body.text, body.received_on or date.today(), body.account_id)
    session.commit()
    return ImportOut.of(batch)


@router.post("/imports/statement", response_model=ImportOut, status_code=201, tags=["imports"])
async def import_statement(
    imports: UserImports,
    session: DbSession,
    file: UploadFile = File(...),
    account_id: uuid.UUID | None = Form(default=None),
) -> ImportOut:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Statements up to 10 MB are supported")
    try:
        batch = imports.preview_statement(file.filename or "statement", data, account_id)
    except StatementError as exc:
        raise HTTPException(422, str(exc)) from exc
    session.commit()
    return ImportOut.of(batch)


@router.get("/imports/{batch_id}", response_model=ImportOut, tags=["imports"])
def get_import(batch_id: uuid.UUID, imports: UserImports) -> ImportOut:
    try:
        return ImportOut.of(imports.get(batch_id))
    except NotFound as exc:
        raise _not_found(exc) from exc


@router.post("/imports/{batch_id}/commit", response_model=CommitOut, tags=["imports"])
def commit_import(batch_id: uuid.UUID, body: CommitIn, imports: UserImports, user: CurrentUser,
                  session: DbSession) -> CommitOut:
    edits = [RowEdit(e.index, e.include, e.category_slug, e.account_id) for e in body.edits]
    try:
        created, duplicates = imports.commit(batch_id, edits)
    except NotFound as exc:
        raise _not_found(exc) from exc
    except ImportClosed as exc:
        raise HTTPException(409, str(exc)) from exc
    if created:
        alerts(session, user.id).refresh()  # new rows may be unusual; flag them before the list reloads
    session.commit()
    return CommitOut(created=created, duplicates=duplicates)


@router.delete("/imports/{batch_id}", status_code=204, tags=["imports"])
def discard_import(batch_id: uuid.UUID, imports: UserImports, session: DbSession) -> Response:
    try:
        imports.discard(batch_id)
    except NotFound as exc:
        raise _not_found(exc) from exc
    session.commit()
    return Response(status_code=204)


# ---- forecasts, recurring payments, unusual activity --------------------------------

FORECAST_HISTORY_DAYS = 400


def _as_of(year: int | None, month: int | None) -> date:
    """The last day with data for the asked month: today in the current month, the month end in the past."""
    today = date.today()
    if not year or not month or (year, month) == (today.year, today.month):
        return today
    return min(month_end(date(year, month, 1)), today)


@router.get("/forecast/month", response_model=MonthForecastOut, tags=["insights"])
def forecast_month(ledger: UserLedger, year: int | None = None, month: int | None = Query(default=None, ge=1, le=12)) -> MonthForecastOut:
    as_of = _as_of(year, month)
    start = as_of - timedelta(days=FORECAST_HISTORY_DAYS)
    daily = {date.fromisoformat(d): float(v) for d, v in ledger.daily_spend(start, as_of).items()}
    p = project_month(daily, as_of)
    return MonthForecastOut(
        year=p.year, month=p.month, spent_so_far=round(p.spent_so_far, 2), projected_total=round(p.projected_total, 2),
        low=round(p.low, 2), high=round(p.high, 2), model=p.model,
        days=[{"date": d.day, "actual": d.actual, "forecast": d.forecast} for d in p.days],
    )


@router.get("/forecast/categories", response_model=list[CategoryForecastOut], tags=["insights"])
def forecast_categories(ledger: UserLedger, session: DbSession, year: int | None = None,
                        month: int | None = Query(default=None, ge=1, le=12)) -> list[CategoryForecastOut]:
    as_of = _as_of(year, month)
    by_category = ledger.daily_spend_by_category(as_of - timedelta(days=120), as_of)
    names = dict(session.execute(select(Category.slug, Category.name)).all())
    out = [
        CategoryForecastOut(slug=slug, name=names.get(slug, slug), spent_so_far=round(p.spent_so_far, 2),
                            projected_total=round(p.projected_total, 2), low=round(p.low, 2), high=round(p.high, 2),
                            model=p.model)
        for slug, p in project_categories(by_category, as_of).items()
    ]
    return sorted((c for c in out if c.projected_total > 0), key=lambda c: c.projected_total, reverse=True)


@router.get("/recurring", response_model=list[RecurringOut], tags=["insights"])
def list_recurring(user: CurrentUser, session: DbSession) -> list[RecurringOut]:
    rows = recurring_bills(session, user.id).refresh()
    session.commit()
    return [RecurringOut.of(r) for r in rows]


@router.patch("/recurring/{series_id}", response_model=RecurringOut, tags=["insights"])
def update_recurring(series_id: uuid.UUID, body: RecurringPatch, user: CurrentUser, session: DbSession) -> RecurringOut:
    try:
        row = recurring_bills(session, user.id).set_status(series_id, body.status)
    except LookupError as exc:
        raise HTTPException(404, "No such recurring payment") from exc
    session.commit()
    return RecurringOut.of(row)


@router.get("/anomalies", response_model=list[AnomalyOut], tags=["insights"])
def list_anomalies(user: CurrentUser, session: DbSession) -> list[AnomalyOut]:
    flags = alerts(session, user.id).refresh()
    session.commit()
    return [AnomalyOut.of(f) for f in flags]


@router.post("/anomalies/{flag_id}/dismiss", response_model=AnomalyOut, tags=["insights"])
def dismiss_anomaly(flag_id: uuid.UUID, user: CurrentUser, session: DbSession) -> AnomalyOut:
    try:
        flag = alerts(session, user.id).dismiss(flag_id)
    except LookupError as exc:
        raise HTTPException(404, "No such alert") from exc
    session.commit()
    return AnomalyOut.of(flag)
