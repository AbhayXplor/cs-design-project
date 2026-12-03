"""
Local speech & readiness engine (FastAPI service).

Endpoints
  GET  /health          engine + model status, host resources, active provider
  POST /warmup          force model load (idempotent)
  POST /analyze         one-shot analysis of an uploaded WAV (optionally task-tagged)
  POST /baseline        robust baseline statistics + reliability model
  POST /assess          score a completed assessment from stored task profiles
  GET  /providers       provider catalogue + saved settings (secrets masked)
  PUT  /providers       save provider settings / switch the active provider
  POST /providers/test  probe one provider's connection without switching
  GET  /providers/models  model ids the Gemini key can use
  WS   /ws/session      streaming conversational check-in (legacy path)
  WS   /ws/assess       streaming structured voice assessment (protocol tasks)

Everything binds to loopback. Only the two model instruments (affect, speech)
are provider-specific: with the local provider nothing leaves this machine, and
with Gemini only the per-task audio clip is sent to the configured endpoint.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import threading
import time
import wave
from io import BytesIO

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from . import analysis as analysis_mod
from . import assessment as assessment_mod
from . import baseline as baseline_mod
from . import config, conversation, fusion
from . import protocol as protocol_mod
from .providers.base import ProviderError
from .providers.live import as_instruments as live_instruments
from .providers.registry import PROVIDERS, ROUTER

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("engine.server")

BOOT = {"state": "idle", "startedAt": None, "finishedAt": None, "error": None}
_boot_lock = threading.Lock()


def _load_models() -> None:
    if not _boot_lock.acquire(blocking=False):
        return
    try:
        BOOT.update(state="loading", startedAt=time.time(), error=None)
        ROUTER.load()
        statuses = ROUTER.statuses()
        ready = any(bool(s.get("ready")) for s in statuses)
        BOOT["state"] = "ready" if ready else "degraded"
        if not ready:
            BOOT["error"] = next((s.get("error") for s in statuses if s.get("error")), "no instrument ready")
    except Exception as exc:  # noqa: BLE001
        BOOT.update(state="error", error=f"{type(exc).__name__}: {exc}")
        log.exception("model boot failed")
    finally:
        BOOT["finishedAt"] = time.time()
        _boot_lock.release()


def _ensure_loading() -> None:
    if BOOT["state"] in ("idle", "error"):
        threading.Thread(target=_load_models, daemon=True).start()


def _resources() -> dict:
    out: dict = {}
    try:
        import psutil

        vm = psutil.virtual_memory()
        proc = psutil.Process()
        out["ram"] = {
            "totalMb": round(vm.total / 1e6, 0),
            "usedMb": round((vm.total - vm.available) / 1e6, 0),
            "processMb": round(proc.memory_info().rss / 1e6, 0),
        }
    except Exception:  # noqa: BLE001
        pass
    try:
        import torch

        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            out["gpu"] = {
                "name": torch.cuda.get_device_name(0),
                "totalMb": round(total / 1e6, 0),
                "freeMb": round(free / 1e6, 0),
                "allocatedMb": round(torch.cuda.memory_allocated() / 1e6, 1),
                "reservedMb": round(torch.cuda.memory_reserved() / 1e6, 1),
                "peakAllocatedMb": round(torch.cuda.max_memory_allocated() / 1e6, 1),
            }
        else:
            out["gpu"] = {"name": None}
    except Exception:  # noqa: BLE001
        out["gpu"] = {"name": None}
    return out


def _status_payload() -> dict:
    return {
        "engine": {
            "name": "voice-shift local engine",
            "version": config.ENGINE_VERSION,
            "schema": config.SCHEMA_VERSION,
            "python": __import__("sys").version.split()[0],
        },
        "boot": dict(BOOT),
        "models": ROUTER.statuses(),
        "provider": ROUTER.describe(),
        "resources": _resources(),
        "audio": {"sampleRate": config.SR, "frameMs": config.UTTERANCE["frame_ms"]},
    }


app = FastAPI(title="voice-shift local engine", version=config.ENGINE_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3100", "http://127.0.0.1:3100"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup() -> None:
    _ensure_loading()


@app.get("/health")
async def health() -> dict:
    _ensure_loading()
    return _status_payload()


@app.post("/warmup")
async def warmup() -> dict:
    _ensure_loading()
    for _ in range(600):
        if BOOT["state"] in ("ready", "degraded", "error"):
            break
        await asyncio.sleep(0.25)
    return _status_payload()


# ------------------------------------------------------------------ providers
@app.get("/providers")
async def providers_endpoint() -> dict:
    """Catalogue + saved settings. API keys are never returned, only their presence."""
    return {**ROUTER.public_settings(), "status": ROUTER.describe(), "models": ROUTER.statuses()}


@app.put("/providers")
async def providers_update(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="body must be JSON")
    try:
        public = ROUTER.update(payload if isinstance(payload, dict) else {})
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # A provider change invalidates any loaded instruments: reload in the
    # background so the UI keeps working while heavy local weights warm up.
    BOOT.update(state="idle", error=None)
    _ensure_loading()
    return {**public, "status": ROUTER.describe(), "models": ROUTER.statuses()}


@app.post("/providers/test")
async def providers_test(payload: dict | None = None) -> dict:
    target = (payload or {}).get("provider")
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(None, ROUTER.test, target)
    except ProviderError as exc:
        return {"provider": target or ROUTER.settings()["active"], "ok": False, "message": str(exc)}
    except Exception as exc:  # noqa: BLE001 - report, never crash the probe
        return {"provider": target or ROUTER.settings()["active"], "ok": False,
                "message": f"{type(exc).__name__}: {exc}"}


@app.get("/providers/models")
async def providers_models() -> dict:
    loop = asyncio.get_running_loop()
    try:
        models = await loop.run_in_executor(None, ROUTER.models)
        return {"ok": True, "models": models}
    except ProviderError as exc:
        return {"ok": False, "models": [], "message": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "models": [], "message": f"{type(exc).__name__}: {exc}"}


@app.post("/baseline")
async def baseline_endpoint(payload: dict) -> dict:
    sessions = payload.get("sessions") or []
    return baseline_mod.build_baseline(sessions)


def _decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(BytesIO(data), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        width = w.getsampwidth()
        raw = w.readframes(n)
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        x = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x.astype(np.float32), sr


def _run_analysis(pcm: np.ndarray, sr: int, baseline: dict | None, ctx: dict) -> dict:
    profile = analysis_mod.analyze(pcm, sr, ctx)
    assessment = fusion.assess(profile, baseline, ctx)
    return {"profile": profile, "assessment": assessment}


@app.post("/analyze")
async def analyze_endpoint(
    audio: UploadFile = File(...),
    baseline: str | None = Form(default=None),
    onset_latency_ms: float | None = Form(default=None),
    task: str | None = Form(default=None),
) -> dict:
    data = await audio.read()
    pcm, sr = _decode_wav(data)
    bl = json.loads(baseline) if baseline else None
    ctx = {"onsetLatencyMs": onset_latency_ms}
    if task:
        ctx["task"] = task
        ctx["taskKind"] = config.TASK_BY_ID.get(task, {}).get("kind", "passage")
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _run_analysis, pcm, sr, bl, ctx)


@app.post("/assess")
async def assess_endpoint(payload: dict) -> dict:
    """Score a finished assessment from task profiles (no audio required)."""
    tasks = payload.get("tasks") or []
    baseline = payload.get("baseline") or {}
    driver = payload.get("driver") or {}
    return assessment_mod.assess_session(tasks, driver, baseline)


# --------------------------------------------------------------- live session
def _transcript_payload(text: str) -> dict:
    """A transcript in the shape the analysis pipeline expects.

    The live session publishes words, not timings, so the token list carries the
    words only: syllable counts and lexical features work from them, and nothing
    downstream is told a timing it does not have.
    """
    tokens = [w.strip(".,!?;:\"'()[]") for w in text.split()]
    words = [{"w": w, "start": None, "end": None} for w in tokens if w]
    return {"text": text, "words": words, "engine": "gemini-live",
            "language": "en", "confidence": None, "durationSec": None}


class LiveSession:
    """
    Streaming segmentation + incremental scoring for the conversational path.

    The browser sends 16 kHz PCM16 mono frames. This class decides where speech
    starts and stops (energy relative to an adaptive noise floor, with hangover),
    keeps a 300 ms pre-roll so onsets are not clipped, and hands completed
    utterances to the analysis pipeline.
    """

    def __init__(self, send) -> None:
        self.send = send
        self.baseline: dict | None = None
        self.dialogue = None
        self.turns: list[dict] = []
        self.frame = int(config.SR * config.UTTERANCE["frame_ms"] / 1000)
        self.pending = np.zeros(0, dtype=np.float32)
        self.preroll = np.zeros(0, dtype=np.float32)
        self.utterance = np.zeros(0, dtype=np.float32)
        self.in_speech = False
        self.silence_ms = 0
        self.onset_run = 0
        self.history: list[float] = []
        self.floor_db = -70.0
        self.agent_done_at: float | None = None
        self.utterance_started_at: float | None = None
        self.busy = False
        self.backlog: list[bytes] = []
        self.backlog_bytes = 0
        self.turn_seq = 0
        self.max_speech_ms = config.UTTERANCE["max_utterance_ms"]
        self.finished = False
        # This is the path worth streaming: free-form speech with no scripted task
        # boundaries. One session spans the whole conversation so the model keeps
        # the thread from turn to turn, and each turn reads only its own window.
        self.live = None
        self.live_mark: dict | None = None
        # How many voiced replies the agent has produced so far. A turn with no
        # new speech falls back to the scripted interviewer instead of leaving
        # the driver in silence.
        self.agent_audio_msgs = 0
        # Consecutive turns in a live session that drew no voice at all.
        self.silent_turns = 0
        # Monitor mode: the conversation belongs to the browser (one Gemini Live
        # session proxied by the app server). This session then opens no model
        # session, speaks nothing, and scores the transcript handed to it.
        self.monitor = False
        self.injected_text: str | None = None

    @staticmethod
    def _chunk_db(x: np.ndarray) -> float:
        return float(20.0 * np.log10(np.sqrt(np.mean(x**2) + 1e-12) + 1e-9))

    def start(self, driver: dict) -> dict:
        self.baseline = driver.get("baseline")
        self.monitor = (driver.get("mode") or "").strip().lower() == "monitor"
        if self.monitor:
            # The browser owns the conversation, so the only job left here is
            # measurement: no model session, no scripted question, ever.
            self.dialogue = None
            return {
                "type": "ready",
                "driver": {"name": driver.get("driverName"),
                           "calibrated": bool(driver.get("calibrated"))},
                "engine": _status_payload()["models"],
                "agent": "monitor",
                "voiceModel": None,
                "voiceError": None,
                "prompt": None,
                "conversation": {
                    "targetSeconds": config.CONVERSATION["target_seconds"],
                    "maxSeconds": config.CONVERSATION["max_seconds"],
                    "idealTurns": config.CONVERSATION["ideal_turns"],
                    "stages": [{"id": s["id"], "label": s["label"]}
                               for s in config.CONVERSATION_STAGES],
                },
            }
        from .protocol import Dialogue

        self.dialogue = Dialogue(driver.get("driverName") or "Captain",
                                 bool(driver.get("calibrated")))
        self.live = ROUTER.open_live({"task": None, "taskKind": "dialogue", "mode": "conversation"})
        if self.live is not None and getattr(self.live, "speaks", False):
            waiter = getattr(self.live, "wait_ready", None)
            if callable(waiter):
                waiter(8.0)
        speaks = bool(self.live is not None and getattr(self.live, "speaks", False)
                      and getattr(self.live, "model", None))
        voice_error = None
        if not speaks:
            session_error = getattr(self.live, "error", None) if self.live is not None else None
            if self.live is not None:
                try:
                    self.live.cancel()
                except Exception:  # noqa: BLE001 - teardown must not block the greeting
                    pass
                self.live = None
            active = (ROUTER.settings().get("active") or "").strip()
            voice_error = (session_error or ROUTER.live_error or
                           ("provider is set to Local" if active == "local" else
                            "the live model did not open"))[:180]
        return {
            "type": "ready",
            "driver": {"name": driver.get("driverName"), "calibrated": bool(driver.get("calibrated"))},
            "engine": _status_payload()["models"],
            # "live" means the model voices its own turns and the renderer plays
            # them; "text" is the scripted fallback when no live model opened.
            "agent": "live" if speaks else "text",
            # Which model is actually speaking, and why it is not the model when
            # the browser voice is standing in. Both are shown in the renderer,
            # so "is this really Gemini?" has an answer on screen.
            "voiceModel": getattr(self.live, "model", None) if speaks else None,
            "voiceError": voice_error,
            "prompt": None if speaks else self.dialogue.opening(),
            "conversation": {
                "targetSeconds": config.CONVERSATION["target_seconds"],
                "maxSeconds": config.CONVERSATION["max_seconds"],
                "idealTurns": config.CONVERSATION["ideal_turns"],
                "stages": [{"id": s["id"], "label": s["label"]}
                           for s in config.CONVERSATION_STAGES],
            },
        }

    def drain_agent(self) -> list[dict]:
        """Frames the agent has produced since the last drain, ready to send."""
        if self.live is None:
            return []
        out: list[dict] = []
        for evt in self.live.spoken():
            kind = evt.get("kind")
            if kind == "audio":
                self.agent_audio_msgs += 1
                out.append({"type": "agent_audio", "data": evt.get("data"), "rate": 24000})
            elif kind == "text":
                out.append({"type": "agent_text", "text": evt.get("text")})
            elif kind == "interrupted":
                out.append({"type": "interrupted"})
            elif kind == "turn_end":
                out.append({"type": "agent_turn_end"})
            elif kind == "complete":
                out.append({"type": "agent_complete"})
        return out

    def feed(self, pcm16: bytes) -> list[dict]:
        if self.live is not None and getattr(self.live, "agent_speaking", False):
            # While the agent is speaking, anything the microphone picks up is
            # the agent itself (or the driver talking over it) - never a turn to
            # measure, and never something to feed back into the session.
            return []
        x = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        if self.live is not None:
            # Across the conversation the audio runs continuously, so the model
            # hears the whole session and its transcript is ready as the turn ends.
            self.live.push(x)
        self.pending = np.concatenate([self.pending, x])
        events: list[dict] = []
        gate = config.UTTERANCE

        while len(self.pending) >= self.frame:
            frame, self.pending = self.pending[: self.frame], self.pending[self.frame:]
            db = self._chunk_db(frame)

            if not self.in_speech:
                self.history.append(db)
                if len(self.history) > 150:
                    self.history.pop(0)
                if len(self.history) >= 25:
                    self.floor_db = float(np.percentile(self.history, 15))
                self.preroll = np.concatenate([self.preroll, frame])[-int(0.3 * config.SR):]
                voiced = db > self.floor_db + gate["speech_onset_db"] and db > -48.0
                self.onset_run = self.onset_run + 1 if voiced else 0
                if self.onset_run >= gate["speech_onset_frames"]:
                    self.in_speech = True
                    self.silence_ms = 0
                    self.utterance = self.preroll.copy()
                    self.utterance_started_at = time.time()
                    self.preroll = np.zeros(0, dtype=np.float32)
                    # A turn boundary for the streaming session too: everything it
                    # logs from here belongs to this utterance.
                    self.live_mark = self.live.mark() if self.live is not None else None
                    events.append({"type": "speech_start", "utteranceId": f"u{self.turn_seq + 1}"})
            else:
                self.utterance = np.concatenate([self.utterance, frame])
                voiced = db > self.floor_db + gate["speech_onset_db"] - 2.0
                self.silence_ms = 0 if voiced else self.silence_ms + gate["frame_ms"]
                dur_ms = len(self.utterance) / config.SR * 1000.0
                if self.silence_ms >= gate["speech_hangover_ms"] or dur_ms >= self.max_speech_ms:
                    events.append(self._close_utterance(force=dur_ms >= self.max_speech_ms))

        return [e for e in events if e]

    def _close_utterance(self, force: bool = False) -> dict:
        audio = self.utterance
        self.utterance = np.zeros(0, dtype=np.float32)
        self.in_speech = False
        self.onset_run = 0
        self.silence_ms = 0
        duration_ms = len(audio) / config.SR * 1000.0

        if duration_ms < config.UTTERANCE["min_utterance_ms"] and not force:
            return {"type": "discarded", "reason": "too_short", "durationMs": round(duration_ms)}

        latency = None
        if self.agent_done_at and self.utterance_started_at:
            latency = max(120.0, (self.utterance_started_at - self.agent_done_at) * 1000.0)
        self.agent_done_at = None
        return {"type": "__analyze__", "pcm": audio,
                "onsetLatencyMs": latency, "durationMs": round(duration_ms)}

    def queue_audio(self, pcm: bytes) -> None:
        self.backlog.append(pcm)
        self.backlog_bytes += len(pcm)
        while self.backlog_bytes > 16 * 2 * 40 and len(self.backlog) > 1:
            self.backlog_bytes -= len(self.backlog.pop(0))

    def drain_backlog(self) -> bytes:
        data = b"".join(self.backlog)
        self.backlog.clear()
        self.backlog_bytes = 0
        return data

    async def _wait_for_transcript(self, timeout: float) -> str:
        """The driver's words for this turn, if the live session has published them."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.injected_text:
                text, self.injected_text = self.injected_text, None
                return text
            await asyncio.sleep(0.05)
        text, self.injected_text = self.injected_text, None
        return text or ""

    async def analyze_turn(self, evt: dict) -> list[dict]:
        replied_before = self.agent_audio_msgs
        self.turn_seq += 1
        analysis_id = f"t{self.turn_seq}"
        out: list[dict] = [{"type": "analysing", "utteranceId": analysis_id}]
        loop = asyncio.get_running_loop()
        ctx = {"onsetLatencyMs": evt.get("onsetLatencyMs"), "task": "dialogue", "taskKind": "passage"}
        if self.monitor:
            # The words come from the live session that is already running in the
            # browser. Nothing else on this path can produce a transcript, so a
            # missing one is reported honestly rather than silently guessed.
            said = await self._wait_for_transcript(2.0)
            log.info("monitor turn %s transcript wait -> %r", analysis_id, said[:60])
            if said:
                ctx["preset"] = {"provider": "gemini-live", "asr": _transcript_payload(said)}
                log.info("turn %s transcript from the live session: %s", analysis_id, said[:90])
        mark, self.live_mark = self.live_mark, None
        if self.live is not None and mark is not None:
            preset = None
            try:
                # The turn is over: the silence tail lets the server finalise it
                # now, and the wait is bounded so a dead session costs one short
                # pause rather than the conversation.
                self.live.close_utterance()
                streamed = await loop.run_in_executor(None, self.live.collect, mark, 2.5)
                preset = live_instruments(streamed)
            except Exception as exc:  # noqa: BLE001 - the batch call answers instead
                log.warning("live turn slice failed: %s", exc)
            if preset:
                ctx["preset"] = preset
                log.info("live instruments ready for turn %s: %s",
                         analysis_id, ", ".join(sorted(preset)))
        result = await loop.run_in_executor(
            None, _run_analysis, evt["pcm"], config.SR, self.baseline, ctx,
        )
        profile, assessment = result["profile"], result["assessment"]
        evt.pop("pcm", None)

        if profile.get("speechSec", 0.0) < 0.45:
            self.turn_seq -= 1
            return out + [{"type": "discarded", "reason": "no_speech_detected",
                           "durationMs": round(profile.get("durationSec", 0.0) * 1000)}]

        self.turns.append({"profile": profile, "assessment": assessment})
        verdict = conversation.verdict(self.turns, self.baseline)
        out.append({"type": "turn", "utteranceId": analysis_id, "turnIndex": self.turn_seq,
                    "profile": profile, "assessment": assessment, "partial": verdict})

        speaks = bool(self.live is not None and getattr(self.live, "speaks", False))
        voiced = self.agent_audio_msgs > replied_before
        if speaks and not voiced:
            # The model usually starts speaking while this turn is being scored.
            deadline = time.monotonic() + 6.0
            while time.monotonic() < deadline and self.agent_audio_msgs == replied_before:
                await asyncio.sleep(0.1)
            voiced = self.agent_audio_msgs > replied_before

        if speaks and not voiced:
            # Still nothing. Ask the model to take its turn rather than putting a
            # question of our own in its mouth: what comes next has to come from
            # what the driver just said, and a scripted prompt here is what turns
            # a conversation back into a questionnaire.
            try:
                self.live.nudge(
                    "The driver has just finished answering you. Reply to what they said, "
                    "in one or two short sentences, and ask your next question naturally."
                )
            except Exception as exc:  # noqa: BLE001 - a nudge is best effort
                log.info("could not nudge the live model: %s", exc)
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and self.agent_audio_msgs == replied_before:
                await asyncio.sleep(0.1)
            voiced = self.agent_audio_msgs > replied_before

        if speaks:
            self.silent_turns = 0 if voiced else self.silent_turns + 1

        nxt = None
        if not speaks and not self.monitor and self.dialogue:
            # No live model at all: the deterministic interviewer is the only
            # thing that can keep a check-in going, and the renderer labels it as
            # the browser voice rather than the agent.
            nxt = self.dialogue.respond(
                {"profile": profile, "assessment": assessment},
                hints={"needs": verdict.get("needs") or [],
                       "speechSeconds": verdict.get("speechSeconds"),
                       "coverage": verdict.get("coverage")},
            )
        if nxt:
            out.append({"type": "prompt", "prompt": nxt})
        elif speaks and self.silent_turns >= 3:
            # Three turns in a row with no voice from a session that opened is a
            # broken session, not a conversation: close and report what was
            # measured instead of leaving the driver talking to nothing.
            out.append({"type": "ready_to_close", "verdict": self.finalise()})
        elif not speaks and not self.monitor and not voiced:
            # Text mode with nothing left to ask: that is the end of the
            # interview. In monitor mode the browser decides when the
            # conversation is over, so silence is never a reason to close.
            out.append({"type": "ready_to_close", "verdict": self.finalise()})
        return out

    def finalise(self) -> dict:
        if self.live is not None:
            try:
                self.live.cancel()
            except Exception:  # noqa: BLE001 - teardown must not raise
                pass
            self.live = None
        self.live_mark = None
        verdict = conversation.verdict(self.turns, self.baseline)
        verdict["farewell"] = self.dialogue.farewell(verdict) if self.dialogue else ""
        verdict["turnCount"] = len(self.turns)
        verdict["durationSec"] = round(float(verdict.get("speechSeconds") or 0.0), 1)
        return verdict

    def flush(self) -> list[dict]:
        if self.in_speech and len(self.utterance) > 0:
            return [self._close_utterance(force=True)]
        return []


