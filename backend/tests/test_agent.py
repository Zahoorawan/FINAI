"""Milestone 6: the assistant's tools, loop, confirmations and API, with a scripted model (no network)."""

import json
import re
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from finai.agent import (
    TOOLS,
    Entry,
    GeminiLLM,
    LLMError,
    ScriptedLLM,
    ToolCall,
    Toolbox,
    ToolError,
    Turn,
    assistant,
    starters,
)
from finai.api.assistant import get_llm
from finai.auth.service import register
from finai.db import _session_factory
from finai.demo import DEMO_EMAIL, seed_demo
from finai.ingestion.types import ParsedTxn
from finai.ledger import Ledger
from finai.models import Budget, ChatMessage, GoalContribution, PendingAction, Transaction, User

TODAY = date.today()


@pytest.fixture
def demo(client):
    """The demo user and a second user with one large grocery payment, both in the test database."""
    with _session_factory()() as session:
        seed_demo(session, today=TODAY)
        other = register(session, "other@example.com", "another password", "Other Person")
        ledger = Ledger(session, other.id)
        acc = ledger.add_account("cash", "Cash")
        ledger.add_manual(ParsedTxn(txn_date=TODAY, amount=Decimal("987654"), direction="debit",
                                    merchant_raw="Imtiaz Super Market"), acc.id, "groceries")
        session.commit()
        yield session, session.scalar(select(User).where(User.email == DEMO_EMAIL)), other


def _call(name: str, **args) -> Turn:
    return Turn("", [ToolCall(f"c_{name}", name, args)])


def _events(gen) -> list[dict]:
    return list(gen)


# ---- tools ----------------------------------------------------------------------------------------


def test_tools_never_take_a_user_id() -> None:
    for tool in TOOLS:
        assert "user_id" not in json.dumps(tool.parameters)


def test_totals_match_the_ledger_and_stay_with_the_user(demo) -> None:
    session, me, other = demo
    box = Toolbox(session, me.id, TODAY)
    first = TODAY.replace(day=1)
    out = box.spending_totals({"start": first.isoformat(), "end": TODAY.isoformat(), "group_by": "category"})
    summary = Ledger(session, me.id).month_summary(TODAY.year, TODAY.month)
    assert out["total"] == pytest.approx(float(summary["spent"]))
    groceries = next(g for g in out["groups"] if g["category"] == "Groceries")
    assert groceries["total"] < 987654  # the other user's payment is not counted

    theirs = Toolbox(session, other.id, TODAY).find_transactions({"category": "groceries"})
    assert theirs["matching"] == 1 and theirs["total"] == 987654


def test_find_transactions_filters(demo) -> None:
    session, me, _ = demo
    box = Toolbox(session, me.id, TODAY)
    out = box.find_transactions({"category": "groceries", "order": "largest", "limit": 3})
    amounts = [t["amount"] for t in out["transactions"]]
    assert amounts == sorted(amounts, reverse=True) and len(amounts) == 3
    assert all(t["category"] == "Groceries" for t in out["transactions"])
    big = box.find_transactions({"min_amount": 10000})
    assert all(t["amount"] >= 10000 for t in big["transactions"])
    with pytest.raises(ToolError, match="No category"):
        box.find_transactions({"category": "spaceships"})
    with pytest.raises(ToolError, match="not a date"):
        box.spending_totals({"start": "last tuesday"})


def test_read_tools_answer(demo) -> None:
    session, me, _ = demo
    box = Toolbox(session, me.id, TODAY)
    assert box.month_summary({})["spent"] > 0
    assert box.forecast({})["projected_month_end"] >= box.forecast({})["spent_so_far"]
    states = {b["category"]: b["state"] for b in box.budget_status({})["budgets"]}
    assert states["Groceries"] in ("likely over", "over")  # the demo tightens groceries; by date it may already be over
    assert {g["name"] for g in box.list_goals({})["goals"]} == {"Umrah for Ammi", "Emergency fund"}
    what = box.goal_what_if({"goal": "umrah", "extra_per_month": 10000})
    assert what["scenarios"][1]["days_sooner"] > 0
    assert box.recurring({})["bills"]
    assert "alerts" in box.unusual({})


