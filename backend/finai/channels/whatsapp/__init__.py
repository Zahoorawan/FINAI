"""WhatsApp (milestone 8): FinAI on the Meta WhatsApp Cloud API.

One entry point, `router`, mounted under /api:
- `GET  /whatsapp/webhook`  Meta's verification handshake (hub.mode, hub.verify_token, hub.challenge).
- `POST /whatsapp/webhook`  messages from Meta. The X-Hub-Signature-256 HMAC is checked against the
  app secret before anything else (only a development switch, FINAI_WA_ALLOW_UNSIGNED, skips it
  while no secret is set); the answer is 200 at once and the messages are handled in the
  background, each message id once.
- `GET /whatsapp/status`, `POST /whatsapp/link-code`, `DELETE /whatsapp/link`, `PUT /whatsapp/alerts`
  for the Settings page.
And `start_alerts()`, which the API calls at start-up to send opted-in alerts every hour.

The behaviour lives in `service.py`, Meta's API in `cloud.py`.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from finai.api.deps import CurrentUser, DbSession
from finai.channels.whatsapp import service
from finai.channels.whatsapp.cloud import Cloud, FakeCloud, GraphCloud, Inbound, WhatsAppError, parse, signature_ok
from finai.config import get_settings
from finai.db import _session_factory

log = logging.getLogger("finai.whatsapp")
router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])
ALERT_EVERY_SECONDS = 3600

_cloud: Cloud | None = None


def unsigned() -> bool:
    """Development mode: no app secret yet, and FINAI_WA_ALLOW_UNSIGNED=true. Signatures are not checked."""
    s = get_settings()
    return not s.wa_app_secret and s.wa_allow_unsigned


def configured() -> bool:
    s = get_settings()
    return bool(s.wa_access_token and s.wa_phone_number_id and s.wa_verify_token and (s.wa_app_secret or unsigned()))


def warn_if_unsigned() -> None:
    if unsigned():
        log.warning("WHATSAPP SIGNATURE CHECK IS OFF (FINAI_WA_ALLOW_UNSIGNED=true, no FINAI_WA_APP_SECRET). "
                    "Anyone who knows the webhook URL can send fake messages. Add the app secret as soon as you can.")


def cloud() -> Cloud:
    """Meta's API when the credentials are set; otherwise a stand-in that sends nothing."""
    global _cloud
    if _cloud is None:
        s = get_settings()
        _cloud = (GraphCloud(s.wa_access_token, s.wa_phone_number_id, s.wa_graph_version) if configured()
                  else FakeCloud())
    return _cloud


def llm():
    from finai.agent import default_llm

    return default_llm()


def transcriber():
    """Gemini hears the voice note and writes down what was said (any language, as spoken)."""
    s = get_settings()
    if not s.gemini_api_key:
        return None

    def transcribe(data: bytes, mime: str) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=s.gemini_api_key)
        reply = client.models.generate_content(
            model=s.gemini_model,
            contents=[types.Part.from_bytes(data=data, mime_type=(mime or "audio/ogg").split(";")[0]),
                      "Write down exactly what the speaker says, in the language and script they use "
                      "(Roman Urdu stays in English letters). Only the words, nothing else."])
        return (reply.text or "").strip()

    return transcribe


def handle(messages: list[Inbound]) -> None:
    """Handle webhook messages, one at a time, with a database session of their own."""
    with _session_factory()() as session:
        channel = service.Channel(session, cloud(), llm(), transcriber())
        for m in messages:
            channel.handle(m)


# ---- webhook ------------------------------------------------------------------------------------------

@router.get("/webhook", response_class=PlainTextResponse)
def verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
           challenge: str = Query("", alias="hub.challenge")) -> str:
    expected = get_settings().wa_verify_token
    if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
        return challenge
    raise HTTPException(403, "Verification failed")


