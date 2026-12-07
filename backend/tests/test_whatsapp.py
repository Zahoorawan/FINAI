"""Milestone 8: WhatsApp. Signed fake webhooks in, a fake Graph API out, a scripted model (no network)."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pakledger.ledger import running_rows
from pakledger.render import to_pdf
from sqlalchemy import func, select

import finai.channels.whatsapp as wa
from finai.agent import ScriptedLLM, ToolCall, Turn
from finai.channels.whatsapp import service
from finai.channels.whatsapp.cloud import FakeCloud, parse
from finai.config import get_settings
from finai.db import _session_factory
from finai.demo import DEMO_EMAIL, seed_demo
from finai.ledger import Ledger
from finai.models import Conversation, ImportBatch, Transaction, User, WhatsAppLink, WhatsAppMessage

SECRET = "test-app-secret"
VERIFY = "test-verify-token"
ME = "923001234567"
STRANGER = "923009999999"
SMS = ("Dear Customer, PKR 2,450.00 has been debited from your HBL A/C **1234 for POS purchase at "
       "IMTIAZ SUPER MARKET KARACHI on 05-Dec-26 14:32. Avl Bal PKR 45,210.55")


class Harness:
    def __init__(self, client) -> None:
        self.client = client
        self.cloud = FakeCloud()
        self.llm = ScriptedLLM([])
        self.heard = "How much did I spend on groceries?"
        self._n = 0

    def post(self, message: dict, *, sender: str = ME, signature: str | None = None, mid: str | None = None):
        self._n += 1
        message = {"from": sender, "id": mid or f"wamid.{uuid.uuid4().hex}", "timestamp": "1765000000", **message}
        body = json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{
            "field": "messages", "value": {"messaging_product": "whatsapp",
                                           "contacts": [{"wa_id": sender, "profile": {"name": "Sana"}}],
                                           "messages": [message]}}]}]}).encode()
        sig = signature if signature is not None else "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        return self.client.post("/api/whatsapp/webhook", content=body,
                                headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig})

    def text(self, body: str, **kw):
        return self.post({"type": "text", "text": {"body": body}}, **kw)

    def button(self, button_id: str, **kw):
        return self.post({"type": "interactive", "interactive": {"type": "button_reply",
                                                                 "button_reply": {"id": button_id, "title": "x"}}}, **kw)

    def last(self) -> dict:
        return self.cloud.sent[-1]

    def texts(self) -> list[str]:
        return [m["text"] for m in self.cloud.sent if m["type"] in ("text", "buttons")]


@pytest.fixture
def wa_app(auth_client, monkeypatch):
    s = get_settings()
    for key, value in {"wa_app_secret": SECRET, "wa_verify_token": VERIFY, "wa_access_token": "t",
                       "wa_phone_number_id": "1"}.items():
        monkeypatch.setattr(s, key, value)
    h = Harness(auth_client)
    monkeypatch.setattr(wa, "cloud", lambda: h.cloud)
    monkeypatch.setattr(wa, "llm", lambda: h.llm)
    monkeypatch.setattr(wa, "transcriber", lambda: (lambda data, mime: h.heard))
    return h


def _link(h: Harness, number: str = ME) -> None:
    code = h.client.post("/api/whatsapp/link-code").json()["code"]
    h.text(f"link {code}", sender=number)


def _user(session) -> User:
    return session.scalar(select(User).where(User.email == "sana@example.com"))


# ---- the webhook itself -----------------------------------------------------------------------------


def test_meta_verification_handshake(wa_app) -> None:
    ok = wa_app.client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": VERIFY,
                                                            "hub.challenge": "1158201444"})
    assert ok.status_code == 200 and ok.text == "1158201444"
    bad = wa_app.client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                                             "hub.challenge": "1"})
    assert bad.status_code == 403


def test_unsigned_or_wrongly_signed_calls_are_rejected(wa_app) -> None:
    assert wa_app.text("hi", signature="").status_code == 401
    assert wa_app.text("hi", signature="sha256=" + "0" * 64).status_code == 401
    assert wa_app.cloud.sent == []
    assert wa_app.text("hi").status_code == 200


def test_without_an_app_secret_the_webhook_is_off(wa_app, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "wa_app_secret", None)
    assert wa_app.text("hi").status_code == 503


def test_the_development_switch_accepts_unsigned_calls_only_without_a_secret(wa_app, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "wa_allow_unsigned", True)
    # With a secret set, the switch changes nothing: a bad signature is still refused.
    assert wa_app.text("hi", signature="").status_code == 401
    assert wa_app.cloud.sent == []
    # Without a secret, an unsigned call is handled, and Settings shows the check is off.
    monkeypatch.setattr(settings, "wa_app_secret", None)
    assert wa_app.text("hi", signature="").status_code == 200
    assert "link" in wa_app.texts()[-1].lower()
    status = wa_app.client.get("/api/whatsapp/status").json()
    assert status["configured"] and status["unsigned"]
    monkeypatch.setattr(settings, "wa_allow_unsigned", False)
    assert wa_app.text("hi", signature="").status_code == 503


def test_an_unlinked_number_is_told_how_to_link(wa_app) -> None:
    wa_app.text("How much did I spend?", sender=STRANGER)
    assert wa_app.last()["to"] == STRANGER and "link 123456" in wa_app.last()["text"]


def test_a_redelivered_message_is_handled_once(wa_app) -> None:
    wa_app.text("hello", sender=STRANGER, mid="wamid.same")
    wa_app.text("hello", sender=STRANGER, mid="wamid.same")
    assert len(wa_app.cloud.sent) == 1
    assert wa_app.cloud.read == ["wamid.same"]


def test_parse_reads_text_buttons_and_media() -> None:
    payload = {"entry": [{"changes": [{"value": {
        "contacts": [{"wa_id": ME, "profile": {"name": "Sana"}}],
        "statuses": [{"id": "x", "status": "delivered"}],
        "messages": [
            {"from": ME, "id": "1", "type": "text", "text": {"body": "hi"}, "context": {"forwarded": True}},
            {"from": ME, "id": "2", "type": "interactive", "interactive": {"button_reply": {"id": "act:1:y", "title": "Confirm"}}},
            {"from": ME, "id": "3", "type": "audio", "audio": {"id": "m1", "mime_type": "audio/ogg; codecs=opus"}},
            {"from": ME, "id": "4", "type": "document", "document": {"id": "m2", "mime_type": "application/pdf", "filename": "s.pdf"}},
            {"from": ME, "id": "5", "type": "sticker", "sticker": {"id": "m3"}},
        ]}}]}]}
    got = parse(payload)
    assert [(m.id, m.kind) for m in got] == [("1", "text"), ("2", "button"), ("3", "audio"), ("4", "document"), ("5", "other")]
    assert got[0].forwarded and got[0].name == "Sana" and got[1].button_id == "act:1:y" and got[3].filename == "s.pdf"


# ---- linking -----------------------------------------------------------------------------------------


def test_linking_with_a_code_and_unlinking(wa_app) -> None:
    h = wa_app
    assert h.client.get("/api/whatsapp/status").json()["linked"] is False
    code = h.client.post("/api/whatsapp/link-code").json()
    assert len(code["code"]) == 6 and code["message"] == f"link {code['code']}"
    h.text(f"link {code['code']}")
    assert h.last()["text"].startswith("Linked! Hi Sana")
    status = h.client.get("/api/whatsapp/status").json()
    assert status["linked"] and status["number"] == "+92 ••• 4567" and status["window_open"]
    h.text(f"link {code['code']}", sender=STRANGER)  # a code works once
    assert "wrong or has expired" in h.last()["text"]
    assert h.client.delete("/api/whatsapp/link").status_code == 204
    h.text("hi")
    assert "not linked" in h.last()["text"]


def test_codes_expire_and_wrong_guesses_are_limited(wa_app) -> None:
    h = wa_app
    code = h.client.post("/api/whatsapp/link-code").json()["code"]
    with _session_factory()() as session:
        row = session.scalar(select(WhatsAppLink))
        row.code_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    h.text(f"link {code}")
    assert "expired" in h.last()["text"]
    for _ in range(service.MAX_LINK_TRIES):
        h.text("link 000000", sender=STRANGER)
    fresh = h.client.post("/api/whatsapp/link-code").json()["code"]
    h.text(f"link {fresh}", sender=STRANGER)
    assert "Too many wrong codes" in h.last()["text"]


def test_unlink_from_whatsapp(wa_app) -> None:
    _link(wa_app)
    wa_app.text("unlink")
    assert "no longer linked" in wa_app.last()["text"]
    assert wa_app.client.get("/api/whatsapp/status").json()["linked"] is False


# ---- the assistant -------------------------------------------------------------------------------------


def test_a_question_goes_to_the_same_assistant(wa_app) -> None:
    h = wa_app
    _link(h)
    h.llm._script = [Turn("", [ToolCall("c1", "month_summary", {})]), Turn("You spent **Rs 0** this month.")]
    h.text("How much did I spend this month?")
    assert h.last() == {"to": ME, "type": "text", "text": "You spent *Rs 0* this month."}
    with _session_factory()() as session:
        convo = session.scalar(select(Conversation).where(Conversation.user_id == _user(session).id))
        assert convo.title == "WhatsApp chat"
        link = session.scalar(select(WhatsAppLink))
        assert link.conversation_id == convo.id
    # The next question continues the same chat.
    h.llm._script = [Turn("Anything else?")]
    h.text("thanks")
    with _session_factory()() as session:
        assert session.scalar(select(func.count(Conversation.id))) == 1


def test_a_change_needs_the_confirm_button(wa_app) -> None:
    h = wa_app
    _link(h)
    with _session_factory()() as session:
        Ledger(session, _user(session).id).add_account("cash", "Cash in hand")
        session.commit()
    h.llm._script = [Turn("", [ToolCall("c1", "log_transaction", {"amount": 450, "description": "chai"})]),
                     Turn("I have prepared it.")]
    h.text("I paid 450 for chai, log it")
    card = h.last()
    assert card["type"] == "buttons" and "450" in card["text"]
    (yes, _), (no, _) = card["buttons"]
    with _session_factory()() as session:
        assert session.scalar(select(func.count(Transaction.id))) == 0
    h.button(yes)
    assert h.last()["text"].startswith("Saved:")
    h.button(no)  # pressing again later changes nothing
    assert h.last()["text"] == "That was already handled."
    with _session_factory()() as session:
        assert session.scalar(select(Transaction).where(Transaction.amount == Decimal("450"))) is not None


def test_a_forwarded_bank_sms_is_previewed_then_saved(wa_app) -> None:
    h = wa_app
    _link(h)
    h.text(SMS)
    preview = h.last()
    assert preview["type"] == "buttons" and preview["text"].startswith("Found 1 new transaction")
    assert "Rs 2,450" in preview["text"] and "IMTIAZ" in preview["text"]
    with _session_factory()() as session:
        assert session.scalar(select(func.count(Transaction.id))) == 0
    h.button(preview["buttons"][0][0])
    assert h.last()["text"] == "Saved 1 transaction to FinAI."
    h.text(SMS)  # the same SMS again: nothing new
    assert "already in FinAI" in h.last()["text"]
    with _session_factory()() as session:
        assert session.scalar(select(func.count(Transaction.id))) == 1


def test_an_import_can_be_discarded(wa_app) -> None:
    h = wa_app
    _link(h)
    h.text(SMS)
    h.button(h.last()["buttons"][1][0])
    assert h.last()["text"] == "Discarded. Nothing was saved."
    with _session_factory()() as session:
        assert session.scalar(select(ImportBatch)).status == "discarded"
        assert session.scalar(select(func.count(Transaction.id))) == 0


def test_buttons_of_someone_else_do_nothing(wa_app) -> None:
    h = wa_app
    _link(h)
    h.button(f"imp:{uuid.uuid4()}:y")
    assert "could not find" in h.last()["text"]
    h.button("act:not-an-id:y")
    assert "expired" in h.last()["text"]


def test_a_voice_note_is_transcribed_and_answered(wa_app) -> None:
    h = wa_app
    _link(h)
    h.cloud.files["media1"] = (b"OggS...", "audio/ogg")
    h.llm._script = [Turn("Rs 12,000 last month.")]
    h.post({"type": "audio", "audio": {"id": "media1", "mime_type": "audio/ogg; codecs=opus", "voice": True}})
    assert h.texts()[-2:] == ["You said: “How much did I spend on groceries?”", "Rs 12,000 last month."]


def test_a_pdf_statement_is_previewed_and_photos_are_not_supported(wa_app) -> None:
    h = wa_app
    _link(h)
    rows = running_rows(Decimal("15000.00"), [(date(2026, 11, 1), "SALARY CREDIT ABC PVT LTD", "85000.00", "credit"),
                                              (date(2026, 11, 2), "POS PURCHASE IMTIAZ SUPER MARKET", "6450.50", "debit")])
    h.cloud.files["pdf1"] = (to_pdf(rows, "grid"), "application/pdf")
    h.post({"type": "document", "document": {"id": "pdf1", "mime_type": "application/pdf", "filename": "nov.pdf"}})
    assert h.last()["type"] == "buttons" and h.last()["text"].startswith("Found 2 new transactions in that statement")
    h.cloud.files["junk"] = (b"not a pdf", "application/pdf")
    h.post({"type": "document", "document": {"id": "junk", "mime_type": "application/pdf"}})
    assert "could not read that statement" in h.last()["text"]
    h.post({"type": "image", "image": {"id": "img", "mime_type": "image/jpeg"}})
    assert "Photos" in h.last()["text"]


# ---- alerts and the 24-hour window ----------------------------------------------------------------------


def test_alerts_respect_opt_in_the_window_and_templates(wa_app, monkeypatch) -> None:
    h = wa_app
    _link(h)
    items = [("budget:Groceries:2026-12:over", "- Your Groceries budget is over (Rs 30,000 of Rs 27,000).")]
    monkeypatch.setattr(service, "_alert_items", lambda session, user, today: items)
    with _session_factory()() as session:
        assert service.send_alerts(session, h.cloud) == 0  # not opted in
    assert h.client.put("/api/whatsapp/alerts", json={"enabled": True}).json()["alerts"] is True
    with _session_factory()() as session:
        before = len(h.cloud.sent)
        assert service.send_alerts(session, h.cloud) == 1  # inside the window: free text
        assert h.cloud.sent[-1]["text"].startswith("FinAI alert\n- Your Groceries budget is over")
        assert service.send_alerts(session, h.cloud) == 0  # not twice
        assert len(h.cloud.sent) == before + 1
        items.append(("bill:IESCO:2026-12-08", "- IESCO (Rs 6,000) is due tomorrow."))
        later = datetime.now(UTC) + timedelta(hours=25)
        assert service.send_alerts(session, h.cloud, now=later) == 0  # window closed, no template: waits
        assert service.send_alerts(session, h.cloud, template="finai_alert", now=later) == 1
        assert h.cloud.sent[-1] == {"to": ME, "type": "template", "name": "finai_alert",
                                    "params": ["IESCO (Rs 6,000) is due tomorrow."]}


def test_alert_items_come_from_the_users_data(client) -> None:
    with _session_factory()() as session:
        seed_demo(session, today=date.today())
        session.commit()
        user = session.scalar(select(User).where(User.email == DEMO_EMAIL))
        items = service._alert_items(session, user, date.today())
    assert all(key and line.startswith("- ") for key, line in items)
    assert len({k for k, _ in items}) == len(items)


def test_whatsapp_text_is_plain() -> None:
    md = "## Spending\n**Total**: Rs 5,000\n\n| Category | Amount |\n| --- | ---: |\n| Groceries | Rs 3,000 |\n[app](http://x)"
    assert service.plain(md) == "Spending\n*Total*: Rs 5,000\n\nCategory · Amount\nGroceries · Rs 3,000\napp"
    assert service.masked("923001234567") == "+92 ••• 4567"


def test_seen_messages_are_stored_once(wa_app) -> None:
    wa_app.text("x", sender=STRANGER, mid="wamid.A")
    with _session_factory()() as session:
        assert session.scalar(select(func.count(WhatsAppMessage.id)).where(WhatsAppMessage.wa_message_id == "wamid.A")) == 1


def test_linking_a_number_to_another_account_moves_it(wa_app) -> None:
    h = wa_app
    _link(h)
    # A second FinAI account, signed in elsewhere, links the same phone.
    other = TestClient(h.client.app)
    token = other.post("/api/auth/register", json={"email": "usman@example.com", "password": "correct horse",
                                                   "full_name": "Usman Ali"}).json()["access_token"]
    other.headers["Authorization"] = f"Bearer {token}"
    code = other.post("/api/whatsapp/link-code").json()["code"]
    h.text(f"link {code}")
    reply = h.texts()[-1]
    assert "Linked! Hi Usman" in reply and "no longer linked to Sana Test" in reply
    assert other.get("/api/whatsapp/status").json()["linked"] is True
    assert h.client.get("/api/whatsapp/status").json()["linked"] is False
    # Messages from the number now reach the second account's assistant.
    h.llm._script = [Turn("Hi Usman!")]
    h.text("hi")
    assert h.texts()[-1] == "Hi Usman!"
    with _session_factory()() as session:
        usman = session.scalar(select(User).where(User.email == "usman@example.com"))
        chat = session.scalar(select(WhatsAppLink.conversation_id).where(WhatsAppLink.user_id == usman.id))
        assert session.get(Conversation, chat).user_id == usman.id


def test_a_refused_reply_is_shown_on_settings(wa_app) -> None:
    h = wa_app
    _link(h)
    h.cloud.not_allowed.add(ME)
    h.llm._script = [Turn("Rs 0.")]
    h.text("how much did I spend?")
    status = h.client.get("/api/whatsapp/status").json()
    assert "recipient list" in status["send_error"]
    h.cloud.not_allowed.clear()
    h.text("unlink")
    assert h.client.get("/api/whatsapp/status").json()["send_error"] is None


def test_a_failure_while_handling_still_gets_a_reply(wa_app, monkeypatch) -> None:
    h = wa_app
    _link(h)

    def broken(self, msg, link, user, text):
        raise RuntimeError("boom")

    monkeypatch.setattr(service.Channel, "_ask", broken)
    assert h.text("how much did I spend?").status_code == 200
    assert h.texts()[-1] == service.SORRY
