"""The FinAI assistant (milestone 6): a Gemini agent over the user's own data.

One entry point, `assistant(session, user)`, gives an `Assistant` that streams a reply
to a message (`send`), lists and replays conversations, and applies or cancels the
changes it proposed (`resolve`). Tools live in `finai.agent.tools` and are always
scoped to the signed-in user on the server; write tools only take effect after the
user confirms. `default_llm()` builds the Gemini client from settings, or returns None
when no key is set.
"""

from datetime import date

from sqlalchemy.orm import Session

from finai.agent.assistant import Assistant, AssistantError, action_view
from finai.agent.llm import LLM, Entry, GeminiLLM, LLMError, ScriptedLLM, ToolCall, Turn
from finai.agent.suggest import starters
from finai.agent.tools import ANSWER_CHANGE, TOOL_BY_NAME, TOOLS, VOICE_TOOLS, Tool, Toolbox, ToolError
from finai.config import get_settings
from finai.models import User


def default_llm(min_interval: float | None = None) -> LLM | None:
    s = get_settings()
    if not s.gemini_api_key:
        return None
    return GeminiLLM(s.gemini_api_key, s.gemini_model, s.gemini_fallback_model, s.gemini_timeout_seconds,
                     s.gemini_min_interval_seconds if min_interval is None else min_interval)


def assistant(session: Session, user: User, llm: LLM | None, today: date | None = None, voice: bool = False,
              channel: str = "web") -> Assistant:
    """The assistant for one user. `voice=True` adds the spoken yes/no tool for pending changes;
    `channel="whatsapp"` asks for short plain-text replies."""
    return Assistant(session, user, llm, today, VOICE_TOOLS if voice else None, channel)


__all__ = [
    "ANSWER_CHANGE", "LLM", "TOOLS", "VOICE_TOOLS", "TOOL_BY_NAME", "Assistant", "AssistantError", "Entry", "GeminiLLM", "LLMError", "ScriptedLLM",
    "Tool", "ToolCall", "ToolError", "Toolbox", "Turn", "action_view", "assistant", "default_llm", "starters",
]