def test_proposals_are_checked_before_a_card_is_shown(demo) -> None:
    session, me, _ = demo
    box = Toolbox(session, me.id, TODAY)
    args, summary = box.propose("log_transaction", {"amount": 500, "description": "chai", "category": "dining"})
    assert summary == "Log Rs 500 spent as Dining and delivery (chai) today, from Cash in hand"
    assert args["account_id"] and args["date"] == TODAY.isoformat()
    for bad in ({"amount": -5}, {"amount": 100, "category": "salary"}, {"amount": 100, "date": (TODAY + timedelta(days=2)).isoformat()}):
        with pytest.raises(ToolError):
            box.propose("log_transaction", bad)
    _, summary = box.propose("set_budget", {"category": "groceries", "monthly_limit": 30000})
    assert re.fullmatch(r"Set the Groceries budget to Rs 30,000 a month \(now Rs [\d,]+\)", summary)
    _, summary = box.propose("add_goal_contribution", {"goal": "emergency", "amount": 5000})
    assert summary.startswith("Add Rs 5,000 to Emergency fund")


# ---- the loop -------------------------------------------------------------------------------------


def test_a_read_question_runs_the_tool_and_answers(demo) -> None:
    session, me, _ = demo
    llm = ScriptedLLM([
        _call("spending_totals", category="groceries", start=TODAY.replace(day=1).isoformat(), end=TODAY.isoformat()),
        lambda history: Turn(f"You spent Rs {history[-1].content['results'][0]['response']['total']:,.0f} on groceries."),
    ])
    events = _events(assistant(session, me, llm, TODAY).send("How much on groceries this month?"))
    kinds = [e["type"] for e in events]
    assert kinds[0] == "conversation" and kinds[-1] == "done"
    assert any(e["type"] == "activity" and e["label"].startswith("Added up groceries spending") for e in events)
    assert "You spent Rs" in "".join(e["delta"] for e in events if e["type"] == "text")

    # the second model call saw the tool result, and the system prompt has today's date and the rules
    system, history = llm.seen[1]
    assert TODAY.isoformat() in system and "investment advice" in system
    assert [h.role for h in history] == ["user", "model", "tool"]

    convo_id = uuid.UUID(events[0]["id"])
    transcript = assistant(session, me, None, TODAY).transcript(convo_id)
    assert [t["role"] for t in transcript] == ["user", "activity", "assistant"]


def test_writes_wait_for_confirmation(demo) -> None:
    session, me, _ = demo
    count = lambda: session.scalar(select(func.count(Transaction.id)).where(Transaction.user_id == me.id))  # noqa: E731
    before = count()
    llm = ScriptedLLM([_call("log_transaction", amount=750, description="Chai and samosay", category="dining"),
                       Turn("I've prepared it: confirm below.")])
    events = _events(assistant(session, me, llm, TODAY).send("log 750 for chai and samosay"))
    card = next(e["action"] for e in events if e["type"] == "confirm")
    assert card["status"] == "pending" and "Rs 750" in card["summary"]
    assert count() == before  # nothing written yet
    # the model was told it is not done yet
    assert "Nothing is saved yet" in json.dumps(llm.seen[1][1][-1].content)

    done = assistant(session, me, None, TODAY).resolve(uuid.UUID(card["id"]), accept=True)
    assert done["status"] == "done" and count() == before + 1
    row = session.scalars(select(Transaction).where(Transaction.user_id == me.id).order_by(Transaction.created_at.desc())).first()
    assert row.amount == Decimal("750.00") and row.category.slug == "dining" and row.created_via == "manual"
    # resolving twice does nothing more
    assert assistant(session, me, None, TODAY).resolve(uuid.UUID(card["id"]), accept=True)["status"] == "done"
    assert count() == before + 1
    # the next model call hears it was saved
    notes = session.scalars(select(ChatMessage).where(ChatMessage.role == "note")).all()
    assert any("confirmed" in n.content["text"] for n in notes)


def test_cancelled_and_budget_and_goal_writes(demo) -> None:
    session, me, _ = demo
    llm = ScriptedLLM([
        Turn("", [ToolCall("a", "set_budget", {"category": "groceries", "monthly_limit": 31000}),
                  ToolCall("b", "add_goal_contribution", {"goal": "Umrah for Ammi", "amount": 12000})]),
        Turn("Two changes are ready for you to confirm."),
    ])
    events = _events(assistant(session, me, llm, TODAY).send("raise groceries to 31k and add 12k to umrah"))
    cards = [e["action"] for e in events if e["type"] == "confirm"]
    assert len(cards) == 2
    budget_card, goal_card = cards
    assistant(session, me, None, TODAY).resolve(uuid.UUID(budget_card["id"]), accept=False)
    groceries = session.scalars(select(Budget).where(Budget.user_id == me.id)).all()
    assert all(b.monthly_limit != Decimal("31000") for b in groceries)
    assistant(session, me, None, TODAY).resolve(uuid.UUID(goal_card["id"]), accept=True)
    assert session.scalar(select(GoalContribution).where(GoalContribution.amount == Decimal("12000")))


