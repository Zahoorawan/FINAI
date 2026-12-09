"""Milestone 7: live voice. The database side of a call, the shared tools and the offer API (no network, no audio)."""

import asyncio
import json
import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from finai import voice
from finai.agent import ANSWER_CHANGE, TOOLS, VOICE_TOOLS, Toolbox, assistant
from finai.agent.prompt import system_prompt
from finai.auth.service import register
from finai.db import _session_factory
from finai.demo import DEMO_EMAIL, seed_demo
from finai.evaluation.voice_eval import spoken_numbers
from finai.ingestion.types import ParsedTxn
from finai.ledger import Ledger
from finai.models import ChatMessage, PendingAction, Transaction, User
from finai.voice.session import VoiceStore, tidy

TODAY = date.today()


@pytest.fixture
def people(client):
    with _session_factory()() as session:
        seed_demo(session, today=TODAY)
        other = register(session, "other@example.com", "another password", "Other Person")
        session.commit()
        yield session, session.scalar(select(User).where(User.email == DEMO_EMAIL)), other


def _store(user: User, conversation_id=None) -> VoiceStore:
    return VoiceStore(user.id, conversation_id, TODAY)


def test_voice_uses_the_text_assistants_tools() -> None:
    names = [t.name for t in VOICE_TOOLS]
    assert names == [t.name for t in TOOLS] + [ANSWER_CHANGE.name]
    for t in VOICE_TOOLS:  # nothing the model can name picks the user
        assert "user_id" not in json.dumps(t.parameters)


def test_the_voice_prompt_adds_spoken_rules() -> None:
    text = system_prompt("Sana", TODAY, [], [], voice=True)
    assert "forty-five thousand rupees" in text and "answer_pending_change" in text
    assert "answer_pending_change" not in system_prompt("Sana", TODAY, [], [])


def test_a_read_tool_answers_for_this_user_only(people) -> None:
    session, me, other = people

    async def run():
        mine, theirs = _store(me), _store(other)
        try:
            a = await mine.call("month_summary", {"month": TODAY.strftime("%Y-%m")})
            b = await theirs.call("month_summary", {"month": TODAY.strftime("%Y-%m")})
            return a, b
        finally:
            await mine.close()
            await theirs.close()

    (resp_a, label_a, card_a), (resp_b, _, _) = asyncio.run(run())
    assert label_a and card_a is None
    assert resp_a != resp_b  # the demo has spending this month, the new user has none


def test_a_spoken_yes_saves_the_proposed_change(people) -> None:
    session, me, _ = people

    async def run():
        store = _store(me)
        try:
            _, _, card = await store.call("log_transaction", {"amount": 450, "description": "chai and samosay"})
            _, label, done = await store.call("answer_pending_change", {"accept": True})
            return store.convo.id, card, label, done
        finally:
            await store.close()

    convo_id, card, label, done = asyncio.run(run())
    assert card["status"] == "pending" and "450" in card["summary"]
    assert label == "Saved the change you confirmed"
    assert done["id"] == card["id"] and done["status"] == "done"
    session.expire_all()
    saved = session.scalar(select(Transaction).where(Transaction.user_id == me.id, Transaction.amount == Decimal("450")))
    assert saved is not None
    # The call is in the chat history: the activity lines and the card.
    roles = [m.role for m in session.scalars(select(ChatMessage).where(ChatMessage.conversation_id == convo_id))]
    assert roles.count("model") == 2 and roles.count("tool") == 2


def test_a_spoken_no_cancels_and_nothing_is_saved(people) -> None:
    session, me, _ = people

    async def run():
        store = _store(me)
        try:
            await store.call("set_budget", {"category": "dining", "monthly_limit": 15000})
            return await store.call("answer_pending_change", {"accept": False})
        finally:
            await store.close()

    _, label, card = asyncio.run(run())
    assert label == "Cancelled the change" and card["status"] == "cancelled"
    session.expire_all()
    assert session.scalar(select(PendingAction).where(PendingAction.user_id == me.id, PendingAction.status == "pending")) is None


def test_the_card_buttons_work_during_a_call(people) -> None:
    session, me, _ = people

    async def run():
        store = _store(me)
        try:
            _, _, card = await store.call("add_goal_contribution", {"goal": "emergency", "amount": 5000})
            return await store.resolve(uuid.UUID(card["id"]), True)
        finally:
            await store.close()

    assert asyncio.run(run())["status"] == "done"


