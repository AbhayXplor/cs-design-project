"""End-to-end check of the conversational path over /ws/session.

Streams a real utterance the way the browser does, keeps the microphone open
with silence (so a live session can close the turn), and reports what the agent
sent back: spoken audio frames, its transcript, the scripted fallback prompt, and
the per-turn score. Then ends the check-in and prints the verdict.
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np
import websockets

ROOT = Path(__file__).resolve().parents[1]
URL = "ws://127.0.0.1:8817/ws/session"
WAV = ROOT / "data" / "driver_sample.wav"


def load_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        n = int(round(len(x) * 16000 / sr))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def pcm_b64(x: np.ndarray) -> str:
    return base64.b64encode((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()).decode()


async def main() -> int:
    audio = load_16k(WAV)
    block = 512  # 32 ms, the browser worklet's frame
    events: list[dict] = []

    async with websockets.connect(URL, max_size=16 * 1024 * 1024) as ws:
        await ws.send(json.dumps({
            "type": "start",
            "driverId": "demo-1",
            "driverName": "Captain",
            "calibrated": False,
            "baseline": None,
        }))
        ready = json.loads(await ws.recv())
        print("ready:", {k: ready.get(k) for k in ("agent", "driver")})

        async def reader() -> None:
            try:
                async for raw in ws:
                    events.append(json.loads(raw))
            except Exception:  # noqa: BLE001
                pass

        task = asyncio.create_task(reader())

        for i in range(0, len(audio) - block, block):
            await ws.send(json.dumps({"type": "audio", "pcm": pcm_b64(audio[i : i + block])}))
            await asyncio.sleep(block / 16000.0)

        silence = np.zeros(block, dtype=np.float32)
        deadline = time.time() + 25
        sent = 0
        while time.time() < deadline:
            await ws.send(json.dumps({"type": "audio", "pcm": pcm_b64(silence)}))
            sent += 1
            await asyncio.sleep(0.032)
            if any(e.get("type") in ("turn", "prompt", "agent_audio") for e in events) and sent > 120:
                break

        await asyncio.sleep(2)
        await ws.send(json.dumps({"type": "end"}))
        try:
            await asyncio.wait_for(asyncio.wait_for(task, timeout=45), timeout=45)
        except asyncio.TimeoutError:
            task.cancel()

    kinds: dict[str, int] = {}
    for e in events:
        kinds[e.get("type", "?")] = kinds.get(e.get("type", "?"), 0) + 1
    audio_frames = sum(1 for e in events if e.get("type") == "agent_audio")
    said = "".join(e.get("text", "") for e in events if e.get("type") == "agent_text").strip()
    prompts = [e["prompt"]["text"] for e in events if e.get("type") == "prompt"]
    turns = [e for e in events if e.get("type") == "turn"]
    verdict = next((e["verdict"] for e in events if e.get("type") == "verdict"), None)

    print("event kinds:", kinds)
    print("agent_audio frames:", audio_frames)
    print("agent_text:", repr(said[:200]))
    print("fallback prompts:", len(prompts), repr((prompts[0] if prompts else "")[:120]))
    print("turns:", len(turns))
    if turns:
        p = turns[0]["profile"]
        print("turn1 speechSec:", round(p.get("speechSec", 0), 2),
              "| heard:", repr((p.get("transcript") or {}).get("text", "")[:120]))
        print("turn1 partial:", turns[0]["partial"].get("score"), turns[0]["partial"].get("tier", {}).get("label"))
    if verdict:
        print("verdict:", verdict.get("score"), verdict.get("tier", {}).get("label"),
              "| dims:", len(verdict.get("dimensions") or []),
              "| turns:", verdict.get("turnCount") or verdict.get("turns"))
    return 0 if turns else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
