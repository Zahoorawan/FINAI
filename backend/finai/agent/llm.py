"""Talking to the language model behind one small interface.

`LLM.stream(system, history, tools)` yields text as it arrives and ends with one `Turn`
(the full reply: text, tool calls, and the provider's own record of it). History is
provider-neutral (see `finai.models.ChatMessage`); `GeminiLLM` turns it into Gemini
contents and sends the model's own turns back unchanged, because Gemini 3 needs their
thought signatures for tool calling. `ScriptedLLM` replays fixed turns for tests.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from finai.agent.tools import Tool


class LLMError(RuntimeError):
    """The model could not answer. `message` is safe to show to the user."""

    def __init__(self, message: str, kind: str = "error") -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind  # rate_limit, quota, unavailable, key, error


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class Turn:
    text: str = ""
    calls: list[ToolCall] = field(default_factory=list)
    raw: dict | None = None  # the provider's own message, replayed as is
    model: str = ""


@dataclass(frozen=True)
class Entry:
    """One history item: role is user, model, tool or note; content as stored."""

    role: str
    content: dict
    raw: dict | None = None


class LLM(Protocol):
    name: str

    def stream(self, system: str, history: Sequence[Entry], tools: Sequence[Tool]) -> Iterator[str | Turn]: ...


# ---- Gemini --------------------------------------------------------------------------------------

_lock = threading.Lock()
_last_call = 0.0


def _throttle(min_interval: float) -> None:
    """Space requests out (FinAI-Bench uses this to stay inside the free tier's per-minute limit)."""
    global _last_call
    if min_interval <= 0:
        return
    with _lock:
        wait = _last_call + min_interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()


class GeminiLLM:
    """Google Gen AI SDK (`google-genai`), manual function calling, streamed."""

    def __init__(self, api_key: str, model: str, fallback: str | None = None, timeout: float = 40.0,
                 min_interval: float = 0.0) -> None:
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout * 1000)))
        self.name = model
        self._fallback = fallback if fallback and fallback != model else None
        self._min_interval = min_interval

    def _contents(self, history: Sequence[Entry]) -> list:
        t = self._types
        out = []
        for e in history:
            c = e.content
            if e.role == "user":
                out.append(t.Content(role="user", parts=[t.Part(text=c.get("text", ""))]))
            elif e.role == "note":
                out.append(t.Content(role="user", parts=[t.Part(text=f"[FinAI app note, not from the user] {c.get('text', '')}")]))
            elif e.role == "model":
                if e.raw:
                    out.append(t.Content.model_validate_json(json.dumps(e.raw)))  # bytes come back from base64
                    continue
                parts = [t.Part(text=c["text"])] if c.get("text") else []
                parts += [t.Part(function_call=t.FunctionCall(id=k["id"], name=k["name"], args=k["args"]))
                          for k in c.get("calls", [])]
                if parts:
                    out.append(t.Content(role="model", parts=parts))
            elif e.role == "tool" and c.get("results"):
                out.append(t.Content(role="user", parts=[
                    t.Part.from_function_response(name=r["name"], response=r["response"], id=r.get("id"))
                    for r in c.get("results", [])]))
        return out

    def _config(self, system: str, tools: Sequence[Tool]):
        t = self._types
        return t.GenerateContentConfig(
            system_instruction=system,
            tools=[t.Tool(function_declarations=[
                t.FunctionDeclaration(name=x.name, description=x.description, parameters_json_schema=x.parameters)
                for x in tools])],
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.2,
        )

    def stream(self, system: str, history: Sequence[Entry], tools: Sequence[Tool], retried: bool = False
               ) -> Iterator[str | Turn]:
        from google.genai import errors

        contents, config = self._contents(history), self._config(system, tools)
        models = [self.name] + ([self._fallback] if self._fallback else [])
        for i, model in enumerate(models):
            parts, got_output = [], False
            try:
                _throttle(self._min_interval)
                for chunk in self._client.models.generate_content_stream(model=model, contents=contents, config=config):
                    if not chunk.candidates or not chunk.candidates[0].content:
                        continue
                    for part in chunk.candidates[0].content.parts or []:
                        parts.append(part)
                        if part.text and not part.thought:
                            got_output = True
                            yield part.text
                turn = Turn(model=model)
                for part in parts:
                    if part.text and not part.thought:
                        turn.text += part.text
                    if part.function_call:
                        fc = part.function_call
                        turn.calls.append(ToolCall(fc.id or f"call_{uuid.uuid4().hex[:8]}", fc.name or "", dict(fc.args or {})))
                turn.raw = json.loads(self._types.Content(role="model", parts=parts).model_dump_json(exclude_none=True))
                yield turn
                return
            except errors.APIError as exc:
                retry = exc.code in (500, 502, 503, 504) and not got_output and i + 1 < len(models)
                if retry:
                    continue
                wait = _retry_after(exc)
                if wait is not None and not got_output and not retried:
                    retried = True  # one wait-and-retry for a per-minute limit; a daily quota is final
                    time.sleep(wait)
                    yield from self.stream(system, history, tools, retried=True)
                    return
                raise _friendly(exc) from exc
            except Exception as exc:  # network timeouts surface as httpx errors
                if not got_output and i + 1 < len(models) and "timed out" in str(exc).lower():
                    continue
                raise LLMError("The assistant could not reach Gemini just now. Please try again in a moment.",
                               "unavailable") from exc


def _retry_after(exc) -> float | None:
    """Seconds to wait before retrying a per-minute rate limit (429), or None when it should not be retried."""
    if exc.code != 429:
        return None
    text = f"{exc.status or ''} {exc.message or ''} {exc.details or ''}".lower()
    if "per day" in text or "perday" in text or "daily" in text:
        return None
    m = re.search(r"retry(?:delay)?[^0-9]{0,12}(\d+(?:\.\d+)?)s", text)
    return min(30.0, float(m.group(1)) + 1) if m else 15.0


def _friendly(exc) -> LLMError:
    text = f"{exc.status or ''} {exc.message or ''}".lower()
    if exc.code == 429:
        if "per day" in text or "daily" in text or "perday" in text:
            return LLMError("The assistant has used today's free Gemini allowance. It will be back tomorrow, "
                            "or add billing to your Gemini key.", "quota")
        return LLMError("The assistant is getting too many questions at once. Wait a minute and ask again.", "rate_limit")
    if exc.code in (401, 403) or "api key" in text:
        return LLMError("The Gemini key was not accepted. Check FINAI_GEMINI_API_KEY in backend/.env.", "key")
    if exc.code in (500, 502, 503, 504):
        return LLMError("Gemini is busy right now. Please try again in a moment.", "unavailable")
    return LLMError("The assistant hit a problem answering that. Please try rephrasing.", "error")


# ---- scripted model for tests --------------------------------------------------------------------


class ScriptedLLM:
    """Replays turns in order. Each script item is a Turn, or a function of the history that returns one."""

    name = "scripted"

    def __init__(self, script: Sequence[Turn | Callable[[Sequence[Entry]], Turn] | LLMError]) -> None:
        self._script = list(script)
        self.seen: list[tuple[str, list[Entry]]] = []

    def stream(self, system: str, history: Sequence[Entry], tools: Sequence[Tool]) -> Iterator[str | Turn]:
        self.seen.append((system, list(history)))
        if not self._script:
            raise LLMError("The script ran out", "error")
        item = self._script.pop(0)
        if isinstance(item, LLMError):
            raise item
        turn = item(history) if callable(item) else item
        for word in turn.text.split(" "):
            if word:
                yield word + " "
        yield Turn(turn.text, list(turn.calls), turn.raw, self.name)