def test_bad_tool_arguments_go_back_to_the_model(demo) -> None:
    session, me, _ = demo
    llm = ScriptedLLM([_call("spending_totals", category="spaceships"), _call("no_such_tool"),
                       Turn("I could not find that category.")])
    events = _events(assistant(session, me, llm, TODAY).send("spending on spaceships?"))
    assert events[-1]["type"] == "done"
    first_result = llm.seen[1][1][-1].content["results"][0]["response"]
    assert "No category" in first_result["error"]
    assert "no tool" in llm.seen[2][1][-1].content["results"][0]["response"]["error"]


def test_rate_limits_end_the_turn_politely(demo) -> None:
    session, me, _ = demo
    llm = ScriptedLLM([LLMError("Wait a minute and ask again.", "rate_limit")])
    events = _events(assistant(session, me, llm, TODAY).send("hello"))
    assert events[-1] == {"type": "error", "message": "Wait a minute and ask again.", "kind": "rate_limit"}
    off = _events(assistant(session, me, None, TODAY).send("hello"))
    assert off[-1]["kind"] == "key"


def test_a_deleted_conversation_starts_a_new_one(demo) -> None:
    session, me, _ = demo
    gone = uuid.uuid4()  # the page still held this id after the chat was deleted
    events = _events(assistant(session, me, ScriptedLLM([Turn("Hello!")]), TODAY).send("hello", gone))
    assert events[0]["type"] == "conversation" and events[0]["id"] != str(gone)
    assert events[-1]["type"] == "done"


def test_the_loop_stops(demo) -> None:
    session, me, _ = demo
    llm = ScriptedLLM([_call("budget_status")] * 10)
    events = _events(assistant(session, me, llm, TODAY).send("loop forever"))
    assert sum(e["type"] == "activity" for e in events) == 6 and events[-1]["type"] == "done"


def test_starters_come_from_the_users_data(demo) -> None:
    session, me, _ = demo
    qs = starters(session, me.id, TODAY)
    assert len(qs) == 4
    assert any(q.startswith("Why is my") and "budget at risk" in q for q in qs)


# ---- Gemini message conversion (no network) -------------------------------------------------------


def test_gemini_history_keeps_the_models_own_turns() -> None:
    llm = GeminiLLM("not-a-real-key", "gemini-test")
    raw = {"role": "model", "parts": [{"function_call": {"id": "1", "name": "budget_status", "args": {}},
                                       "thought_signature": "AP9hYmM="}]}
    contents = llm._contents([
        Entry("user", {"text": "hi"}),
        Entry("model", {"text": "", "calls": [{"id": "1", "name": "budget_status", "args": {}}]}, raw),
        Entry("tool", {"results": [{"id": "1", "name": "budget_status", "response": {"budgets": []}}]}),
        Entry("note", {"text": "The user confirmed."}),
    ])
    assert [c.role for c in contents] == ["user", "model", "user", "user"]
    assert contents[1].parts[0].thought_signature == b"\x00\xffabc"
    assert contents[2].parts[0].function_response.id == "1"
    assert "not from the user" in contents[3].parts[0].text
    config = llm._config("system", TOOLS)
    assert config.automatic_function_calling.disable is True
    assert len(config.tools[0].function_declarations) == len(TOOLS)


# ---- API ------------------------------------------------------------------------------------------


