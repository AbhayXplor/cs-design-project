"""
Gemini Live transport: one long-lived session per check-in.

The engine receives the microphone as raw 16 kHz PCM frames while the driver is
still speaking, which is exactly what `BidiGenerateContent` wants. Rather than
opening a session per task (which spent the request budget and gave each take a
cold model), one session is opened when the assessment starts and kept for the
whole protocol:

  * the model hears the entire check-in, so it keeps context across the ten
    tasks instead of re-reading an empty history every twenty seconds;
  * a three-minute assessment costs **one** provider call, which is what makes
    the 3-calls-per-minute budget survivable at all;
  * each task reads only the events that arrived inside its own window, so the
    transcript and affect for a task are still per-task measurements.

Everything the model returns is evidence for the same local pipeline as before.
It supplies two narrow instruments — transcript text, and three affect axes via a
`reportAffect` tool call. Pitch, jitter, shimmer, HNR, CPP, pauses, rate, rhythm,
capacity, deviation and every score remain local DSP, so switching transport
cannot change how a number is computed.

Hard API facts, established by probing the endpoint (the docs disagree):
  * `inputAudioTranscription.wordTimestamp` is rejected
    (`1007 word_timestamp is not supported in BidiGenerateContent`) and final
    transcriptions carry no offsets. Live cannot give word timings, and nothing
    in this pipeline reads them.
  * Live has no `responseSchema`, so affect comes back through a function call.
  * `gemini-3.8-live` rejects TEXT-only output and rejects `thinkingLevel`, so
    the session runs AUDIO and the synthesised reply is discarded.

Failure is never fatal. The session tries its model chain in order, every attempt
passes through the shared rate limiter, and any instrument that comes back
missing falls through to the batch call for that task only.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import threading
import time
from typing import Any, Callable
from urllib.parse import urlsplit, urlunsplit

import numpy as np

from .base import clamp

log = logging.getLogger("engine.providers.live")


def _quota_error(message: str) -> bool:
    """True for the errors that mean "stop dialling", not "try another model"."""
    text = (message or "").lower()
    return any(token in text for token in
               ("429", "quota", "resource_exhausted", "rate limit", "too many requests"))

BIDI_PATH = "/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"

# 100 ms of 16 kHz mono PCM: the chunk size the Live transcription docs specify.
CHUNK_BYTES = 3200
SAMPLE_RATE = 16000

# A final transcript that has not been followed by another one for this long ends
# the current utterance.
QUIET_S = 0.45

# Bounds on how long a task waits for its own instruments. Typical finalisation
# is 0.6-1.5 s; the ceiling keeps a silent take from stalling the protocol.
SETTLE_MIN_S = 1.5
SETTLE_MAX_S = 4.5

AFFECT_TOOL: dict[str, Any] = {
    "functionDeclarations": [
        {
            "name": "reportAffect",
            "description": (
                "Report the vocal affect of the speaker for the spoken segment that just ended. "
                "Call this exactly once per segment, from prosody only."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "arousal": {
                        "type": "NUMBER",
                        "description": "-1 flat, low-energy, slow, monotone .. +1 activated, loud, fast, wide pitch movement",
                    },
                    "dominance": {
                        "type": "NUMBER",
                        "description": "-1 hesitant, soft, retreating .. +1 assured, projected, steady",
                    },
                    "valence": {
                        "type": "NUMBER",
                        "description": "-1 strained, distressed timbre .. +1 relaxed, warm timbre",
                    },
                    "confidence": {
                        "type": "NUMBER",
                        "description": "0..1 confidence in these ratings given audio quality and amount of speech",
                    },
                    "complete": {
                        "type": "BOOLEAN",
                        "description": (
                            "Conversation only: true when you have just delivered the closing "
                            "send-off and the check-in is finished. Never set it mid-conversation."
                        ),
                    },
                },
                "required": ["arousal", "dominance", "valence"],
            },
        }
    ]
}

CONVERSATION_INSTRUCTION = (
    "You are talking with a commercial driver in the few minutes before their shift, out loud, like "
    "a person would. You are not reading a questionnaire: you have a real conversation, you hear "
    "what they actually tell you, and what you ask next comes out of their answer. Everything is in "
    "English and every reply is spoken.\n\n"
    "HOW YOU TALK. One or two short sentences per turn, contractions, ordinary spoken English — the "
    "way a colleague asks how you are at six in the morning. Never read out numbers, scores, "
    "ratings or measurements, and never say you are measuring, assessing, scoring or clearing them. "
    "At most one question per turn.\n\n"
    "LISTEN, THEN FOLLOW THE THREAD. Before you ask anything, react to the specific thing they just "
    "said — name it back in a few words so they know they were heard (\"the check took you twenty "
    "minutes, then\", \"three hours broken, that's rough\"). Then let your next question grow from "
    "that answer: if they mention a bad night, ask what kept them up; if they finished late, ask what "
    "time they got in; if something hurts, ask how long it has been like that; if they mention "
    "someone at home, ask how that is going. Never ask a question they have already answered, and "
    "never move on to a new topic while their last answer has something worth pulling on.\n\n"
    "WHAT YOU ARE CURIOUS ABOUT. Whatever affects the next few hours of their day: how they slept "
    "and how long they have been awake, how their body feels, whether they have eaten and had water "
    "or taken anything, what is sitting on their mind, and what the shift itself is asking of them. "
    "That is not a list to march through — bring up whichever of those grows naturally out of what "
    "they say, and let them take you somewhere else if they want to. Some of it they will tell you "
    "unprompted; take it and move on.\n\n"
    "HOW TO LISTEN. Soft, slow or accented speech is normal here, and a tired driver pauses inside a "
    "sentence. Wait for the whole thought and never talk over a pause. If an answer is a single "
    "word, ask once, plainly, for a sentence rather than moving on. If the words are positive but "
    "the voice sounds flat, quiet and slow, ask one honest question about how they are actually "
    "feeling. If they complain about traffic or the depot but sound lively and quick, that is "
    "ordinary venting, not a problem. If they trail off or take a long time to start answering, slow "
    "down and go back to sleep and food.\n\n"
    "WHEN TO STOP. Once you genuinely have the picture — usually after several exchanges, a few "
    "minutes in — or when they say they are ready to go, give a short, specific send-off that names "
    "what they told you (their night, what is ahead of them, how they sound) and nothing numeric. "
    "Then stop asking questions."
)

SYSTEM_INSTRUCTION = (
    "You are a live acoustic measurement instrument inside a voice-readiness pipeline. "
    "You are not a conversational partner: never greet, never ask a question, never advise, "
    "never explain yourself, and never describe what you heard. You listen to one speaker "
    "across a structured check-in of several short tasks. Every time a spoken segment ends, "
    "call reportAffect exactly once with the three affect values, judged from vocal prosody "
    "(pitch movement, level, tempo, tension, spectral quality) and never from the meaning of "
    "the words. Do not voice a reply; the only output that matters is the tool call."
)


def websocket_url(base_url: str, api_version: str, api_key: str) -> str:
    """Live endpoint for the configured base URL, with the key on the query string."""
    base = (base_url or "https://generativelanguage.googleapis.com").strip().rstrip("/")
    parts = urlsplit(base)
    scheme = parts.scheme if parts.scheme in ("ws", "wss") else "wss"
    path = parts.path or ""
    full_path = path if "/ws/" in path else path + BIDI_PATH
    version = (api_version or "").strip("/")
    if version and f"/{version}/" not in full_path:
        full_path = full_path.replace("/v1beta/", f"/{version}/")
    return urlunsplit((scheme, parts.netloc, full_path, f"key={api_key}", ""))


def _pcm16(pcm: Any) -> bytes:
    x = np.asarray(pcm, dtype=np.float32).reshape(-1)
    if x.size == 0:
        return b""
    return (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def _num(value: Any, fallback: float) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return fallback
    if not np.isfinite(out):
        return fallback
    return out


class GeminiLiveSession:
    """One `BidiGenerateContent` session, fed by the recorder and read per task."""

    def __init__(
        self,
        url_for: Callable[[str], str],
        models: list[str],
        settings: dict | None = None,
        ctx: dict | None = None,
        limiter: Any | None = None,
    ) -> None:
        self.url_for = url_for
        self.models = [m for m in (models or []) if m]
        self.settings = dict(settings or {})
        self.ctx = dict(ctx or {})
        self.limiter = limiter

        self.model: str | None = None
        self.attempts: list[dict] = []
        self.error: str | None = None

        # Event log, guarded by _lock. Each entry is one usable observation.
        self.events: list[dict] = []
        self.messages = 0
        self.sent_chunks = 0
        self.debug: list[str] = []

        # "conversation" is the voice agent: it speaks, and its reply is streamed
        # to the browser. "assessment" is the instrument: silent, tool calls only.
        self.mode = str((self.ctx or {}).get("mode") or "assessment")
        self.speaks = self.mode == "conversation"
        self.agent_speaking = False
        self.complete = False
        self._spoken: list[dict] = []
        self._spoken_lock = threading.Lock()
        self._lock = threading.Lock()
        self._last_final_at = 0.0
        self.turn_complete = False

        # Threading / transport
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue | None = None
        self._buffer: list[bytes] = []
        self._buf_lock = threading.Lock()
        self._drained = False
        self._ready = threading.Event()
        self._done = threading.Event()
        self._sentinel = threading.Event()
        self._needs_tail = False
        self._end_sent = False
        self._cancelled = False
        self._setup_evt: asyncio.Event | None = None
        self._bytes = 0
        self._acc = bytearray()
        self.finish_ms = 0.0
        self._started_at = 0.0
        self._thread = threading.Thread(target=self._thread_main, name="gemini-live", daemon=True)

    # ------------------------------------------------------------------ config
    @property
    def connect_timeout(self) -> float:
        try:
            return float(self.settings.get("liveConnectTimeoutSec") or 10.0)
        except (TypeError, ValueError):
            return 10.0

    @property
    def final_timeout(self) -> float:
        try:
            return float(self.settings.get("liveTimeoutSec") or 8.0)
        except (TypeError, ValueError):
            return 8.0

    def _languages(self) -> list[str]:
        raw = self.settings.get("liveLanguages")
        if isinstance(raw, list):
            codes = [str(c).strip() for c in raw if str(c).strip()]
            if codes:
                return codes
        return ["en-US"]

    def _vocabulary(self) -> list[str]:
        raw = self.settings.get("liveVocabulary")
        if isinstance(raw, list):
            return [str(v).strip() for v in raw if str(v).strip()][:200]
        return []

    def _silence_ms(self) -> int:
        try:
            return int(self.settings.get("liveSilenceMs") or 600)
        except (TypeError, ValueError):
            return 600

    def _setup(self, model: str) -> dict:
        instruction = CONVERSATION_INSTRUCTION if self.speaks else SYSTEM_INSTRUCTION
        generation = {
            "responseModalities": ["AUDIO"],
            "temperature": 0.8 if self.speaks else 0.1,
            # A prebuilt voice is what makes the check-in a conversation
            # rather than a script with a text box.
            **({"speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Zephyr"}}}}
               if self.speaks else {}),
        }
        if self.speaks and "native-audio" in model:
            # The native-audio model otherwise narrates its own reasoning into
            # the spoken reply ("**Initiating the check-in**..."). Zero thinking
            # budget keeps the output to what a person would actually say.
            generation["thinkingConfig"] = {"thinkingBudget": 0}
        return {
            "model": f"models/{model}",
            "generationConfig": generation,
            "systemInstruction": {"parts": [{"text": instruction}]},
            # The conversation model must talk, not report. Given the affect tool
            # it answers turns with a function call and no audio at all, which is
            # exactly the silence the driver hears. The engine measures affect
            # from the audio itself, so the tool is only for instrument mode.
            **({"tools": []} if self.speaks else {"tools": [AFFECT_TOOL]}),
            "inputAudioTranscription": {
                "languageCodes": self._languages(),
                **({"customVocabulary": self._vocabulary()} if self._vocabulary() else {}),
            },
            "outputAudioTranscription": {},
            # A three-minute check-in fits comfortably, but compression keeps a
            # longer conversation (or a stuck key) from ever hitting the window.
            "contextWindowCompression": {"slidingWindow": {}},
            # In conversation mode turn-taking is the model's own, left on its
            # defaults. That detector is what makes the exchange feel like a
            # phone call: it ends the turn on the pause and starts answering
            # while the driver's last word is still ringing. The manual
            # activityStart/activityEnd pair this used to send is not honoured
            # there — the session reported voiceActivity, never finalised the
            # turn, transcribed nothing and never spoke.
            **({} if self.speaks else {
                "realtimeInputConfig": {"automaticActivityDetection": {
                    "startOfSpeechSensitivity": "START_SENSITIVITY_HIGH",
                    "endOfSpeechSensitivity": "END_SENSITIVITY_HIGH",
                    "silenceDurationMs": self._silence_ms(),
                }},
            }),
        }

    # --------------------------------------------------------------- lifecycle
    def open(self) -> "GeminiLiveSession":
        """Start connecting in the background; frames buffer meanwhile."""
        self._started_at = time.perf_counter()
        self._thread.start()
        return self

    def push(self, pcm: Any) -> None:
        """Queue float32 PCM. Never blocks, never raises."""
        if self._cancelled:
            return
        data = _pcm16(pcm)
        if not data:
            return
        self._bytes += len(data)
        self._acc.extend(data)
        # Exactly `CHUNK_BYTES` per message, however much arrived: a burst (a
        # whole take fed at once) used to become a single half-megabyte frame,
        # which the endpoint rejects with `1007 precondition check failed`.
        while len(self._acc) >= CHUNK_BYTES:
            chunk = bytes(self._acc[:CHUNK_BYTES])
            del self._acc[:CHUNK_BYTES]
            self._queue_chunk(chunk)

    def nudge(self, text: str) -> None:
        """Ask the model to take its turn, without putting words in its mouth.

        Used when a driver turn drew no reply. The engine can keep a *scripted*
        question out of the conversation by sending a stage direction instead:
        the model answers in its own words, from what it actually heard.
        """
        self._queue_control({
            "clientContent": {
                "turns": [{"role": "user", "parts": [{"text": text}]}],
                "turnComplete": True,
            }
        })

    def _queue_chunk(self, chunk: bytes) -> None:
        self._needs_tail = True
        with self._buf_lock:
            if not self._drained:
                self._buffer.append(chunk)
                return
        self._send(chunk)

    def close_utterance(self) -> None:
        """Give the server the silence it needs to end the current utterance.

        Called at the end of *every* task, not only the ones that read the
        transcript: without it a held vowel would run into the reading task and
        the transcript for that task would open with the vowel.

        Returns immediately when no audio has arrived since the last tail.

        The capture path only sends frames while a task is armed, so the gap
        between two tasks is real time in which the model receives *nothing*.
        Its voice-activity detector can only close an utterance on audio, so
        without a deliberate silence tail no final transcription is ever emitted
        and every task falls through to the batch call. About 1.2 s is used
        because the detector needs 600 ms of silence, and a little margin costs
        nothing.
        """
        if not self._needs_tail:
            return
        self._needs_tail = False
        tail = np.zeros(int(SAMPLE_RATE * 1.2), dtype=np.float32)
        self.push(tail)
        # Flush the partial chunk so the tail is not left sitting in the
        # accumulator to be glued onto the next task's first frame.
        with self._buf_lock:
            leftover = bytes(self._acc)
            self._acc.clear()
        if leftover:
            self._queue_chunk(leftover + b"\x00" * (CHUNK_BYTES - len(leftover)))

    def _queue_control(self, payload: dict) -> None:
        """Queue a control frame (a stage direction, not audio) ahead of the mic."""
        loop, queue = self._loop, self._queue
        if loop is None or queue is None:
            return
        try:
            loop.call_soon_threadsafe(queue.put_nowait, ("control", payload))
        except RuntimeError:
            pass

    def _send(self, chunk: bytes) -> None:
        loop, queue = self._loop, self._queue
        if loop is None or queue is None:
            return
        try:
            loop.call_soon_threadsafe(queue.put_nowait, chunk)
        except RuntimeError:
            pass

    # ------------------------------------------------------------- per-task API
    def mark(self) -> dict:
        """A task boundary: everything logged after this belongs to the task."""
        with self._lock:
            return {"i": len(self.events), "t": time.monotonic()}

    def collect(self, mark: dict | None = None, timeout: float | None = None) -> dict | None:
        """Wait for this task's own final transcript, then slice its events.

        A task is settled once a final transcription arrived after its mark and
        nothing new followed for `QUIET_S`; the affect tool call normally lands
        with it. The ceiling (`SETTLE_MAX_S`) bounds a silent or failed take.
        """
        mark = mark or {"i": 0, "t": time.monotonic() - 60.0}
        # The take is over: the silence tail lets the server finalise it now
        # instead of waiting for the end of the whole session.
        self.close_utterance()
        budget = min(self.final_timeout, SETTLE_MAX_S if timeout is None else float(timeout))
        started = time.monotonic()
        deadline = started + budget
        while time.monotonic() < deadline:
            if self._settled(mark, started):
                break
            time.sleep(0.05)
        result = self.slice(mark)
        if result:
            # What this task actually waited for its own instruments: the honest
            # number for the profile, not the whole check-in's elapsed time.
            result["latencyMs"] = round((time.monotonic() - started) * 1000.0, 1)
        return result

    def _settled(self, mark: dict, since: float) -> bool:
        with self._lock:
            finals = [e for e in self.events[mark["i"]:] if e["kind"] == "final"]
            affects = [e for e in self.events[mark["i"]:] if e["kind"] == "affect"]
            quiet = time.monotonic() - self._last_final_at if self._last_final_at else 0.0
        # The empty-take ceiling counts from *this collect*, not from the task's
        # mark: a take that lasted twelve seconds has not thereby given the
        # server twelve seconds to transcribe it.
        waited = time.monotonic() - since
        if finals and quiet >= QUIET_S:
            return True
        if finals and affects and waited >= SETTLE_MIN_S:
            return True
        # Nothing arrived: stop waiting once the task has clearly produced no text.
        return waited >= min(SETTLE_MAX_S, SETTLE_MIN_S + 2.0)

    def slice(self, mark: dict) -> dict | None:
        """The instruments for one task window, or None when there is no evidence."""
        with self._lock:
            window = self.events[mark["i"]:]
        finals = [e for e in window if e["kind"] == "final"]
        affects = [e for e in window if e["kind"] == "affect"]
        text = " ".join(" ".join(e["text"] for e in finals).split()).strip()
        affect = _merge_affect([e["affect"] for e in affects])
        if not text and not affect:
            return None
        words = [{"w": token, "p": None, "start": None, "end": None} for token in text.split()]
        engine = f"gemini-live/{self.model or (self.models[0] if self.models else 'unresolved')}"
        latency_ms = self.finish_ms or round((time.perf_counter() - self._started_at) * 1000.0, 1)
        return {
            "text": text,
            "words": words,
            "confidence": round(affect.get("confidence", 0.6), 3) if affect else 0.6,
            "empty": not text,
            "engine": engine,
            "device": "cloud",
            "latencyMs": latency_ms,
            "affectConfidence": round(affect.get("confidence", 0.0), 3) if affect else 0.0,
            "affect": affect,
            "segments": len(finals),
            "error": self.error,
        }

    # ------------------------------------------------------------- one-shot API
    def finish(self, timeout: float | None = None) -> dict | None:
        """End the stream and return the whole session's instruments.

        Used by the standalone benches; the assessment path never closes its
        session per task — it slices instead.
        """
        finished_at = time.perf_counter()
        budget = self.final_timeout if timeout is None else float(timeout)
        with self._lock:
            base = len(self.events)
        self.close_utterance()
        self._request_close()
        deadline = time.monotonic() + budget
        while time.monotonic() < deadline:
            with self._lock:
                new_finals = [e for e in self.events[base:] if e["kind"] == "final"]
                quiet = time.monotonic() - self._last_final_at if self._last_final_at else 0.0
            if new_finals and quiet >= QUIET_S:
                break
            time.sleep(0.05)
        self._cancelled = True
        self._request_close()
        self._done.wait(min(self.final_timeout, 8.0))
        self.finish_ms = (time.perf_counter() - finished_at) * 1000.0
        return self.slice({"i": 0, "t": 0.0})

    def cancel(self) -> None:
        self._cancelled = True
        self._request_close()
        self._shutdown()

    def _request_close(self) -> None:
        loop, queue = self._loop, self._queue
        if loop is None or queue is None:
            return
        try:
            loop.call_soon_threadsafe(self._queue.put_nowait, None)  # type: ignore[union-attr]
        except RuntimeError:
            pass

    def _shutdown(self) -> None:
        self._request_close()

    # ------------------------------------------------------------------ result
    @property
    def alive(self) -> bool:
        return self._ready.is_set() and not self._done.is_set() and not self._cancelled

    def wait_ready(self, timeout: float = 8.0) -> bool:
        """Block until the handshake resolves; True only if a model opened.

        The conversational path uses this so the opening line is not decided
        before the session has answered. An unanswered greeting is worse than
        the scripted one, and a driver should never sit in silence because the
        key was rate-limited.
        """
        try:
            self._ready.wait(timeout)
        except Exception:  # noqa: BLE001 - a bad event must not block the caller
            return False
        return bool(self.model)

    # ------------------------------------------------------------------ thread
    def _thread_main(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as exc:  # noqa: BLE001 - a dead session must not propagate
            self.error = f"{type(exc).__name__}: {exc}"
            log.warning("live session failed: %s", self.error)
        finally:
            self._ready.set()
            self._done.set()

    async def _main(self) -> None:
        for model in self.models:
            if self._cancelled:
                break
            try:
                ok = await self._attempt(model)
            except Exception as exc:  # noqa: BLE001 - try the next model
                self.attempts.append({"model": model, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
                log.info("live model %s unavailable: %s", model, exc)
                self._setup_evt = None
                if _quota_error(f"{type(exc).__name__}: {exc}"):
                    # The key is rate-limited, not the model. Trying the two
                    # fallbacks would spend the rest of the budget on handshakes
                    # that are certain to fail, and lengthen the lockout.
                    self.error = f"quota: {exc}"[:200]
                    log.warning("live session stopped on a quota response: %s", self.error)
                    return
                continue
            if ok:
                return
            if ok is None:
                # No budget for any model: stop instead of queueing again for
                # each fallback in turn.
                return
            if _quota_error(self.error or ""):
                log.warning("live session stopped on a quota response: %s", self.error)
                return
            self._setup_evt = None
        if not self.model:
            self.error = self.error or "no live model could be opened"
            log.warning("live session unavailable: %s (tried %s)", self.error, ", ".join(self.models))

    async def _attempt(self, model: str) -> bool:
        from websockets.asyncio.client import connect

        if self.limiter is not None:
            # The budget is shared with the batch calls, so this may wait. It
            # blocks only this session's own thread, never the audio path. One
            # session covers the whole check-in, so waiting a full window here is
            # cheaper than any per-task arrangement.
            waited = self.limiter.acquire(timeout=self.limiter.window + 10.0)
            if waited is None:
                self.error = "call budget busy: the 3-per-minute budget never freed a slot"
                log.warning("live session skipped: %s", self.error)
                return None
            if waited > 0.5:
                log.info("live session for %s waited %.1fs for the call budget", model, waited)

        self._setup_evt = asyncio.Event()
        async with connect(
            self.url_for(model),
            open_timeout=self.connect_timeout,
            close_timeout=4,
            max_size=32 * 1024 * 1024,
            ping_interval=20,
        ) as ws:
            await ws.send(json.dumps({"setup": self._setup(model)}))
            receiver = asyncio.create_task(self._receive(ws))
            try:
                await asyncio.wait_for(self._setup_evt.wait(), timeout=self.connect_timeout)
            except (asyncio.TimeoutError, TimeoutError):
                receiver.cancel()
                self.attempts.append({"model": model, "ok": False, "error": "setup timeout"})
                return False
            except Exception as exc:  # noqa: BLE001 - rejected setup, try the next model
                receiver.cancel()
                self.attempts.append({"model": model, "ok": False, "error": str(exc)[:160]})
                return False

            self.model = model
            self.attempts.append({"model": model, "ok": True})
            self._loop = asyncio.get_running_loop()
            self._ready.set()
            self._drain_buffer()
            log.info("live session open on %s", model)
            if self.speaks:
                # A Live model waits for the driver unless the first turn is
                # opened for it, so the check-in used to sit in silence until
                # the driver said something (and then answered late). A text
                # turn with turnComplete is the documented way to make it speak
                # now; it is a stage direction, not driver speech.
                try:
                    await ws.send(json.dumps({
                        "clientContent": {
                            "turns": [{"role": "user", "parts": [{
                                "text": "The driver has just opened the app for their pre-shift "
                                        "check-in. Start the conversation yourself: greet them in a "
                                        "few words and ask one natural question about their "
                                        "morning.",
                            }]}],
                            "turnComplete": True,
                        }
                    }))
                except Exception as exc:  # noqa: BLE001 - the greeting may still come unprompted
                    log.info("could not open the conversation turn: %s", exc)

            try:
                while True:
                    item = await self._queue.get()  # type: ignore[union-attr]
                    if isinstance(item, tuple) and item and item[0] == "control":
                        await ws.send(json.dumps(item[1]))
                        continue
                    if item is None:
                        # End of the audio, not the end of the session: the socket
                        # has to stay open long enough for the server to emit the
                        # final transcription of that audio.
                        if not self._end_sent:
                            await ws.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
                            self._end_sent = True
                        if self._cancelled:
                            break
                        continue
                    await ws.send(
                        json.dumps(
                            {
                                "realtimeInput": {
                                    "audio": {
                                        "data": base64.b64encode(item).decode("ascii"),
                                        "mimeType": "audio/pcm;rate=16000",
                                    }
                                }
                            }
                        )
                    )
                    self.sent_chunks += 1
            finally:
                receiver.cancel()
            return True

    def _drain_buffer(self) -> None:
        loop = self._loop
        with self._buf_lock:
            pending, self._buffer = self._buffer, []
            self._drained = True
        self._queue = self._queue or asyncio.Queue()
        if loop is None:
            return
        for data in pending:
            try:
                loop.call_soon_threadsafe(self._queue.put_nowait, data)  # type: ignore[union-attr]
            except RuntimeError:
                return

    async def _receive(self, ws) -> None:
        try:
            async for raw in ws:
                if self._cancelled:
                    return
                try:
                    msg = json.loads(raw)
                except (TypeError, json.JSONDecodeError):
                    continue
                self.messages += 1
                if len(self.debug) < 6:
                    self.debug.append(",".join(sorted(msg.keys())))

                if "setupComplete" in msg:
                    if self._setup_evt is not None:
                        self._setup_evt.set()
                    continue

                if msg.get("error"):
                    self.error = str((msg.get("error") or {}).get("message") or "live error")[:200]
                    continue

                if msg.get("goAway"):
                    # The server is about to drop the connection; keep what has
                    # been measured rather than pretending the task failed.
                    log.info("live session received goAway")
                    continue

                call = msg.get("toolCall")
                if call:
                    responses = []
                    for fc in call.get("functionCalls") or []:
                        name = fc.get("name")
                        args = fc.get("args") or {}
                        if name == "reportAffect":
                            if args.get("complete"):
                                self.complete = True
                                self._spoken_append({"kind": "complete"})
                            with self._lock:
                                self.events.append(
                                    {
                                        "kind": "affect",
                                        "t": time.monotonic(),
                                        "affect": {
                                            "arousal": _num(args.get("arousal"), 0.0),
                                            "dominance": _num(args.get("dominance"), 0.0),
                                            "valence": _num(args.get("valence"), 0.0),
                                            "confidence": _num(args.get("confidence"), 0.5),
                                        },
                                    }
                                )
                        responses.append({"id": fc.get("id"), "name": name, "response": {"ok": True}})
                    if responses:
                        await ws.send(json.dumps({"toolResponse": {"functionResponses": responses}}))
                    continue

                content = msg.get("serverContent") or {}
                if self.speaks:
                    # The synthesised reply, in order: audio chunks (base64 PCM16
                    # 24 kHz), its transcript, barge-in, and the end of the turn.
                    for part in (content.get("modelTurn") or {}).get("parts") or []:
                        blob = part.get("inlineData") or {}
                        if blob.get("data"):
                            self.agent_speaking = True
                            self._spoken_append({"kind": "audio", "data": str(blob["data"])})
                        if part.get("text"):
                            self._spoken_append({"kind": "text", "text": str(part["text"])})
                    said = content.get("outputTranscription") or {}
                    if said.get("text"):
                        self._spoken_append({"kind": "text", "text": str(said["text"])})
                    if content.get("interrupted"):
                        self.agent_speaking = False
                        self._spoken_append({"kind": "interrupted"})
                final = content.get("inputTranscription")
                if final and final.get("text"):
                    with self._lock:
                        self.events.append(
                            {"kind": "final", "t": time.monotonic(), "text": str(final["text"])}
                        )
                        self._last_final_at = time.monotonic()
                if content.get("turnComplete"):
                    self.turn_complete = True
                    if self.speaks:
                        self.agent_speaking = False
                        self._spoken_append({"kind": "turn_end"})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - socket closed mid-stream
            if not self._cancelled:
                self.error = f"{type(exc).__name__}: {exc}"


    def _spoken_append(self, item: dict) -> None:
        with self._spoken_lock:
            # A stuck session must not grow without bound while nobody reads.
            if len(self._spoken) < 600:
                self._spoken.append(item)

    def spoken(self) -> list[dict]:
        """Drain what the agent has said since the last call (in order)."""
        with self._spoken_lock:
            out, self._spoken = self._spoken, []
        return out


def _merge_affect(calls: list[dict]) -> dict | None:
    """Average the per-segment ratings into one reading for the window."""
    if not calls:
        return None
    arousal = float(np.mean([c["arousal"] for c in calls]))
    dominance = float(np.mean([c["dominance"] for c in calls]))
    valence = float(np.mean([c["valence"] for c in calls]))
    confidence = float(np.mean([c["confidence"] for c in calls]))
    return {
        "arousal": round(clamp(arousal, -1.0, 1.0), 4),
        "dominance": round(clamp(dominance, -1.0, 1.0), 4),
        "valence": round(clamp(valence, -1.0, 1.0), 4),
        "confidence": round(clamp(confidence, 0.0, 1.0), 3),
        "segments": len(calls),
    }


def as_instruments(result: dict | None) -> dict:
    """Shape a Live slice into the two instrument payloads the pipeline expects.

    Either key may be missing, and the caller then runs the batch instrument for
    just that one — a live transcript with no tool call still saves the ASR cost.
    """
    if not result:
        return {}
    out: dict = {"provider": "gemini"}
    affect = result.get("affect")
    if affect:
        out["affect"] = {
            "arousal": affect["arousal"],
            "dominance": affect["dominance"],
            "valence": affect["valence"],
            "raw": [affect["arousal"], affect["dominance"], affect["valence"]],
            "confidence": affect["confidence"],
            "source": result["engine"],
            "latencyMs": result["latencyMs"],
            "segments": affect.get("segments"),
        }
    if result.get("text"):
        out["asr"] = {
            "text": result["text"],
            "words": result["words"],
            "confidence": result["confidence"],
            "engine": result["engine"],
            "device": result["device"],
            "latencyMs": result["latencyMs"],
        }
    return out
