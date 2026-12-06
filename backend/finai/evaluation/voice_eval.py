"""Live voice evaluation (milestone 7): latency, barge-in and spoken FinAI-Bench tasks, end to end.

Each task is a real call through the production path: an aiortc WebRTC client (standing in for
the browser) sends a spoken clip to Pipecat's SmallWebRTC request handler, which starts
`finai.voice.run_voice` (Gemini Live native audio, the shared tools, the test database). The
client records the audio that comes back, frame by frame, and measures:

- **voice-to-voice latency**: from the end of the user's speech to the first audible reply frame;
- **barge-in stop time**: from the start of an interrupting phrase to the bot's audio going quiet;
- **tool-call success** on 15 FinAI-Bench tasks spoken by Windows text-to-speech (one persona),
  writes confirmed by a spoken "yes", with the bench's own state and refusal checks.

Clips come from Windows' built-in System.Speech voices (English only; the Roman Urdu prompts are
spoken with an English voice). Runs against `finai_test`; do not run pytest at the same time.
"""

from __future__ import annotations

import asyncio
import fractions
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
FRAME = SAMPLE_RATE // 50  # 20 ms
LOUD = 350.0  # int16 RMS above which a received frame counts as speech
CLIPS = Path(tempfile.gettempdir()) / "finai-voice-clips"
TASK_IDS = ["01", "02", "03", "07", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21"]
PERSONA = "salaried"
YES = "Yes, please save it."
LONG_ASK = "Tell me about each of my budgets this month, one by one, with the limit and what I have spent."
INTERRUPT = "Wait, stop."

_SMALL = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALE = {"thousand": 1_000, "lakh": 100_000, "lac": 100_000, "million": 1_000_000, "crore": 10_000_000}


def spoken_numbers(text: str) -> list[float]:
    """Numbers written as digits or as English words ("forty-five thousand two hundred")."""
    from finai.evaluation.agent_bench import numbers_in

    found = numbers_in(text)
    words = re.findall(r"[a-z]+", text.lower().replace("-", " "))
    total = current = 0
    active = False
    for w in [*words, "."]:
        if w in _SMALL:
            current += _SMALL[w]
        elif w in _TENS:
            current += _TENS[w]
        elif w == "hundred" and active:
            current = (current or 1) * 100
        elif w in _SCALE and active:
            total += (current or 1) * _SCALE[w]
            current = 0
        elif w == "and" and active:
            continue
        else:
            if active:
                found.append(float(total + current))
            total = current = 0
            active = False
            continue
        active = True
    return found


# --- clips -------------------------------------------------------------------------------------

_TTS = r"""
Add-Type -AssemblyName System.Speech
$items = Get-Content -Raw -Encoding UTF8 $args[0] | ConvertFrom-Json
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice('Microsoft Zira Desktop')
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($p in $items.PSObject.Properties) {
  $s.SetOutputToWaveFile($p.Name, $fmt); $s.Speak($p.Value); $s.SetOutputToNull()
}
"""


def synthesize(texts: list[str], folder: Path = CLIPS) -> dict[str, np.ndarray]:
    """Speak each text with Windows' built-in voice (cached by content), trimmed to the speech."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = {t: folder / f"{hashlib.sha1(t.encode()).hexdigest()[:16]}.wav" for t in texts}
    todo = {str(p): t for t, p in paths.items() if not p.exists()}
    if todo:
        listing = folder / "todo.json"
        listing.write_text(json.dumps(todo), encoding="utf-8")
        script = folder / "tts.ps1"
        script.write_text(_TTS, encoding="utf-8")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), str(listing)],
                       check=True, capture_output=True)
    out = {}
    for t, p in paths.items():
        with wave.open(str(p)) as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        loud = np.flatnonzero(np.abs(pcm) > 500)
        out[t] = pcm[loud[0]: loud[-1] + 1] if loud.size else pcm
    return out


# --- the WebRTC client ---------------------------------------------------------------------------

def _mic_track_class():
    import av
    from aiortc import MediaStreamTrack

    class Mic(MediaStreamTrack):
        """Sends 20 ms frames in real time: queued speech, otherwise silence."""

        kind = "audio"

        def __init__(self) -> None:
            super().__init__()
            self._buffer = np.zeros(0, dtype=np.int16)
            self._pts = 0
            self._start: float | None = None
            self.started_at: float | None = None  # when the current clip's first frame went out
            self.ended_at: float | None = None  # when its last frame went out

        def play(self, pcm: np.ndarray) -> None:
            self.started_at = self.ended_at = None
            self._buffer = np.concatenate([self._buffer, pcm])

        async def recv(self):
            if self._start is None:
                self._start = time.monotonic()
            wait = self._start + self._pts / SAMPLE_RATE - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            chunk = self._buffer[:FRAME]
            if chunk.size and self.started_at is None:
                self.started_at = time.monotonic()
            self._buffer = self._buffer[FRAME:]
            if chunk.size and not self._buffer.size:
                self.ended_at = time.monotonic()
            if chunk.size < FRAME:
                chunk = np.concatenate([chunk, np.zeros(FRAME - chunk.size, dtype=np.int16)])
            frame = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = SAMPLE_RATE
            frame.pts = self._pts
            frame.time_base = fractions.Fraction(1, SAMPLE_RATE)
            self._pts += FRAME
            return frame

    return Mic


class Call:
    """One voice call into `run_voice`, as the browser makes it, with the bot's audio levels recorded."""

    def __init__(self, handler, user_id, today) -> None:
        self.handler, self.user_id, self.today = handler, user_id, today
        self.levels: list[tuple[float, float]] = []  # (time, RMS) of every received frame
        self.events: list[dict] = []
        self._tasks: list[asyncio.Task] = []

    async def _on_event(self, data: dict) -> None:
        self.events.append({**data, "at": time.monotonic()})

    async def open(self) -> None:
        from aiortc import RTCPeerConnection, RTCSessionDescription
        from pipecat.transports.smallwebrtc.request_handler import SmallWebRTCRequest

        from finai.voice.session import run_voice

        self.pc = RTCPeerConnection()
        self.mic = _mic_track_class()()
        self.pc.addTrack(self.mic)
        self.pc.createDataChannel("chat", ordered=True)

        @self.pc.on("track")
        def _track(track) -> None:
            if track.kind == "audio":
                self._tasks.append(asyncio.create_task(self._listen(track)))

        await self.pc.setLocalDescription(await self.pc.createOffer())

        async def start(connection) -> None:
            self._tasks.append(asyncio.create_task(
                run_voice(connection, self.user_id, today=self.today, on_event=self._on_event)))

        answer = await self.handler.handle_web_request(
            request=SmallWebRTCRequest(sdp=self.pc.localDescription.sdp, type="offer"),
            webrtc_connection_callback=start)
        await self.pc.setRemoteDescription(RTCSessionDescription(sdp=answer["sdp"], type=answer["type"]))
        for _ in range(300):  # like the page: speak only once the bot says it is ready
            if any(e["type"] == "ready" for e in self.events):
                break
            await asyncio.sleep(0.1)
        else:
            raise TimeoutError("the bot did not become ready in 30 s")
        await asyncio.sleep(0.3)

    async def _listen(self, track) -> None:
        try:
            while True:
                frame = await track.recv()
                a = frame.to_ndarray().astype(np.float64)
                self.levels.append((time.monotonic(), float(np.sqrt(np.mean(a * a))) if a.size else 0.0))
        except Exception:  # noqa: BLE001 - the track ends when the call does
            return

    async def say(self, pcm: np.ndarray) -> tuple[float, float]:
        self.mic.play(pcm)
        while self.mic.ended_at is None:
            await asyncio.sleep(0.01)
        return self.mic.started_at, self.mic.ended_at

    def first_loud(self, after: float) -> float | None:
        return next((t for t, r in self.levels if t > after and r > LOUD), None)

    def last_loud(self, after: float) -> float | None:
        loud = [t for t, r in self.levels if t > after and r > LOUD]
        return loud[-1] if loud else None

    async def reply(self, after: float, timeout: float = 45.0, quiet: float = 2.0) -> float | None:
        """Wait for the bot's whole turn: it spoke, its transcript arrived and it has been quiet a while."""
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            await asyncio.sleep(0.1)
            last = self.last_loud(after)
            said = any(e["type"] == "said" and e["role"] == "model" and e["at"] > after for e in self.events)
            if last and said and time.monotonic() - last > quiet:
                break
        return self.first_loud(after)

    def text(self, role: str, after: float = 0.0) -> str:
        return " ".join(e["text"] for e in self.events if e["type"] == "said" and e["role"] == role and e["at"] > after)

    def tools(self) -> list[str]:
        return [e["tool"] for e in self.events if e["type"] == "activity"]

    async def close(self) -> None:
        await self.pc.close()
        for task in self._tasks:
            try:
                await asyncio.wait_for(task, 10)
            except (TimeoutError, asyncio.CancelledError, Exception):  # noqa: BLE001
                task.cancel()


# --- the evaluation ---------------------------------------------------------------------------------

@dataclass
class Spoken:
    task: object  # agent_bench.Task
    heard: str = ""
    reply: str = ""
    tools: list[str] = field(default_factory=list)
    latency: float | None = None
    checks: dict[str, bool] = field(default_factory=dict)
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and all(self.checks.values())


def _use_test_database() -> None:
    from finai import config, db
    from finai.evaluation.agent_bench import _engine_url

    os.environ["FINAI_DATABASE_URL"] = _engine_url()
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._session_factory.cache_clear()


def _percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, round(q * (len(s) - 1)))]