@router.post("/webhook")
async def receive(request: Request, background: BackgroundTasks) -> dict:
    body = await request.body()
    secret = get_settings().wa_app_secret
    if secret:  # with a secret, always verify, whatever FINAI_WA_ALLOW_UNSIGNED says
        if not signature_ok(body, request.headers.get("x-hub-signature-256"), secret):
            raise HTTPException(401, "Bad signature")
    elif unsigned():
        log.warning("whatsapp: accepted an UNSIGNED webhook call (no app secret; development mode)")
    else:
        raise HTTPException(503, "WhatsApp is not set up: FINAI_WA_APP_SECRET is empty")
    try:
        messages = parse(await request.json())
    except ValueError as exc:
        raise HTTPException(400, "Not JSON") from exc
    if messages:
        background.add_task(handle, messages)
    return {"ok": True}


# ---- settings ------------------------------------------------------------------------------------------

class Status(BaseModel):
    configured: bool
    linked: bool
    number: str | None = None  # the user's number, masked
    business_number: str | None = None  # where to send "link 123456"
    linked_at: datetime | None = None
    alerts: bool = False
    window_open: bool = False  # the user wrote within 24 hours, so alerts can be sent now
    template: bool = False
    unsigned: bool = False  # the signature check is off (development mode)
    send_error: str | None = None  # why WhatsApp refused FinAI's last reply to this number


class Code(BaseModel):
    code: str
    expires_at: datetime
    message: str
    business_number: str | None = None


class AlertsIn(BaseModel):
    enabled: bool


def _business_number() -> str | None:
    if not configured():
        return None
    try:
        return cloud().display_number()
    except WhatsAppError:
        return None


@router.get("/status", response_model=Status)
def status(session: DbSession, user: CurrentUser) -> Status:
    row = service.link_row(session, user.id)
    window = bool(row and row.last_inbound_at and service._now() - row.last_inbound_at < service.WINDOW)
    return Status(configured=configured(), linked=bool(row and row.wa_id), number=service.masked(row.wa_id if row else None),
                  business_number=_business_number(), linked_at=row.linked_at if row else None,
                  alerts=bool(row and row.alerts), window_open=window, template=bool(get_settings().wa_alert_template), unsigned=unsigned(),
                  send_error=row.last_send_error if row and row.wa_id else None)


@router.post("/link-code", response_model=Code)
def link_code(session: DbSession, user: CurrentUser) -> Code:
    code, expires = service.new_code(session, user.id)
    return Code(code=code, expires_at=expires, message=f"link {code}", business_number=_business_number())


@router.delete("/link", status_code=204)
def remove_link(session: DbSession, user: CurrentUser) -> None:
    service.unlink(session, user.id)


@router.put("/alerts", response_model=Status)
def alerts(body: AlertsIn, session: DbSession, user: CurrentUser) -> Status:
    service.set_alerts(session, user.id, body.enabled)
    return status(session, user)


# ---- alerts loop ---------------------------------------------------------------------------------------

def send_alerts_now() -> int:
    s = get_settings()
    with _session_factory()() as session:
        return service.send_alerts(session, cloud(), s.wa_alert_template, s.wa_alert_template_language)


def start_alerts() -> asyncio.Task | None:
    """Every hour, message opted-in users about new alerts. Only when WhatsApp is configured."""
    if not configured():
        return None

    async def loop() -> None:
        await asyncio.sleep(60)  # let the API settle first
        while True:
            try:
                await asyncio.to_thread(send_alerts_now)
            except Exception:  # noqa: BLE001 - try again next hour
                log.exception("whatsapp alerts failed")
            await asyncio.sleep(ALERT_EVERY_SECONDS)

    return asyncio.create_task(loop())


REMINDER_EVERY_SECONDS = 60


def send_reminders_now() -> int:
    s = get_settings()
    with _session_factory()() as session:
        return service.send_reminders(session, cloud(), s.wa_alert_template, s.wa_alert_template_language)


def start_reminders() -> asyncio.Task | None:
    """Every minute, send due reminders to linked numbers. Only when WhatsApp is configured."""
    if not configured():
        return None

    async def loop() -> None:
        await asyncio.sleep(20)
        while True:
            try:
                await asyncio.to_thread(send_reminders_now)
            except Exception:  # noqa: BLE001 - try again next minute
                log.exception("whatsapp reminders failed")
            await asyncio.sleep(REMINDER_EVERY_SECONDS)

    return asyncio.create_task(loop())


__all__ = ["configured", "router", "send_alerts_now", "send_reminders_now", "start_alerts", "start_reminders",
           "warn_if_unsigned"]
