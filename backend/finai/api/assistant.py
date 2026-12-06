"""Assistant endpoints: chat (streamed as server-sent events), history, confirm cards, starters."""

import json
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from finai.agent import LLM, AssistantError, assistant, default_llm, starters
from finai.api.deps import CurrentUser, DbSession
from finai.db import _session_factory
from finai.models import User

router = APIRouter(prefix="/assistant", tags=["assistant"])


def get_llm() -> LLM | None:
    """The model the assistant uses. Tests override this dependency with a scripted one."""
    return default_llm()


Model = Annotated[LLM | None, Depends(get_llm)]


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: uuid.UUID | None = None


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    updated_at: datetime


class ResolveIn(BaseModel):
    accept: bool


class StatusOut(BaseModel):
    enabled: bool
    model: str | None


@router.get("/status", response_model=StatusOut)
def status(_: CurrentUser, llm: Model) -> StatusOut:
    return StatusOut(enabled=llm is not None, model=getattr(llm, "name", None) if llm else None)


@router.get("/suggestions", response_model=list[str])
def suggestions(user: CurrentUser, session: DbSession) -> list[str]:
    return starters(session, user.id)


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(user: CurrentUser, session: DbSession, llm: Model) -> list[ConversationOut]:
    return [ConversationOut(id=c.id, title=c.title, updated_at=c.updated_at)
            for c in assistant(session, user, llm).conversations()]


@router.get("/conversations/{conversation_id}", response_model=list[dict])
def transcript(conversation_id: uuid.UUID, user: CurrentUser, session: DbSession, llm: Model) -> list[dict]:
    try:
        return assistant(session, user, llm).transcript(conversation_id)
    except AssistantError as exc:
        raise HTTPException(404, "No such conversation") from exc


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, session: DbSession, llm: Model) -> Response:
    try:
        assistant(session, user, llm).delete(conversation_id)
    except AssistantError as exc:
        raise HTTPException(404, "No such conversation") from exc
    session.commit()
    return Response(status_code=204)


@router.post("/actions/{action_id}", response_model=dict)
def resolve(action_id: uuid.UUID, body: ResolveIn, user: CurrentUser, session: DbSession, llm: Model) -> dict:
    try:
        return assistant(session, user, llm).resolve(action_id, body.accept)
    except AssistantError as exc:
        raise HTTPException(404, "No such action") from exc


@router.post("/chat")
def chat(body: ChatIn, user: CurrentUser, llm: Model) -> StreamingResponse:
    """Stream the reply as server-sent events, one JSON event per `data:` line (see finai.agent.assistant)."""
    user_id = user.id

    def events() -> Iterator[str]:
        # Its own session: the request's session closes when the endpoint returns, before streaming ends.
        with _session_factory()() as session:
            me = session.get(User, user_id)
            try:
                for event in assistant(session, me, llm).send(body.message, body.conversation_id):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except AssistantError:
                yield 'data: {"type": "error", "message": "That conversation no longer exists.", "kind": "input"}\n\n'
            except Exception:  # noqa: BLE001 - the stream must end with a readable message
                session.rollback()
                yield 'data: {"type": "error", "message": "Something went wrong on our side. Please try again.", "kind": "error"}\n\n'
                raise

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