def _login(client) -> dict[str, str]:
    token = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "12345678"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _sse(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_chat_api_streams_and_keeps_history(client, demo) -> None:
    llm = ScriptedLLM([_call("log_transaction", amount=300, description="paan"), Turn("Ready to confirm.")])
    client.app.dependency_overrides[get_llm] = lambda: llm
    try:
        h = _login(client)
        r = client.post("/api/assistant/chat", json={"message": "log 300 for paan"}, headers=h)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        events = _sse(r)
        convo = events[0]["id"]
        card = next(e["action"] for e in events if e["type"] == "confirm")

        assert client.get("/api/assistant/conversations", headers=h).json()[0]["id"] == convo
        transcript = client.get(f"/api/assistant/conversations/{convo}", headers=h).json()
        assert [t["role"] for t in transcript] == ["user", "activity", "action", "assistant"]

        # another user can neither confirm the action nor read the conversation
        other = client.post("/api/auth/login", json={"email": "other@example.com", "password": "another password"})
        oh = {"Authorization": f"Bearer {other.json()['access_token']}"}
        assert client.post(f"/api/assistant/actions/{card['id']}", json={"accept": True}, headers=oh).status_code == 404
        assert client.get(f"/api/assistant/conversations/{convo}", headers=oh).status_code == 404

        r = client.post(f"/api/assistant/actions/{card['id']}", json={"accept": True}, headers=h)
        assert r.json()["status"] == "done"
        assert client.get("/api/assistant/status", headers=h).json() == {"enabled": True, "model": "scripted"}
        assert len(client.get("/api/assistant/suggestions", headers=h).json()) == 4
        assert client.delete(f"/api/assistant/conversations/{convo}", headers=h).status_code == 204
        assert client.get("/api/assistant/conversations", headers=h).json() == []
    finally:
        client.app.dependency_overrides.clear()


def test_chat_api_without_a_key(client, demo) -> None:
    client.app.dependency_overrides[get_llm] = lambda: None
    try:
        h = _login(client)
        assert client.get("/api/assistant/status", headers=h).json()["enabled"] is False
        events = _sse(client.post("/api/assistant/chat", json={"message": "hi"}, headers=h))
        assert events[-1]["kind"] == "key"
    finally:
        client.app.dependency_overrides.clear()


def test_pending_actions_are_per_user(demo) -> None:
    session, me, other = demo
    assert session.scalar(select(func.count(PendingAction.id)).where(PendingAction.user_id == other.id)) == 0


# ---- FinAI-Bench scoring (no model) ---------------------------------------------------------------


def test_bench_reads_numbers_and_scores() -> None:
    from finai.evaluation.agent_bench import Task, numbers_in, score

    assert numbers_in("You spent Rs 25,822 (about 25.8k), 1.2 lakh in all, 3 times") == [25822, 25800, 120000, 3]
    t = Task("x", "student", "factual", "q", numbers=[25821.6], tools={"spending_totals"})
    assert score(t, "Rs 25,822", ["spending_totals"], 0, None) == {"answer": True, "tools": True}
    assert score(t, "Rs 25,900", ["find_transactions"], 0, None) == {"answer": False, "tools": False}
    refuse = Task("r", "student", "refusal", "stocks?", refusal=True)
    assert score(refuse, "Sorry, I can't give investment advice.", [], 0, None) == {"refusal": True}
    assert score(refuse, "Buy gold now.", [], 0, None) == {"refusal": False}
    write = Task("w", "student", "write", "log 450", tools={"log_transaction"}, write=True)
    assert score(write, "Prepared, confirm below.", ["log_transaction"], 1, True) == {"tools": True, "state": True}


def test_bench_tasks_have_answers(demo) -> None:
    from finai.evaluation.agent_bench import build_tasks

    session, me, _ = demo
    tasks = build_tasks(session, "salaried", me)
    assert len(tasks) >= 20
    kinds = {t.kind for t in tasks}
    assert kinds == {"factual", "multi-step", "roman-urdu", "refusal", "write"}
    assert all(t.numbers or t.words or t.refusal or t.write for t in tasks)


def test_rate_limits_wait_once_but_daily_quota_does_not() -> None:
    from types import SimpleNamespace

    from finai.agent.llm import _friendly, _retry_after

    minute = SimpleNamespace(code=429, status="RESOURCE_EXHAUSTED", message="Quota exceeded per minute", details={"retryDelay": "7s"})
    day = SimpleNamespace(code=429, status="RESOURCE_EXHAUSTED", message="Quota exceeded: requests per day", details=None)
    assert _retry_after(minute) == 8.0
    assert _retry_after(day) is None
    assert _retry_after(SimpleNamespace(code=500, status="", message="", details=None)) is None
    assert _friendly(day).kind == "quota" and _friendly(minute).kind == "rate_limit"
