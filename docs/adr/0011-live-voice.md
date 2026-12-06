# 11. Live voice: Gemini Live native audio in Pipecat, inside the API

Date: 2026-12-07. Status: accepted.

## Context

Milestone 7 adds a spoken conversation like ChatGPT's voice mode: the user talks, FinAI answers out
loud within a second or two, the user can interrupt, and the assistant can still look up figures
and make confirmed changes. It must be free (Gemini's free tier, no paid speech services), run on a
Windows laptop, and reuse milestone 6's safety model: tools scoped to the signed-in user, nothing
saved without the user's yes, notes treated as data.

## Decision

- **Gemini Live native audio, speech to speech.** `gemini-4-live` takes the microphone audio and
  answers in audio, with its own turn detection, interruption and transcripts of both sides. One
  model hop instead of three (speech-to-text, LLM, text-to-speech) is what keeps latency low, and it
  hears Urdu directly. The key used here only serves the Live API on `v1alpha` (`v1beta` and `v1`
  answer 404), so the API version is a setting, `FINAI_GEMINI_LIVE_API_VERSION`.
- **Pipecat 1.18 in the API process, SmallWebRTC transport.** `finai.voice` adds
  `POST/PATCH /api/voice/offer`; each WebRTC peer is bound to the user who made the offer, and the
  bot (`run_voice`) runs as a task of the API. WebRTC (aiortc) works on Windows, gives echo
  cancellation and jitter handling in the browser, and needs no extra server. A sibling process was
  not needed: one call is a few async tasks and a database session in a thread.
- **One tool registry.** The voice session calls `Assistant.call_tool`, the same code the chat uses,
  so scoping, argument checks and pending actions are identical. Voice adds one tool,
  `answer_pending_change(accept)`: the model reads the change back, the user says yes (or "haan",
  "ji", "theek hai") or no, and the model passes that on. The confirm card is also shown and its
  buttons work during the call. The voice prompt adds short spoken answers, amounts in words
  ("forty-five thousand rupees"), at most three figures, and stop-when-interrupted.
- **Same history.** What each side said (Gemini's transcripts, tidied), tool activity and cards are
  stored in the conversation, marked `voice`, so after the call the chat shows it, and a call started
  from a chat carries its last turns into the Live session.
- **Ready before listening.** Audio sent before the Gemini session opens is lost, so the bot sends
  the page a `ready` message (from Pipecat's own flag, pinned version) and the orb says
  "Listening" only then. The categoriser model (about 8 s to load) and the voice imports (about
  4 s) are loaded in the background when the API starts; before that, the first call after a
  restart took about 17 s to reach "Listening".
- **Web.** A Talk button (where Send is when the box is empty) opens a full-panel voice mode: a
  ledger-green orb that swells with the user's voice while listening and with FinAI's while
  speaking (levels read every frame outside React; still when reduced motion is on), listening,
  thinking and speaking states, mute and end, the live transcript, tool chips and confirm cards. A
  refused microphone gets a plain message on how to allow it.

## Evaluation

`python -m finai.evaluation voice` makes real calls through the same path: an aiortc client plays
Windows text-to-speech clips and records the reply frame by frame (`docs/results/voice.md`).
Voice-to-voice latency median **1.66 s**, p90 **2.39 s** (14 calls; 1.75 s with a tool call); barge-in stop time median **0.59 s** (3 trials); **13/15** spoken FinAI-Bench tasks passed: tools 12/13, writes confirmed by a spoken yes 3/3 with the right database state, refusals 3/3. One call got no reply, and one Roman Urdu answer gave the figure in Urdu number words, which the checker cannot read.

## Consequences

- Voice depends on a preview-era endpoint (`v1alpha`) and a private Pipecat flag; both are pinned
  and isolated in `finai.voice`, and the page explains when voice is unavailable.
- The cascaded STT-LLM-TTS comparison is not done: Gemini's free tier has no separate speech
  services, and a local pipeline (Whisper, Piper) needs model downloads and a fast CPU. It can be
  added as a second `run_voice` pipeline behind the same endpoint.
- Free-tier Live sessions are limited in number and length; the bot ends idle calls after five
  minutes.
