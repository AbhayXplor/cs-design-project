"""
End-to-end streaming test against a running engine.

Streams three short utterances from the fixture into /ws/session as 32 ms PCM
frames, exactly as the browser does, and prints every event the engine emits.

    .venv/Scripts/python bench/ws_client.py
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import wave
from pathlib import Path

import numpy as np
import websockets

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FIXTURE = ROOT / "bench" / "fixtures" / "speech-synth.wav"
URL = "ws://127.0.0.1:8817/ws/session"


def pcm16(x: np.ndarray) -> bytes:
    return (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def frames(x: np.ndarray, block: int = 512):
    for i in range(0, len(x) - block + 1, block):
        yield x[i: i + block]


def load() -> np.ndarray:
    with wave.open(str(FIXTURE), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        from scipy.signal import resample as fft_resample

        x = fft_resample(x.astype(np.float64), int(round(len(x) * 16000 / sr))).astype(np.float32)
    return x


async def main() -> None:
    audio = load()
    # three utterances from different parts of the clip
    chunks = [
        audio[int(0.4 * 16000): int(5.2 * 16000)],
        audio[int(6.2 * 16000): int(11.0 * 16000)],
        audio[int(12.0 * 16000): int(16.6 * 16000)],
    ]
    silence = np.zeros(16000 // 2, dtype=np.float32)

    turn_done = asyncio.Event()
    state = {"turns": 0, "verdict": None, "events": []}

    async with websockets.connect(URL, max_size=8 * 1024 * 1024) as ws:

        async def pump_silence(seconds: float = 1.4) -> None:
            for chunk in frames(np.zeros(int(16000 * seconds), dtype=np.float32)):
                await ws.send(json.dumps({"type": "audio", "pcm": base64.b64encode(pcm16(chunk)).decode()}))
                await asyncio.sleep(0.032)

        async def speak(x: np.ndarray) -> None:
            for chunk in frames(x):
                await ws.send(json.dumps({"type": "audio", "pcm": base64.b64encode(pcm16(chunk)).decode()}))
                await asyncio.sleep(0.032)

        await ws.send(json.dumps({
            "type": "start",
            "driverId": "drv-test",
            "driverName": "Test Driver",
            "calibrated": False,
            "baseline": None,
        }))

        async def reader() -> None:
            async for raw in ws:
                evt = json.loads(raw)
                kind = evt.get("type")
                state["events"].append(kind)
                if kind == "ready":
                    print(f"READY  prompt: {evt['prompt']['text'][:70]}…")
                elif kind == "prompt":
                    print(f"PROMPT {evt['prompt']['stage']:14s} {evt['prompt']['text'][:66]}…")
                elif kind == "speech_start":
                    print("  speech onset")
                elif kind == "analysing":
                    print("  analysing…")
                elif kind == "turn":
                    p, a = evt["profile"], evt["assessment"]
                    print(f"TURN {evt['turnIndex']}  {p['durationSec']:.1f}s  "
                          f"speech {p['speechSec']:.1f}s  snr {p['acoustic']['quality']['snrDb']:.0f}dB  "
                          f"f0 {p['acoustic']['f0']['f0Median']:.0f}Hz  "
                          f"A/V {p['affect']['arousal']:+.2f}/{p['affect']['valence']:+.2f}  "
                          f"{p['timings']['totalMs']:.0f}ms")
                    print(f"      heard: {p['transcript']['text'][:90] if p['transcript'] else '(none)'}")
                    print(f"      congruence {a['congruence']['status']}  partial {evt['partial']['score']}")
                    state["turns"] += 1
                    turn_done.set()
                elif kind == "ready_to_close":
                    print("READY TO CLOSE")
                    state["verdict"] = evt["verdict"]
                elif kind == "verdict":
                    state["verdict"] = evt["verdict"]
                elif kind == "error":
                    print("ERROR", evt["message"])

        task = asyncio.create_task(reader())
        await asyncio.sleep(0.4)

        for i, chunk in enumerate(chunks, start=1):
            turn_done.clear()
            print(f"--- utterance {i} ({len(chunk) / 16000:.1f}s)")
            await ws.send(json.dumps({"type": "agent_done"}))
            await speak(chunk)
            await pump_silence(1.3)
            try:
                await asyncio.wait_for(turn_done.wait(), timeout=25)
            except asyncio.TimeoutError:
                print("  !! no turn event within 25s")
                break
            if state.get("verdict"):
                break

        if not state.get("verdict"):
            await ws.send(json.dumps({"type": "end"}))
            try:
                await asyncio.wait_for(turn_done.wait(), timeout=3)
            except asyncio.TimeoutError:
                pass
            await asyncio.sleep(1.0)

        task.cancel()

    v = state.get("verdict")
    print("\n=== verdict ===")
    if not v:
        print("none received")
        return
    print(f"status     {v['status']}")
    print(f"score      {v['score']}  tier {v['tier']['tier']} ({v['tier']['label']})")
    print(f"confidence {v['confidence']}  coverage {v['coverage']}  quality {v['quality']}")
    print(f"turns      {v['turns']}  speech {v['speechSeconds']}s  basis {v['baselineBasis']}")
    print(f"flags      {v['flags']}")
    print(f"insufficient {v['insufficient']}")
    for d in v["dimensions"]:
        print(f"  {d['label']:20s} {d['score']}")
    print("farewell:  ", v.get("farewell"))


if __name__ == "__main__":
    asyncio.run(main())
