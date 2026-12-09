"""One live voice conversation: browser audio over WebRTC, Gemini Live native audio, the shared tools.

The pipeline is Pipecat's: SmallWebRTC in, the user and assistant context aggregators around
`GeminiLiveLLMService`, SmallWebRTC out. Gemini Live does speech in, speech out, turn-taking
and barge-in (it stops, and Pipecat drops the audio still queued, as soon as the user speaks).
Tools are the text assistant's own (`finai.agent`), run through `Assistant.call_tool` for this
user, so scoping and confirm-before-write are the same code; a spoken "yes" goes through
`answer_pending_change`. Transcripts and tool activity are stored in the same conversation
history, so the chat shows them, and pushed to the page as RTVI server messages.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import date, datetime

from loguru import logger
from sqlalchemy import select

from finai.agent import TOOL_BY_NAME, VOICE_TOOLS, Assistant, action_view
from finai.agent.prompt import system_prompt
from finai.config import get_settings
from finai.db import _session_factory
from finai.models import ChatMessage, Conversation, User

RECENT_TURNS = 12  # earlier text turns carried into a voice session that continues a chat


def tidy(text: str | None) -> str:
    """Transcript pieces arrive glued ("last month.You spent"); put the spaces back."""
    text = re.sub(r"([.!?,;:])(?=[A-Za-z])", r"\1 ", text or "")
    return re.sub(r"\s+", " ", text).strip()


class VoiceStore:
    """The database side of a voice session. Its own session; calls run one at a time in a thread."""

    def __init__(self, user_id: uuid.UUID, conversation_id: uuid.UUID | None, today: date | None = None) -> None:
        self._session = _session_factory()()
        self._lock = asyncio.Lock()
        try:
            user = self._session.get(User, user_id)
            if user is None:
                raise LookupError("user")
            self.user = user
            self.bot = Assistant(self._session, user, None, today, tools=VOICE_TOOLS)
            convo = self.bot.find(conversation_id)  # a deleted conversation starts a new one
            if convo is not None:
                self.convo = convo
            else:
                self.convo = Conversation(user_id=user.id, title=f"Voice chat, {datetime.now():%d %b %H:%M}")
                self._session.add(self.convo)
            self._session.commit()  # ends the read transaction too, so no lock is held while the call runs
        except BaseException:
            self._session.close()  # a refused start must not leave a connection idle in a transaction
            raise

    def prompt(self) -> str:
        box = self.bot._box
        text = system_prompt(self.user.full_name, box.today, box.accounts(), box.categories(), voice=True)
        self._session.commit()  # end the read; a call can last minutes
        return text

    def recent(self) -> list[dict]:
        """Earlier user and assistant text of this conversation, as context messages."""
        rows = list(self._session.scalars(
            select(ChatMessage).where(ChatMessage.conversation_id == self.convo.id,
                                      ChatMessage.role.in_(("user", "model")))
            .order_by(ChatMessage.seq.desc()).limit(RECENT_TURNS)))[::-1]
        self._session.commit()
        return [{"role": "user" if m.role == "user" else "assistant", "content": m.content["text"]}
                for m in rows if m.content.get("text")]

    async def _run(self, fn, *args):
        async with self._lock:
            return await asyncio.to_thread(fn, *args)

    def _commit_record(self, role: str, content: dict) -> None:
        self.bot.record(self.convo, role, {**content, "voice": True})
        self._session.commit()

    async def said(self, role: str, text: str) -> None:
        text = tidy(text)
        if text:
            await self._run(self._commit_record, role, {"text": text})

    def _call(self, name: str, args: dict) -> tuple[dict, str, dict | None]:
        label = TOOL_BY_NAME[name].activity(args) if name in TOOL_BY_NAME else (
            "Saved the change you confirmed" if args.get("accept") else "Cancelled the change")
        before = self.bot.pending(self.convo)
        response, action = self.bot.call_tool(self.convo, name, args)
        # Stored like the text loop does: the activity on a model turn, the card on a tool turn.
        self.bot.record(self.convo, "model", {"text": "", "calls": [], "activities": [label], "voice": True})
        card = action_view(action) if action else None
        if card is None and before is not None and name == "answer_pending_change":
            self._session.refresh(before)
            card = action_view(before)
        self.bot.record(self.convo, "tool", {"results": [], "actions": [card["id"]] if action else [], "voice": True})
        self._session.commit()
        return response, label, card

    async def call(self, name: str, args: dict) -> tuple[dict, str, dict | None]:
        return await self._run(self._call, name, args)

    def _resolve(self, action_id: uuid.UUID, accept: bool) -> dict:
        view = self.bot.resolve(action_id, accept)
        self._session.commit()
        return view

    async def resolve(self, action_id: uuid.UUID, accept: bool) -> dict:
        return await self._run(self._resolve, action_id, accept)

    async def close(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self._session.close)


async def run_voice(connection, user_id: uuid.UUID, conversation_id: uuid.UUID | None = None, *,
                    today: date | None = None, on_event: Callable[[dict], Awaitable[None]] | None = None) -> None:
    """Run the bot for one WebRTC connection until the browser hangs up.

    `today` pins the date (the voice evaluation uses the bench's); `on_event` sees every message sent to
    the page plus what each side said, for the evaluation.
    """
    from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
    from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
    from pipecat.frames.frames import LLMMessagesAppendFrame, LLMRunFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
    from pipecat.processors.frameworks.rtvi import RTVIServerMessageFrame
    from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
    from pipecat.services.llm_service import FunctionCallParams
    from pipecat.transports.base_transport import TransportParams
    from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
    from pipecat.workers.runner import WorkerRunner

    s = get_settings()
    store = await asyncio.to_thread(VoiceStore, user_id, conversation_id, today)
    transport = SmallWebRTCTransport(
        webrtc_connection=connection,
        params=TransportParams(audio_in_enabled=True, audio_out_enabled=True),
    )
    tools = ToolsSchema(standard_tools=[
        FunctionSchema(name=t.name, description=t.description, properties=t.parameters.get("properties", {}),
                       required=t.parameters.get("required", []))
        for t in VOICE_TOOLS])
    prompt = await asyncio.to_thread(store.prompt)
    llm = GeminiLiveLLMService(
        api_key=s.gemini_api_key,
        settings=GeminiLiveLLMService.Settings(model=f"models/{s.gemini_live_model}", voice=s.gemini_live_voice,
                                               system_instruction=prompt),
        http_options={"api_version": s.gemini_live_api_version},
        inference_on_context_initialization=False,  # listen first, like a phone call
    )
    context = LLMContext(messages=await asyncio.to_thread(store.recent), tools=tools)
    pair = LLMContextAggregatorPair(context)
    worker: PipelineWorker | None = None

    async def tell(data: dict) -> None:
        if on_event is not None:
            await on_event(data)
        if worker is not None:
            await worker.queue_frame(RTVIServerMessageFrame(data={"finai": True, **data}))

    async def on_tool(params: FunctionCallParams) -> None:
        try:
            response, label, card = await store.call(params.function_name, dict(params.arguments or {}))
        except Exception as exc:  # noqa: BLE001 - a failed tool must not end the call
            logger.exception("voice tool failed")
            response, label, card = {"error": f"That did not work ({type(exc).__name__})."}, "A lookup failed", None
        await tell({"type": "activity", "label": label, "tool": params.function_name})
        if card:
            await tell({"type": "action", "action": card})
        await params.result_callback(response)

    for tool in VOICE_TOOLS:
        llm.register_function(tool.name, on_tool)

    @pair.user().event_handler("on_user_turn_message_added")
    async def _user_said(_, message) -> None:
        await store.said("user", message.content)
        if on_event is not None:
            await on_event({"type": "said", "role": "user", "text": tidy(message.content)})

    @pair.assistant().event_handler("on_assistant_turn_stopped")
    async def _bot_said(_, message) -> None:
        await store.said("model", message.content)
        if on_event is not None:
            await on_event({"type": "said", "role": "model", "text": tidy(message.content)})

    pipeline = Pipeline([transport.input(), pair.user(), llm, transport.output(), pair.assistant()])
    worker = PipelineWorker(pipeline, params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
                            idle_timeout_secs=300)

    @worker.rtvi.event_handler("on_client_message")
    async def _client_message(_, message) -> None:
        # The confirm card's buttons work during a call too.
        data = getattr(message, "data", None) or {}
        if getattr(message, "type", "") == "resolve-action" and data.get("id"):
            view = await store.resolve(uuid.UUID(data["id"]), bool(data.get("accept")))
            await tell({"type": "action", "action": view})
            note = "confirmed and saved" if view["status"] == "done" else "cancelled"
            # The model hears it with the next turn; it does not answer on its own.
            await worker.queue_frame(LLMMessagesAppendFrame(
                messages=[{"role": "user", "content": f"[FinAI app note] On the screen the user {note}: {view['summary']}."}],
                run_llm=False))

    async def announce_ready() -> None:
        # Pipecat has no event for "the Gemini session is open", and audio sent before then is lost, so
        # the page waits for this message before it says "Listening". The flag is Pipecat's own (1.18).
        for _ in range(200):
            if getattr(llm, "_ready_for_realtime_input", True):
                break
            await asyncio.sleep(0.1)
        await tell({"type": "ready"})

    background: set[asyncio.Task] = set()

    @transport.event_handler("on_client_connected")
    async def _connected(_, __) -> None:
        await tell({"type": "conversation", "id": str(store.convo.id), "title": store.convo.title})
        # Hands the service its first context (earlier turns of this chat, if any); with
        # inference_on_context_initialization off it seeds the session and waits for the user.
        await worker.queue_frame(LLMRunFrame())
        task = asyncio.create_task(announce_ready())
        background.add(task)
        task.add_done_callback(background.discard)

    @transport.event_handler("on_client_disconnected")
    async def _disconnected(_, __) -> None:
        await worker.cancel()

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    try:
        await runner.run()
    finally:
        await store.close()


__all__ = ["VoiceStore", "run_voice", "tidy"]
