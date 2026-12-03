"""Run the sibling app's live bridge with the same speech, to compare transports."""

from __future__ import annotations

import base64
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "bench" / "fixtures" / "passage.wav"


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


def pcm_b64(piece: np.ndarray) -> str:
    return base64.b64encode((np.clip(piece, -1, 1) * 32767).astype("<i2").tobytes()).decode()


audio = load_16k(FIXTURE)
chunk = 1600
kinds: dict[str, int] = {}
texts: list[str] = []
emotions = 0

with connect("ws://127.0.0.1:3000/api/live?accent=en-US", open_timeout=20, close_timeout=5, max_size=32 * 1024 * 1024) as ws:
    ws.recv(timeout=25)  # status
    for i in range(0, audio.size, chunk):
        ws.send(json.dumps({"type": "audio", "audio": pcm_b64(audio[i : i + chunk])}))
        time.sleep(0.1)
    zeros = np.zeros(chunk, dtype=np.float32)
    deadline = time.time() + 30
    sent_silence = 0
    while time.time() < deadline:
        if sent_silence < 100:
            ws.send(json.dumps({"type": "audio", "audio": pcm_b64(zeros)}))
            sent_silence += 1
        try:
            msg = json.loads(ws.recv(timeout=2.0))
        except TimeoutError:
            continue
        t = msg.get("type", "?")
        kinds[t] = kinds.get(t, 0) + 1
        if t in ("user-text", "agent-text") and msg.get("text"):
            texts.append(f"{t}: {msg['text']}")
        if t == "emotion":
            emotions += 1
        if t in ("call-ended", "session-completed"):
            break

print("message kinds:", kinds)
print("emotions:", emotions)
for line in texts[:12]:
    print(" ", line[:180])
