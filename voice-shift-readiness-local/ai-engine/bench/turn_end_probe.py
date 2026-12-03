"""Which signal ends a user turn on gemini-3.8-live?

A conversation needs several turns on one session, so `audioStreamEnd` (which
closes the audio stream) cannot be the answer. This compares sending trailing
silence against explicit activity boundaries with automatic VAD disabled.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import wave
from pathlib import Path

import numpy as np
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.providers.live import AFFECT_TOOL, CONVERSATION_INSTRUCTION, SYSTEM_INSTRUCTION, websocket_url  # noqa: E402

PROMPT = CONVERSATION_INSTRUCTION if os.environ.get("PROMPT", "conversation") == "conversation" else SYSTEM_INSTRUCTION
TEMP = 0.8 if os.environ.get("PROMPT", "conversation") == "conversation" else 0.1

FIXTURE = ROOT / "bench" / "fixtures" / "passage.wav"
MODEL = "gemini-3.8-live"


def key() -> str:
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if os.environ.get(name):
            return os.environ[name].strip()
    raise SystemExit("no key")


def load_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        from math import gcd

        from scipy.signal import resample_poly

        g = gcd(int(sr), 16000)
        x = resample_poly(x, 16000 // g, int(sr) // g).astype(np.float32)
    return x


def audio_msg(piece: np.ndarray) -> str:
    pcm = (np.clip(piece, -1, 1) * 32767).astype("<i2").tobytes()
    return json.dumps(
        {
            "realtimeInput": {
                "audio": {"data": base64.b64encode(pcm).decode("ascii"), "mimeType": "audio/pcm;rate=16000"}
            }
        }
    )


def run(label: str, manual: bool) -> dict:
    url = websocket_url("https://generativelanguage.googleapis.com", "v1beta", key())
    audio = load_16k(FIXTURE)
    chunk = 1600
    setup = {
        "model": f"models/{MODEL}",
        "generationConfig": {"responseModalities": ["AUDIO"], "temperature": TEMP},
        "systemInstruction": {"parts": [{"text": PROMPT}]},
        "tools": [AFFECT_TOOL],
        "inputAudioTranscription": {"languageCodes": ["en-US"]},
        "outputAudioTranscription": {},
        "contextWindowCompression": {"slidingWindow": {}},
    }
    if manual:
        setup["realtimeInputConfig"] = {"automaticActivityDetection": {"disabled": True}}

    got = {"audio": 0, "text": "", "turn_end": 0, "finals": [], "tool": []}
    with connect(url, open_timeout=20, close_timeout=5, max_size=32 * 1024 * 1024) as ws:
        ws.send(json.dumps({"setup": setup}))
        while True:
            msg = json.loads(ws.recv(timeout=25))
            if "setupComplete" in msg:
                break
            if msg.get("error"):
                return {"label": label, "fatal": msg}

        if manual:
            ws.send(json.dumps({"realtimeInput": {"activityStart": {}}}))
        for i in range(0, audio.size, chunk):
            ws.send(audio_msg(audio[i : i + chunk]))
            time.sleep(chunk / 16000.0)
        if manual:
            ws.send(json.dumps({"realtimeInput": {"activityEnd": {}}}))
        else:
            # Trailing silence, like an open microphone in a quiet room.
            zeros = np.zeros(chunk, dtype=np.float32)
            for _ in range(60):
                ws.send(audio_msg(zeros))
                time.sleep(0.1)

        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                msg = json.loads(ws.recv(timeout=2.0))
            except TimeoutError:
                continue
            sc = msg.get("serverContent") or {}
            if msg.get("toolCall"):
                got["tool"].append(msg["toolCall"])
            for part in ((sc.get("modelTurn") or {}).get("parts") or []):
                if (part.get("inlineData") or {}).get("data"):
                    got["audio"] += 1
                if part.get("text"):
                    got["text"] += part["text"]
            tr = sc.get("inputTranscription") or {}
            if tr.get("text"):
                got["finals"].append(tr["text"])
            ot = sc.get("outputTranscription") or {}
            if ot.get("text"):
                got["text"] += ot["text"]
            if sc.get("turnComplete"):
                got["turn_end"] += 1
                break
        try:
            ws.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
        except Exception:  # noqa: BLE001
            pass
    return {"label": label, **got}


CASES = os.environ.get("CASES", "both")
for label, manual in (
    (("trailing silence", False),)
    if CASES == "silence"
    else (("activity boundaries", True), ("trailing silence", False))
):
    try:
        res = run(label, manual)
    except Exception as exc:  # noqa: BLE001
        res = {"label": label, "error": f"{type(exc).__name__}: {exc}"}
    print(
        f"\n[{label}] audio={res.get('audio')} turn_end={res.get('turn_end')} "
        f"tool={len(res.get('tool') or [])} finals={len(res.get('finals') or [])} "
        f"err={res.get('error') or res.get('fatal')}"
    )
    print("  heard:", repr(" ".join(res.get("finals") or [])[:200]))
    print("  said: ", repr((res.get("text") or "")[:200]))
