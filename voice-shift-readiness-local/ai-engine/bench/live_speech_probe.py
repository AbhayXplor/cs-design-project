"""
Live conversation probe: does the agent answer a *real-length* answer?

The /ws/session bench streams the bundled sample as-is, and most of that file is
silence, so the engine closes a turn after ~0.6 s of speech. A conversational
agent that is told to wait for a full thought will legitimately stay quiet after
half a second, which makes the bench look broken. This probe removes the
silence, levels the clip to roughly -18 dBFS and tiles it to five seconds, then
reports exactly what the session sends back.

Run: python -m bench.live_speech_probe
"""

from __future__ import annotations

import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.providers import ROUTER  # noqa: E402

SR = 16000
WAV = Path(__file__).resolve().parents[1] / "data" / "driver_sample.wav"


def load() -> np.ndarray:
    with wave.open(str(WAV), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        n = int(round(len(x) * SR / sr))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def continuous(x: np.ndarray, seconds: float = 5.0) -> np.ndarray:
    """Drop near-silence, level the clip, tile it to the requested duration."""
    win = int(0.05 * SR)
    frames = x[: len(x) // win * win].reshape(-1, win)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    keep = db > (np.percentile(db, 90) - 30)
    voiced = frames[keep].reshape(-1)
    if voiced.size < SR:
        voiced = x
    voiced = voiced / max(1e-6, float(np.percentile(np.abs(voiced), 98))) * 0.12
    reps = int(np.ceil(seconds * SR / voiced.size))
    return np.tile(voiced, reps)[: int(seconds * SR)].astype(np.float32)


def main() -> int:
    x = continuous(load())
    print(f"input: {len(x) / SR:.1f} s, peak {np.abs(x).max():.2f}")

    live = ROUTER.open_live({"task": None, "taskKind": "dialogue", "mode": "conversation"})
    if live is None:
        print("RESULT FAIL — no live session opened (provider or quota)")
        return 1
    print(f"opened: speaks={getattr(live, 'speaks', None)}")

    chunk = int(0.1 * SR)
    for i in range(0, len(x), chunk):
        live.push(x[i:i + chunk])
        time.sleep(0.1)
    live.close_utterance()

    deadline = time.time() + 30
    audio_frames = 0
    text = ""
    while time.time() < deadline:
        for evt in live.spoken():
            if evt.get("kind") == "audio":
                audio_frames += 1
            elif evt.get("kind") == "text":
                text += evt.get("text") or ""
        if audio_frames and not getattr(live, "agent_speaking", False):
            break
        time.sleep(0.05)

    try:
        live.cancel()
    except Exception:  # noqa: BLE001
        pass

    print(f"agent_audio frames={audio_frames} text={text[:160]!r}")
    ok = audio_frames > 0
    print("RESULT PASS" if ok else "RESULT FAIL — session accepted the audio but produced no reply")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