class _WsSender:
    """Single writer for a socket.

    The agent's speech is pumped from a background task while the request loop
    also answers. Starlette does not allow two concurrent sends on one socket,
    so every frame goes through this queue.
    """

    def __init__(self, ws: WebSocket) -> None:
        self._ws = ws
        self._queue: asyncio.Queue = asyncio.Queue()
        self._task = asyncio.create_task(self._run())

    async def send(self, obj: dict) -> None:
        await self._queue.put(obj)

    async def _run(self) -> None:
        while True:
            obj = await self._queue.get()
            try:
                await self._ws.send_json(obj)
            except Exception:  # noqa: BLE001 - the socket is gone
                return

    def close(self) -> None:
        self._task.cancel()


async def _pump_agent(sess: LiveSession, sender: _WsSender) -> None:
    """Forward the agent's speech as soon as it arrives, not when the next
    microphone frame happens to come in (the renderer mutes the mic meanwhile)."""
    while True:
        for evt in sess.drain_agent():
            await sender.send(evt)
        await asyncio.sleep(0.03)


@app.websocket("/ws/session")
async def session_ws(ws: WebSocket) -> None:
    await ws.accept()
    sess: LiveSession | None = None
    sender = _WsSender(ws)
    pump: asyncio.Task | None = None
    inbox: asyncio.Queue = asyncio.Queue()

    async def reader() -> None:
        """Read the socket while scoring is running.

        Scoring a turn takes longer than the socket takes to deliver the next
        message, so the words for this turn would sit unread in the buffer until
        analysis finished — and analysis is what needs them. The reader lifts
        transcripts out of the stream immediately and queues everything else.
        """
        try:
            while True:
                raw = await ws.receive_json()
                if raw.get("type") == "turn_text":
                    said = (raw.get("text") or "").strip()
                    if sess is not None and said:
                        sess.injected_text = said
                    continue
                await inbox.put(raw)
        except Exception:  # noqa: BLE001 - any read failure ends the session
            await inbox.put({"type": "__disconnect__"})

    recv_task = asyncio.create_task(reader())
    try:
        while True:
            msg = await inbox.get()
            kind = msg.get("type")
            if kind == "__disconnect__":
                break

            if kind == "start":
                _ensure_loading()
                sess = LiveSession(sender.send)
                ready = sess.start(msg)
                await sender.send(ready)
                if ready.get("agent") == "live":
                    pump = asyncio.create_task(_pump_agent(sess, sender))
                continue

            if sess is None:
                await sender.send({"type": "error", "message": "session not started"})
                continue

            if kind == "audio":
                payload = base64.b64decode(msg["pcm"])
                if sess.busy:
                    sess.queue_audio(payload)
                    continue

                async def dispatch(events: list[dict]) -> None:
                    for evt in events:
                        if evt["type"] == "__analyze__":
                            sess.busy = True
                            try:
                                for out in await sess.analyze_turn(evt):
                                    await ws.send_json(out)
                            finally:
                                sess.busy = False
                            replay = sess.drain_backlog()
                            if replay:
                                await dispatch(sess.feed(replay))
                        else:
                            await sender.send(evt)

                await dispatch(sess.feed(payload))

            elif kind == "agent_done":
                sess.agent_done_at = time.time()

            elif kind == "turn_text":
                # The browser's live session already transcribed this turn. The
                # engine measures the audio it heard and scores these words, so
                # no second transcription request is ever made.
                said = (msg.get("text") or "").strip()
                if said:
                    sess.injected_text = said
                    log.info("monitor transcript received: %r", said[:60])

            elif kind == "end":
                if pump is not None:
                    pump.cancel()
                    pump = None
                for evt in sess.flush():
                    if evt["type"] == "__analyze__":
                        for out in await sess.analyze_turn(evt):
                            await sender.send(out)
                    elif evt["type"] != "__analyze__":
                        await sender.send(evt)
                await sender.send({"type": "verdict", "verdict": sess.finalise()})
                sess.finished = True

            elif kind == "ping":
                await sender.send({"type": "pong", "t": time.time()})

    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        log.exception("session error")
        try:
            await sender.send({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        except Exception:  # noqa: BLE001
            pass
    finally:
        recv_task.cancel()
        if pump is not None:
            pump.cancel()
        # The streaming session must never outlive the conversation that owns it.
        if sess is not None and sess.live is not None:
            sess.live.cancel()
        sender.close()


# ------------------------------------------------------- structured assessment
# The ten-task protocol never streams. Every task has known boundaries, so the
# batch instruments (one request for each task that needs them) are cheaper and
# far more predictable than a session that has to stay healthy for three minutes.
# Streaming belongs to the conversational check-in, which has no scripted
# boundaries and benefits from the transcript landing as the turn closes.


class TaskRecorder:
    """
    Captures one protocol task at a time.

    Unlike the conversational gate, the recorder knows which task it is
    listening for and therefore what "complete" means: a held vowel ends on
    silence after a sustained run, /pataka/ ends when its maximum duration is
    reached, and a read sentence ends after the usual inter-sentence pause. It
    also streams a live quality reading so the driver is told the recording is
    unusable before they have finished the whole protocol.
    """

    def __init__(self, send) -> None:
        self.send = send
        self.baseline: dict | None = None
        self.driver: dict = {}
        self.results: dict[str, dict] = {}
        self.clicks: dict | None = None
        self.attempts: dict[str, int] = {}
        self.frame = int(config.SR * 0.020)
        self.pending = np.zeros(0, dtype=np.float32)
        self.preroll = np.zeros(0, dtype=np.float32)
        self.buffer = np.zeros(0, dtype=np.float32)
        self.history: list[float] = []
        self.floor_db = -70.0
        # Running estimate of this driver's normal speech level through this
        # microphone. Kept in dBFS only for display: the status decision is
        # relative, because dBFS depends on input gain, not on the voice.
        self.voice_db: float | None = None
        self.task: dict | None = None
        self.state = "idle"          # idle | listening | voicing | tail
        self.speech_ms = 0
        self.silence_ms = 0
        self.total_ms = 0
        self.clipped = 0
        self.tick = 0
        self.busy = False
        self.inbox: list[np.ndarray] = []

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _chunk_db(x: np.ndarray) -> float:
        return float(20.0 * np.log10(np.sqrt(np.mean(x**2) + 1e-12) + 1e-9))

    def _protocol_payload(self) -> list[dict]:
        return [{
            "id": t["id"], "kind": t["kind"], "ordinal": t["ordinal"], "title": t["title"],
            "instruction": t["instruction"], "hint": t["hint"], "text": t.get("text"),
            "spoken": t.get("spoken"),
            "targetSec": t["target_s"], "acceptSec": list(t["accept_s"]), "minSec": t["min_s"],
            "fixedSec": t.get("fixed_s"),
            "clicks": self._click_spec(t),
        } for t in config.TASKS]

    @staticmethod
    def _click_spec(task: dict) -> dict | None:
        return protocol_mod.click_spec(task)

    def start(self, msg: dict) -> dict:
        self.baseline = msg.get("baseline")
        self.driver = {"name": msg.get("driverName"), "calibrated": bool(msg.get("calibrated"))}
        _ensure_loading()
        return {
            "type": "ready",
            "driver": self.driver,
            "engine": _status_payload()["models"],
            "protocol": self._protocol_payload(),
            "session": {
                "minSpeechSec": config.PROTOCOL["min_session_speech_s"],
                "minTasks": config.SESSION_GATE["min_tasks"],
                "tasks": len(config.TASKS),
            },
        }

    def begin(self, task_id: str) -> dict:
        task = config.TASK_BY_ID.get(task_id)
        if not task:
            return {"type": "error", "message": f"unknown task {task_id}"}
        self.task = task
        fixed = task.get("fixed_s")
        # Fixed-length tasks record from the first frame: a paced step scored over
        # a VAD-chosen span would give a different denominator every time, which
        # is exactly what a rate comparison cannot tolerate.
        self.state = "fixed" if fixed else "listening"
        self.buffer = np.zeros(0, dtype=np.float32)
        self.preroll = np.zeros(0, dtype=np.float32)
        self.history = []
        self.speech_ms = 0
        self.silence_ms = 0
        self.total_ms = 0
        self.clipped = 0
        self.tick = 0
        clicks = self._click_spec(task)
        self.attempts[task_id] = self.attempts.get(task_id, 0) + 1
        return {"type": "task_armed", "taskId": task_id, "attempt": self.attempts[task_id],
                "maxSec": task["max_s"], "fixedSec": fixed, "clicks": clicks}

    def retry(self, task_id: str) -> dict:
        self.results.pop(task_id, None)
        return {"type": "task_cleared", "taskId": task_id, "progress": self.progress()}

    def progress(self) -> dict:
        done = [t for t in config.TASKS if t["id"] in self.results]
        speech = sum(float((r.get("profile") or {}).get("speechSec") or 0.0) for r in self.results.values())
        missing = [t["id"] for t in config.TASKS if t["id"] not in self.results]
        return {
            "completed": len(done),
            "total": len(config.TASKS),
            "speechSec": round(speech, 1),
            "missing": missing,
            "rejected": {k: v for k, v in self.results.items() if not v.get("accepted")},
        }

    # ------------------------------------------------------------------ feed
    def feed(self, pcm16: bytes) -> list[dict]:
        x = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        if self.state in ("idle",) or self.task is None:
            return []
        self.pending = np.concatenate([self.pending, x])
        events: list[dict] = []
        task = self.task
        stop_silence = float(task["auto_stop_silence_ms"]) / 1000.0
        max_s = float(task["max_s"])

        while len(self.pending) >= self.frame:
            frame, self.pending = self.pending[: self.frame], self.pending[self.frame:]
            db = self._chunk_db(frame)
            self.total_ms += 20
            self.clipped += int(np.mean(np.abs(frame) >= 0.985) * len(frame))

            # Every frame, in every state: the live level window and the floor
            # estimator both read this, and a window that stops growing the moment
            # voicing starts is why the status used to stick on "waiting".
            self.history.append(db)
            if len(self.history) > 200:
                self.history.pop(0)

            if self.state == "fixed":
                self.buffer = np.concatenate([self.buffer, frame])
                if len(self.history) >= 15:
                    self.floor_db = float(np.percentile(self.history, 15))
                if db > self.floor_db + 8.0:
                    self.speech_ms += 20
                self.tick += 1
                if self.tick % 8 == 0:
                    events.append(self._live_quality())
                if self.total_ms / 1000.0 >= float(task["fixed_s"]):
                    events.append({"type": "__analyse__", "taskId": task["id"],
                                   "pcm": self.buffer.copy(), "speechMs": self.speech_ms})
                    self.state = "idle"
                    self.buffer = np.zeros(0, dtype=np.float32)
                    self.task = None
                    break
                continue

            if self.state == "listening":
                if len(self.history) >= 20:
                    self.floor_db = float(np.percentile(self.history, 15))
                self.preroll = np.concatenate([self.preroll, frame])[-int(0.25 * config.SR):]
                # Relative only. An absolute dBFS gate here silently discarded
                # every take from a low-gain microphone, however clearly the
                # driver spoke.
                if db > self.floor_db + 10.0:
                    self.state = "voicing"
                    self.buffer = self.preroll.copy()
                    self.preroll = np.zeros(0, dtype=np.float32)
                    self.speech_ms = 20
                    events.append({"type": "voicing", "taskId": task["id"]})
            elif self.state in ("voicing", "tail"):
                self.buffer = np.concatenate([self.buffer, frame])
                if db > self.floor_db + 8.0:
                    self.state = "voicing"
                    self.silence_ms = 0
                    self.speech_ms += 20
                else:
                    self.state = "tail"
                    self.silence_ms += 20

            self.tick += 1
            if self.tick % 8 == 0:
                events.append(self._live_quality())

            dur_s = len(self.buffer) / config.SR
            speech_s = self.speech_ms / 1000.0
            ended = False
            if self.state == "tail" and self.silence_ms / 1000.0 >= stop_silence and speech_s >= 0.5:
                ended = True
            if speech_s >= max_s or dur_s >= max_s + 5.0:
                ended = True
            if self.state == "listening" and self.total_ms / 1000.0 >= max_s + 5.0:
                ended = True

            if ended:
                events.append({"type": "__analyse__", "taskId": task["id"],
                               "pcm": self.buffer.copy(), "speechMs": self.speech_ms})
                self.state = "idle"
                self.buffer = np.zeros(0, dtype=np.float32)
                self.task = None
                break

        return events

    def _live_quality(self) -> dict:
        """
        Live recording status, judged against the room, never against dBFS.

        The old test was `level < -44 dBFS -> quiet`. That is a property of the
        input gain, not of the driver: a correct voice into a low-gain interface
        sits at -55 dBFS, and the message told them to speak up. It also averaged
        the last 0.5 s, which in a paced run is mostly the gap between syllables.
        What matters is whether the voice is above the room by enough to measure,
        so the level here is the loudest recent frame and every decision is in dB
        relative to the measured floor.
        """
        recent = np.asarray(self.history[-80:], dtype=np.float64) if self.history else np.zeros(0)
        level = float(np.percentile(recent, 90)) if recent.size else -70.0
        voiced = bool(recent.size and (recent > self.floor_db + 9.0).any())
        snr = level - self.floor_db
        clip_pct = 100.0 * self.clipped / max(1, len(self.buffer) or len(self.pending) or 1)

        if voiced:
            self.voice_db = level if self.voice_db is None else 0.8 * self.voice_db + 0.2 * level

        # The floor needs about a second of audio before it means anything; before
        # that every reading is an artefact of the initial guess.
        warming = recent.size < 40
        if clip_pct > 1.0:
            status = "clipping"
        elif warming or self.state == "idle":
            status = "waiting"
        elif not voiced:
            # Nothing above the room. During the lead-in that is expected; after
            # four seconds of a take it is the thing the driver needs told, and
            # whether it is their level or the room depends on the measured floor.
            if self.total_ms < 4000 and self.speech_ms <= 0:
                status = "waiting"
            elif self.state == "listening" and self.floor_db > -45.0:
                status = "noisy"
            else:
                status = "quiet"
        elif snr < 9.0:
            status = "noisy"
        else:
            status = "good"
        return {
            "type": "capture",
            "taskId": (self.task or {}).get("id"),
            "speechMs": self.speech_ms,
            "levelDb": round(level, 1),
            "voiceDb": round(self.voice_db, 1) if self.voice_db is not None else None,
            "noiseDb": round(self.floor_db, 1),
            "snrDb": round(snr, 1),
            "clipPct": round(clip_pct, 2),
            "status": status,
            "state": self.state,
        }

    # ------------------------------------------------------------- analysis
    async def analyse(self, evt: dict) -> list[dict]:
        task = config.TASK_BY_ID.get(evt["taskId"])
        if not task:
            return [{"type": "error", "message": "unknown task"}]
        self.busy = True
        out: list[dict] = [{"type": "analysing", "taskId": task["id"]}]
        loop = asyncio.get_running_loop()
        ctx = {"task": task["id"], "taskKind": task["kind"], "onsetLatencyMs": None,
               "clicks": self._click_spec(task)}

        try:
            profile = await loop.run_in_executor(None, analysis_mod.analyze, evt["pcm"], config.SR, ctx)
        finally:
            self.busy = False

        speech = float(profile.get("speechSec") or 0.0)
        quality = float((profile.get("acoustic") or {}).get("quality", {}).get("score") or 0.0)
        accepted = speech >= float(task["min_s"])
        reasons: list[str] = []
        if speech < float(task["min_s"]):
            reasons.append("too_little_speech")
        if quality < 0.35:
            reasons.append("poor_recording_quality")

        record = {
            "taskId": task["id"],
            "kind": task["kind"],
            "profile": profile,
            "accepted": bool(accepted and quality >= 0.35),
            "reasons": reasons,
            "attempt": self.attempts.get(task["id"], 1),
            # The metronome schedule travels with the take so the capacity model
            # can reconstruct exactly which beat each syllable belonged to.
            "clicks": ctx.get("clicks"),
        }
        # Keep even a rejected take: it is evidence about the recording, not the
        # driver, and the UI can show why the task needs another attempt.
        self.results[task["id"]] = record

        out.append({
            "type": "task_result",
            "taskId": task["id"],
            "accepted": record["accepted"],
            "reasons": reasons,
            "profile": profile,
            "speechSec": round(speech, 2),
            "quality": round(quality, 3),
            "progress": self.progress(),
        })
        if record["accepted"] and all(t["id"] in self.results for t in config.TASKS):
            out.append({"type": "protocol_complete", "progress": self.progress()})
        return out

    def finalise(self) -> dict:
        tasks = [self.results[t["id"]] for t in config.TASKS
                 if t["id"] in self.results and self.results[t["id"]].get("accepted")]
        verdict = assessment_mod.assess_session(tasks, self.driver, self.baseline or {})
        verdict["protocol"] = {
            "completed": len(tasks),
            "total": len(config.TASKS),
            "attempts": dict(self.attempts),
        }
        return verdict


@app.websocket("/ws/assess")
async def assess_ws(ws: WebSocket) -> None:
    await ws.accept()
    rec: TaskRecorder | None = None
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")

            if kind == "start":
                _ensure_loading()
                rec = TaskRecorder(ws.send_json)
                await ws.send_json(rec.start(msg))
                continue

            if rec is None:
                await ws.send_json({"type": "error", "message": "session not started"})
                continue

            if kind == "task_begin":
                await ws.send_json(rec.begin(msg.get("taskId") or ""))

            elif kind == "task_end":
                events = rec.feed(b"")
                # flush whatever is buffered: force the pending task closed
                if rec.task is not None and len(rec.buffer) > 0:
                    evt = {"type": "__analyse__", "taskId": rec.task["id"],
                           "pcm": rec.buffer.copy(), "speechMs": rec.speech_ms}
                    rec.state = "idle"
                    rec.buffer = np.zeros(0, dtype=np.float32)
                    rec.task = None
                    events.append(evt)
                for evt in events:
                    if evt["type"] == "__analyse__":
                        for out in await rec.analyse(evt):
                            await ws.send_json(out)
                    else:
                        await ws.send_json(evt)

            elif kind == "retry":
                await ws.send_json(rec.retry(msg.get("taskId") or ""))

            elif kind == "audio":
                payload = base64.b64decode(msg["pcm"])
                if rec.busy:
                    rec.inbox.append(np.frombuffer(payload, dtype="<i2"))
                    continue
                events = rec.feed(payload)
                for evt in events:
                    if evt["type"] == "__analyse__":
                        for out in await rec.analyse(evt):
                            await ws.send_json(out)
                    else:
                        await ws.send_json(evt)
                if rec.inbox and not rec.busy:
                    merged = np.concatenate(rec.inbox)
                    rec.inbox.clear()
                    events = rec.feed(merged.astype("<i2").tobytes())
                    for evt in events:
                        if evt["type"] == "__analyse__":
                            for out in await rec.analyse(evt):
                                await ws.send_json(out)
                        else:
                            await ws.send_json(evt)

            elif kind == "finish":
                await ws.send_json({"type": "verdict", "verdict": rec.finalise()})

            elif kind == "ping":
                await ws.send_json({"type": "pong", "t": time.time()})

    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        log.exception("assessment error")
        try:
            await ws.send_json({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        except Exception:  # noqa: BLE001
            pass



def main() -> None:
    import uvicorn

    uvicorn.run(app, host=config.RUNTIME["host"], port=config.RUNTIME["port"], log_level="info")


if __name__ == "__main__":
    main()