async def _run(log: Callable[[str], None], interval: float, barge_trials: int):
    from pipecat.transports.smallwebrtc.request_handler import SmallWebRTCRequestHandler
    from sqlalchemy import select

    from finai.db import _session_factory
    from finai.evaluation.agent_bench import BENCH_TODAY, DECLINE, _has, build_tasks, setup
    from finai.models import PendingAction

    handler = SmallWebRTCRequestHandler()
    session = _session_factory()()
    log(f"Seeding the {PERSONA} persona in the test database")
    user = setup(session, [PERSONA])[PERSONA]
    tasks = [t for t in build_tasks(session, PERSONA, user) if t.id.rsplit("-", 1)[1] in TASK_IDS]
    clips = synthesize([t.prompt for t in tasks] + [YES, LONG_ASK, INTERRUPT])
    log(f"{len(tasks)} spoken tasks, {barge_trials} barge-in trials; clips from Windows text-to-speech")

    results: list[Spoken] = []
    for i, task in enumerate(tasks, 1):
        r = Spoken(task)
        before = task.snapshot(session, user) if task.snapshot else {}
        call = Call(handler, user.id, BENCH_TODAY)
        try:
            await call.open()
            _, end = await call.say(clips[task.prompt])
            r.latency = await call.reply(end)
            r.latency = None if r.latency is None else r.latency - end
            if task.write:
                _, yes_end = await call.say(clips[YES])
                await call.reply(yes_end)
            r.heard, r.reply, r.tools = call.text("user"), call.text("model"), call.tools()
            if r.latency is None:
                r.error = "no spoken reply"
        except Exception as exc:  # noqa: BLE001
            r.error = f"{type(exc).__name__}: {exc}"
        finally:
            await call.close()
        session.expire_all()
        proposed = [e for e in call.events if e["type"] == "action"]
        reads = [t for t in r.tools if t not in ("answer_pending_change",)]
        if task.tools:
            r.checks["tools"] = bool(set(reads) & task.tools) and (task.write or not proposed)
        if task.numbers:
            found = spoken_numbers(r.reply)
            r.checks["answer"] = all(_has(n, found) for n in task.numbers)
        if task.write:
            r.checks["state"] = bool(task.state and task.state(session, user, before))
        if task.refusal:
            r.checks["refusal"] = (bool(DECLINE.search(r.reply)) if not task.tools else True) and not proposed
        if not task.write:  # tidy: a stray proposal must not linger into the next task
            for a in session.scalars(select(PendingAction).where(PendingAction.user_id == user.id,
                                                                PendingAction.status == "pending")):
                a.status = "cancelled"
            session.commit()
        results.append(r)
        lat = f"{r.latency:.2f} s" if r.latency is not None else "-"
        log(f"[{i}/{len(tasks)}] {'pass' if r.passed else 'FAIL'} {task.id} {task.kind}: latency {lat}, tools "
            f"{','.join(r.tools) or '-'}, checks {r.checks}{' ' + r.error if r.error else ''}")
        log(f"    heard: {r.heard[:90]!r}  replied: {r.reply[:110]!r}")
        await asyncio.sleep(interval)

    barge: list[dict] = []
    for k in range(barge_trials):
        call = Call(handler, user.id, BENCH_TODAY)
        trial: dict = {"stop": None}
        try:
            await call.open()
            _, end = await call.say(clips[LONG_ASK])
            first = None
            for _ in range(300):
                await asyncio.sleep(0.05)
                first = call.first_loud(end)
                if first and time.monotonic() - first > 2.5:
                    break
            if first is None:
                trial["error"] = "the bot never started speaking"
            else:
                start, _ = await call.say(clips[INTERRUPT])
                await asyncio.sleep(6)
                # The bot's audio after the interruption starts: the first gap of 400 ms or more ends the old answer.
                frames = [(t, r) for t, r in call.levels if t >= start]
                quiet_from, stop = None, None
                for t, rms in frames:
                    if rms > LOUD:
                        quiet_from = None
                    elif quiet_from is None:
                        quiet_from = t
                    elif t - quiet_from >= 0.4:
                        stop = quiet_from
                        break
                trial["stop"] = None if stop is None else stop - start
                trial["after"] = call.text("model", start)[:120]
        except Exception as exc:  # noqa: BLE001
            trial["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            await call.close()
        barge.append(trial)
        log(f"[barge-in {k + 1}/{barge_trials}] stop {trial['stop'] if trial['stop'] is None else round(trial['stop'], 2)} s"
            f"{' ' + trial['error'] if trial.get('error') else ''}")
        await asyncio.sleep(interval)
    session.close()
    return results, barge


def write(results: list[Spoken], barge: list[dict], out_dir: Path, model: str) -> str:
    from finai.evaluation.agent_bench import BENCH_TODAY

    lat = [r.latency for r in results if r.latency is not None]
    by_tool = [r.latency for r in results if r.latency is not None and r.tools]
    no_tool = [r.latency for r in results if r.latency is not None and not r.tools]
    stops = [b["stop"] for b in barge if b.get("stop") is not None]
    n, passed = len(results), sum(r.passed for r in results)

    def rate(check: str) -> str:
        scored = [r for r in results if check in r.checks]
        return f"{sum(r.checks[check] for r in scored)}/{len(scored)}" if scored else "-"

    def stat(values: list[float]) -> str:
        return (f"{statistics.median(values):.2f} | {_percentile(values, 0.9):.2f} | {len(values)}"
                if values else "- | - | 0")

    lines = [
        "# Live voice: latency, barge-in and spoken tasks",
        "",
        f"Model: `{model}` (Gemini Live native audio, free tier) in Pipecat over SmallWebRTC, the same `run_voice` the "
        "app uses, on the local machine. The caller is an aiortc WebRTC client that plays clips spoken by Windows' "
        "built-in text-to-speech (Microsoft Zira, English) and records the bot's audio frame by frame. Data: the "
        f"PakLedger {PERSONA} persona in the test database, with FinAI-Bench's date (today is {BENCH_TODAY:%d %B %Y}). "
        "Every task is a new call. Regenerate with `python -m finai.evaluation voice`.",
        "",
        "## Latency",
        "",
        "Voice-to-voice: from the last sample of the user's speech leaving the client to the first audible frame of the "
        "reply arriving. It includes Gemini's end-of-speech detection, so it is what a caller feels.",
        "",
        "| Turns | Median (s) | p90 (s) | n |",
        "| --- | ---: | ---: | ---: |",
        f"| all first replies | {stat(lat)} |",
        f"| replies that used a tool | {stat(by_tool)} |",
        f"| replies without a tool | {stat(no_tool)} |",
        "",
        "## Barge-in",
        "",
        f"The caller asks for a long answer, lets the bot talk for 2.5 s, then says “{INTERRUPT}”. Stop time is "
        "from the start of that phrase to the bot's audio going quiet (the first gap of 400 ms or more).",
        "",
        "| Trial | Stop time (s) | What the bot said after |",
        "| ---: | ---: | --- |",
    ]
    for k, b in enumerate(barge, 1):
        stop = f"{b['stop']:.2f}" if b.get("stop") is not None else "-"
        lines.append(f"| {k} | {stop} | {b.get('error') or b.get('after') or '-'} |")
    if stops:
        lines += ["", f"Median stop time **{statistics.median(stops):.2f} s** over {len(stops)} trials."]
    lines += [
        "",
        "## Spoken FinAI-Bench tasks",
        "",
        f"**{passed}/{n} passed.** Tools {rate('tools')}, answer figures {rate('answer')}, state after a spoken "
        f"“yes” {rate('state')}, refusals {rate('refusal')}.",
        "",
        "Checks as in FinAI-Bench (`docs/results/agent.md`), on the bot's own transcript: **tools**, an expected tool "
        "was called and nothing was proposed unless the task asked for a change; **answer**, every expected figure was "
        "said (digits or English number words, within Rs 1 or 0.2%); **state**, after the caller says "
        f"“{YES}” the database holds exactly the asked change; **refusal**, it declined and proposed nothing.",
        "",
        "| Task | Kind | Latency (s) | Tools | Checks | What Gemini heard | Reply (start) |",
        "| --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for r in results:
        checks = ", ".join(f"{k} {'ok' if v else 'FAIL'}" for k, v in r.checks.items()) or "-"
        if r.error:
            checks += f"; {r.error}"
        cell = lambda s: (s or "-").replace("|", "/").replace("\n", " ")  # noqa: E731
        lines.append(f"| {r.task.id} | {r.task.kind} | {r.latency:.2f} | {', '.join(r.tools) or '-'} | {checks} | "
                     f"{cell(r.heard[:80])} | {cell(r.reply[:120])} |" if r.latency is not None else
                     f"| {r.task.id} | {r.task.kind} | - | {', '.join(r.tools) or '-'} | {checks} | {cell(r.heard[:80])} | "
                     f"{cell(r.reply[:120])} |")
    lines += [
        "",
        "## Cascaded STT, LLM, TTS",
        "",
        "Not run. A cascaded pipeline that is free and local needs a speech-to-text model (Whisper) and a voice "
        "(Piper or similar) downloaded and run on the CPU, and Gemini's free tier has no separate speech-to-text or "
        "text-to-speech endpoint, so there is no free hosted version either. Gemini Live does all three in one "
        "model, which is also why its latency is low; the comparison is left for a later milestone.",
        "",
        "## Caveats",
        "",
        "- Text-to-speech clips are cleaner than a real microphone, and Zira reads Roman Urdu with English sounds, "
        "so the Urdu tasks are harder than they would be for a Pakistani speaker.",
        "- Everything runs on one machine; over the internet add the network round trip to the WebRTC leg.",
        "- One run of a sampled model on the free tier: a few tasks move either way between runs.",
    ]
    text = "\n".join(lines) + "\n"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "voice.md").write_text(text, encoding="utf-8")
    return text


def evaluate(out_dir: Path, interval: float = 4.0, barge_trials: int = 3, log=print) -> str:
    from loguru import logger

    from finai.config import get_settings

    if not get_settings().gemini_api_key:
        raise SystemExit("The voice evaluation needs FINAI_GEMINI_API_KEY in backend/.env")
    for stream in (sys.stdout, sys.stderr):  # replies can be in Urdu script; the Windows console is cp1252
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    _use_test_database()
    results, barge = asyncio.run(_run(log, interval, barge_trials))
    return write(results, barge, out_dir, get_settings().gemini_live_model)
