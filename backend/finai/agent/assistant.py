"""One conversation turn: the user's message in, a stream of events out.

The loop asks the model, runs the read tools it calls (always for this user), turns
write calls into pending actions with a confirm card, and asks again until the model
answers in text or `MAX_STEPS` is reached. Everything is stored per user, so a chat can
be reopened and the model sees the same history next time.

Events, as dicts for the SSE stream:
- {"type": "conversation", "id", "title"}      first, so the page knows the chat
- {"type": "text", "delta"}                    reply text as it arrives
- {"type": "activity", "label"}                a tool ran ("Looked at November transactions")
- {"type": "confirm", "action": {...}}         a change waiting for the user
- {"type": "error", "message", "kind"}         friendly; the turn ends
- {"type": "done", "message_id"}
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from finai.agent.llm import LLM, Entry, LLMError, Turn
from finai.agent.prompt import system_prompt
from finai.agent.tools import ANSWER_CHANGE, TOOL_BY_NAME, TOOLS, Tool, Toolbox, ToolError
from finai.models import ChatMessage, Conversation, PendingAction, User

MAX_STEPS = 6  # model calls per user message
HISTORY_MESSAGES = 40  # recent messages sent to the model
MAX_MESSAGE_CHARS = 2000


class AssistantError(LookupError):
    pass


def action_view(a: PendingAction) -> dict:
    return {"id": str(a.id), "tool": a.tool, "summary": a.summary, "status": a.status,
            "error": (a.result or {}).get("error")}


class Assistant:
    def __init__(self, session: Session, user: User, llm: LLM | None, today: date | None = None,
                 tools: list[Tool] | None = None, channel: str = "web") -> None:
        self._session = session
        self._channel = channel  # web or whatsapp: how replies are written
        self._user = user
        self._llm = llm
        self._box = Toolbox(session, user.id, today)
        self._tools = tools or TOOLS

    # ---- conversations ------------------------------------------------------------------------

    def conversations(self) -> list[Conversation]:
        return list(self._session.scalars(
            select(Conversation).where(Conversation.user_id == self._user.id).order_by(Conversation.updated_at.desc())))

    def conversation(self, conversation_id: uuid.UUID) -> Conversation:
        c = self._session.get(Conversation, conversation_id)
        if c is None or c.user_id != self._user.id:
            raise AssistantError("conversation")
        return c

    def find(self, conversation_id: uuid.UUID | None) -> Conversation | None:
        """The user's conversation with this id, or None when there is no id or it no longer exists."""
        if not conversation_id:
            return None
        c = self._session.get(Conversation, conversation_id)
        return c if c is not None and c.user_id == self._user.id else None

    def delete(self, conversation_id: uuid.UUID) -> None:
        self._session.delete(self.conversation(conversation_id))
        self._session.flush()

    def transcript(self, conversation_id: uuid.UUID) -> list[dict]:
        """What the page shows: user and assistant bubbles, tool activity and confirm cards, in order."""
        c = self.conversation(conversation_id)
        actions = {str(a.id): a for a in self._session.scalars(
            select(PendingAction).where(PendingAction.conversation_id == c.id))}
        out: list[dict] = []
        for m in c.messages:
            if m.role == "user":
                out.append({"role": "user", "text": m.content.get("text", "")})
            elif m.role == "model":
                for label in m.content.get("activities", []):
                    out.append({"role": "activity", "label": label})
                if m.content.get("text"):
                    out.append({"role": "assistant", "text": m.content["text"]})
            elif m.role == "tool":
                for action_id in m.content.get("actions", []):
                    if action_id in actions:
                        out.append({"role": "action", "action": action_view(actions[action_id])})
        return out

    # ---- a turn -------------------------------------------------------------------------------

    def send(self, text: str, conversation_id: uuid.UUID | None = None) -> Iterator[dict]:
        text = (text or "").strip()[:MAX_MESSAGE_CHARS]
        if not text:
            yield {"type": "error", "message": "Type a question first.", "kind": "input"}
            return
        # A conversation deleted since the page opened it (or never saved) starts a new one instead of failing.
        convo = self.find(conversation_id)
        if convo is None:
            title = text if len(text) <= 60 else text[:57].rstrip() + "..."
            convo = Conversation(user_id=self._user.id, title=title)
            self._session.add(convo)
            self._session.flush()
        yield {"type": "conversation", "id": str(convo.id), "title": convo.title}
        self.record(convo, "user", {"text": text})
        self._session.commit()

        if self._llm is None:
            yield {"type": "error", "kind": "key",
                   "message": "The assistant is off: add FINAI_GEMINI_API_KEY to backend/.env and restart the API."}
            return

        system = system_prompt(self._user.full_name, self._box.today, self._box.accounts(), self._box.categories(),
                               whatsapp=self._channel == "whatsapp")
        last_id = None
        for _ in range(MAX_STEPS):
            turn = None
            try:
                for piece in self._llm.stream(system, self._history(convo), self._tools):
                    if isinstance(piece, Turn):
                        turn = piece
                    else:
                        yield {"type": "text", "delta": piece}
            except LLMError as exc:
                self._session.rollback()
                yield {"type": "error", "message": exc.message, "kind": exc.kind}
                return
            if turn is None:
                break
            calls = [c for c in turn.calls if c.name]
            activities = [TOOL_BY_NAME[c.name].activity(c.args) if c.name in TOOL_BY_NAME else "Tried an unknown tool"
                          for c in calls]
            msg = self.record(convo, "model", {"text": turn.text, "calls": [c.__dict__ for c in calls],
                                             "activities": activities, "model": turn.model}, turn.raw)
            last_id = msg.id
            if not calls:
                break
            results, action_ids = [], []
            for call, label in zip(calls, activities, strict=True):
                response, action = self.call_tool(convo, call.name, call.args)
                results.append({"id": call.id, "name": call.name, "response": response})
                yield {"type": "activity", "label": label}
                if action is not None:
                    action_ids.append(str(action.id))
                    yield {"type": "confirm", "action": action_view(action)}
            self.record(convo, "tool", {"results": results, "actions": action_ids})
            self._session.commit()
        convo.updated_at = func.now()
        self._session.commit()
        yield {"type": "done", "message_id": str(last_id) if last_id else None}

    def call_tool(self, convo: Conversation, name: str, args: dict) -> tuple[dict, PendingAction | None]:
        """Run one tool call for this user: a read answers, a write becomes a pending action.
        Shared by the text loop and the voice session."""
        if name == ANSWER_CHANGE.name and ANSWER_CHANGE in self._tools:
            return self._answer_spoken(convo, bool((args or {}).get("accept"))), None
        tool = TOOL_BY_NAME.get(name)
        if tool is None or tool not in self._tools:
            return {"error": f"There is no tool called {name}."}, None
        try:
            with self._session.begin_nested():  # a failed query undoes only itself
                if not tool.write:
                    return self._box.run(name, args or {}), None
                clean, summary = self._box.propose(name, args or {})
                action = PendingAction(user_id=self._user.id, conversation_id=convo.id, tool=name, args=clean,
                                       summary=summary, status="pending")
                self._session.add(action)
                self._session.flush()
            spoken = ANSWER_CHANGE in self._tools  # a voice call: the user answers out loud
            return {"status": "waiting for the user to confirm", "summary": summary,
                    "instruction": "Nothing is saved yet. Read it back in one short sentence and ask if you should "
                                   "save it; then call answer_pending_change with their answer." if spoken else
                                   "Nothing is saved yet. Tell the user in one line what you prepared and that "
                                   "they can confirm or cancel it below."}, action
        except ToolError as exc:
            return {"error": str(exc)}, None
        except (SQLAlchemyError, ValueError, TypeError) as exc:
            return {"error": f"That lookup failed ({type(exc).__name__}). Try simpler filters."}, None

    # ---- confirm cards ------------------------------------------------------------------------

    def pending(self, convo: Conversation) -> PendingAction | None:
        return self._session.scalars(
            select(PendingAction).where(PendingAction.conversation_id == convo.id, PendingAction.status == "pending")
            .order_by(PendingAction.created_at.desc())).first()

    def _answer_spoken(self, convo: Conversation, accept: bool) -> dict:
        """Voice: the user said yes or no to the change just read back to them."""
        action = self.pending(convo)
        if action is None:
            return {"error": "There is no change waiting for an answer."}
        view = self.resolve(action.id, accept)
        if view["status"] == "done":
            return {"status": "saved", "summary": view["summary"]}
        if view["status"] == "cancelled":
            return {"status": "cancelled, nothing saved", "summary": view["summary"]}
        return {"status": "failed", "error": view.get("error")}

    def resolve(self, action_id: uuid.UUID, accept: bool) -> dict:
        a = self._session.get(PendingAction, action_id)
        if a is None or a.user_id != self._user.id:
            raise AssistantError("action")
        if a.status != "pending":
            return action_view(a)
        convo = self.conversation(a.conversation_id)
        if not accept:
            a.status = "cancelled"
            self.record(convo, "note", {"text": f"The user cancelled: {a.summary}. Nothing was saved."})
        else:
            try:
                with self._session.begin_nested():
                    a.result = self._box.apply(a.tool, a.args)
                a.status = "done"
                self.record(convo, "note", {"text": f"The user confirmed and FinAI saved: {a.summary}."})
            except (ToolError, ValueError, LookupError) as exc:
                a.status, a.result = "failed", {"error": str(exc)}
                self.record(convo, "note", {"text": f"Saving failed: {a.summary}. {exc}"})
        self._session.commit()
        return action_view(a)

    # ---- storage ------------------------------------------------------------------------------

    def record(self, convo: Conversation, role: str, content: dict, raw: dict | None = None) -> ChatMessage:
        seq = (self._session.scalar(select(func.max(ChatMessage.seq)).where(ChatMessage.conversation_id == convo.id))
               or 0) + 1
        msg = ChatMessage(conversation_id=convo.id, seq=seq, role=role, content=content, raw=raw)
        self._session.add(msg)
        self._session.flush()
        return msg

    def _history(self, convo: Conversation) -> list[Entry]:
        rows = list(self._session.scalars(
            select(ChatMessage).where(ChatMessage.conversation_id == convo.id).order_by(ChatMessage.seq.desc())
            .limit(HISTORY_MESSAGES)))[::-1]
        # Start at a user message so a tool result never comes before its call.
        while rows and rows[0].role not in ("user", "note"):
            rows.pop(0)
        return [Entry(m.role, m.content, m.raw) for m in rows]
