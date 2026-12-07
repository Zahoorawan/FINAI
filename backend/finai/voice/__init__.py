"""Live voice (milestone 7): talk to the assistant like a phone call.

One entry point, `router`: `POST /api/voice/offer` takes the browser's WebRTC offer (from
Pipecat's SmallWebRTC client) for the signed-in user and starts a `finai.voice.session`
bot on it; `PATCH /api/voice/offer` adds ICE candidates to that user's own connection.
Everything runs inside the API process, free and local apart from the Gemini Live call.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from finai.api.deps import CurrentUser
from finai.config import get_settings

router = APIRouter(prefix="/voice", tags=["voice"])

_handler = None
_owners: dict[str, uuid.UUID] = {}  # WebRTC peer connection id -> user id


def _webrtc():
    global _handler
    try:
        from pipecat.transports.smallwebrtc.request_handler import SmallWebRTCRequestHandler
    except ImportError as exc:  # pipecat-ai[google,webrtc] not installed
        raise HTTPException(503, "Voice needs pipecat-ai: pip install -r requirements-voice.txt") from exc
    if _handler is None:
        from pipecat.transports.smallwebrtc.request_handler import IceServer

        _handler = SmallWebRTCRequestHandler(ice_servers=[IceServer(urls=u) for u in get_settings().voice_ice_servers])
    return _handler


class OfferIn(BaseModel):
    sdp: str
    type: str
    pc_id: str | None = None
    restart_pc: bool | None = None
    requestData: dict[str, Any] | None = None  # noqa: N815 - the JS client's field name
    request_data: dict[str, Any] | None = None


class CandidateIn(BaseModel):
    candidate: str
    sdp_mid: str
    sdp_mline_index: int


class PatchIn(BaseModel):
    pc_id: str
    candidates: list[CandidateIn]


class VoiceStatus(BaseModel):
    enabled: bool
    model: str
    reason: str | None = None


def available() -> tuple[bool, str | None]:
    if not get_settings().gemini_api_key:
        return False, "Add FINAI_GEMINI_API_KEY to backend/.env and restart the API."
    try:
        import pipecat.transports.smallwebrtc.request_handler  # noqa: F401
        import pipecat.services.google.gemini_live.llm  # noqa: F401
    except ImportError:
        return False, "Install the voice extras: pip install -r requirements-voice.txt"
    return True, None


def warm() -> None:
    """Import the voice stack ahead of the first call (about 4 s cold), if it is installed."""
    try:
        import finai.voice.session  # noqa: F401
        import pipecat.pipeline.worker  # noqa: F401
        import pipecat.services.google.gemini_live.llm  # noqa: F401
        import pipecat.transports.smallwebrtc.transport  # noqa: F401
    except ImportError:
        pass


@router.get("/status", response_model=VoiceStatus)
def status(_: CurrentUser) -> VoiceStatus:
    ok, reason = available()
    return VoiceStatus(enabled=ok, model=get_settings().gemini_live_model, reason=reason)


@router.post("/offer")
async def offer(body: OfferIn, user: CurrentUser, background: BackgroundTasks) -> dict:
    ok, reason = available()
    if not ok:
        raise HTTPException(503, reason)
    if body.pc_id and _owners.get(body.pc_id) not in (None, user.id):
        raise HTTPException(404, "No such call")
    from pipecat.transports.smallwebrtc.request_handler import SmallWebRTCRequest

    from finai.voice.session import run_voice

    data = body.request_data or body.requestData or {}
    raw = data.get("conversation_id")
    try:
        conversation_id = uuid.UUID(raw) if raw else None
    except ValueError as exc:
        raise HTTPException(422, "conversation_id is not valid") from exc
    user_id = user.id

    async def start(connection) -> None:
        background.add_task(run_voice, connection, user_id, conversation_id)

    answer = await _webrtc().handle_web_request(
        request=SmallWebRTCRequest(sdp=body.sdp, type=body.type, pc_id=body.pc_id, restart_pc=body.restart_pc,
                                   request_data=data),
        webrtc_connection_callback=start,
    )
    if answer and answer.get("pc_id"):
        _owners[answer["pc_id"]] = user_id
    return answer or {}


@router.patch("/offer")
async def candidates(body: PatchIn, user: CurrentUser) -> dict:
    if _owners.get(body.pc_id) != user.id:
        raise HTTPException(404, "No such call")
    from pipecat.transports.smallwebrtc.request_handler import IceCandidate, SmallWebRTCPatchRequest

    await _webrtc().handle_patch_request(SmallWebRTCPatchRequest(
        pc_id=body.pc_id,
        candidates=[IceCandidate(candidate=c.candidate, sdp_mid=c.sdp_mid, sdp_mline_index=c.sdp_mline_index)
                    for c in body.candidates]))
    return {"status": "success"}


__all__ = ["available", "router", "warm"]