def test_transcripts_are_kept_in_the_same_history(people) -> None:
    session, me, _ = people

    async def run():
        store = _store(me)
        try:
            await store.said("user", "Pichle mahine groceries pe kitna kharch hua?")
            await store.said("model", "Last month you spent forty thousand rupees on groceries.Anything else?")
            await store.said("model", "   ")
            return store.convo.id
        finally:
            await store.close()

    convo_id = asyncio.run(run())
    items = assistant(session, me, None).transcript(convo_id)
    assert items == [
        {"role": "user", "text": "Pichle mahine groceries pe kitna kharch hua?"},
        {"role": "assistant", "text": "Last month you spent forty thousand rupees on groceries. Anything else?"},
    ]
    stored = session.scalars(select(ChatMessage).where(ChatMessage.conversation_id == convo_id)).all()
    assert all(m.content.get("voice") for m in stored)


def test_a_call_continues_a_chat_with_its_earlier_turns(people) -> None:
    session, me, other = people

    async def run():
        first = _store(me)
        await first.said("user", "How much did I spend on dining?")
        await first.said("model", "Rs 12,000 this month.")
        convo_id = first.convo.id
        await first.close()
        again = _store(me, convo_id)
        try:
            return convo_id, again.recent(), again.prompt()
        finally:
            await again.close()

    convo_id, recent, prompt = asyncio.run(run())
    assert recent == [{"role": "user", "content": "How much did I spend on dining?"},
                      {"role": "assistant", "content": "Rs 12,000 this month."}]
    assert "speaking, not writing" in prompt.lower() or "short" in prompt.lower()
    # Someone else's chat cannot be continued: the call starts a new chat of their own instead.
    theirs = _store(other, convo_id)
    try:
        assert theirs.convo.id != convo_id and theirs.convo.user_id == other.id and theirs.recent() == []
    finally:
        asyncio.run(theirs.close())


def test_a_call_on_a_deleted_chat_starts_a_new_one(people) -> None:
    _, me, _ = people
    store = _store(me, uuid.uuid4())  # an id the page kept after the chat was deleted
    try:
        assert store.convo.user_id == me.id and store.recent() == []
    finally:
        asyncio.run(store.close())


def test_offer_api_needs_sign_in_and_owns_its_calls(client, people, monkeypatch) -> None:
    session, me, _ = people
    token = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "12345678"}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/voice/offer", json={"sdp": "x", "type": "offer"}).status_code == 401
    assert client.get("/api/voice/status").status_code == 401
    # Someone else's (or no) call: ICE candidates are refused.
    voice._owners["pc-of-someone-else"] = uuid.uuid4()
    body = {"pc_id": "pc-of-someone-else", "candidates": [{"candidate": "c", "sdp_mid": "0", "sdp_mline_index": 0}]}
    assert client.patch("/api/voice/offer", json=body, headers=h).status_code == 404
    assert client.post("/api/voice/offer", json={"sdp": "x", "type": "offer", "pc_id": "pc-of-someone-else"},
                       headers=h).status_code in (404, 503)
    # Without a key or Pipecat the page is told why.
    monkeypatch.setattr(voice, "available", lambda: (False, "Add FINAI_GEMINI_API_KEY"))
    status = client.get("/api/voice/status", headers=h).json()
    assert status == {"enabled": False, "model": status["model"], "reason": "Add FINAI_GEMINI_API_KEY"}
    assert client.post("/api/voice/offer", json={"sdp": "x", "type": "offer"}, headers=h).status_code == 503


def test_spoken_merchant_names_match_without_punctuation(people) -> None:
    session, _, other = people
    ledger = Ledger(session, other.id)
    acc = ledger.add_account("cash", "Cash")
    ledger.add_manual(ParsedTxn(txn_date=TODAY, amount=Decimal("2300"), direction="debit", merchant_raw="Al-Fatah"),
                      acc.id, "groceries")
    session.commit()
    box = Toolbox(session, other.id, TODAY)
    for said in ("Al Fatah", "alfatah", "AL-FATAH"):
        assert box.run("find_transactions", {"merchant": said})["matching"] == 1, said
    assert box.run("find_transactions", {"merchant": "Al Baik"})["matching"] == 0


def test_transcript_tidying_and_spoken_numbers() -> None:
    assert tidy(" last month.You spent Rs 1,200.50 today.  OK ") == "last month. You spent Rs 1,200.50 today. OK"
    assert spoken_numbers("one lakh forty-nine thousand four hundred and sixty-two rupees, and Rs 1,200") == [
        1200.0, 149462.0]
    assert spoken_numbers("forty-five thousand rupees") == [45000.0]
