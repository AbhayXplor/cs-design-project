"""
WebSocket durability check for the conversational path.

Holds /ws/session open the way the browser does — continuous microphone frames,
periodic pings — for 20 seconds before any speech, then sends one real answer and
ends the check-in. Confirms:

- the socket is accepted and reports the agent mode;
- pings are answered while the session idles (the link is alive, not silent);
- no error frame and no unsolicited close;
- `end` produces a verdict frame that is a conversation verdict.

Run: python -m bench.ws_session_check
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
from pathlib import Path

import numpy as np
import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.live_speech_probe import continuous, load  # noqa: E402

URL = "ws://127.0.0.1:8817/ws/session"
BLOCK = 512  # 32 ms at 16 kHz, the browser worklet frame


def pcm_b64(x: np.ndarray) -> str:
    return base64.b64encode((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()).decode()


async def main() -> int:
    events: list[dict] = []
    failures: list[str] = []
    pongs = 0
    started = time.time()

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"{'PASS' if ok else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")
        if not ok:
            failures.append(name)

    silence = np.zeros(BLOCK, dtype=np.float32)
    speech = continuous(load(), seconds=5.0)
    speech = np.concatenate([speech, np.zeros(16000, dtype=np.float32)])  # let the tail close

    async with websockets.connect(URL, max_size=16 * 1024 * 1024, ping_interval=None) as ws:
        await ws.send(json.dumps({"type": "start", "driverId": "audit", "driverName": "Audit Driver",
                                  "calibrated": False, "baseline": None}))
        ready = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        check("socket accepted and agent mode reported", ready.get("type") == "ready"
              and ready.get("agent") in ("live", "text"), f"agent={ready.get('agent')}")

        async def reader() -> None:
            nonlocal pongs
            try:
                async for raw in ws:
                    evt = json.loads(raw)
                    if evt.get("type") == "pong":
                        pongs += 1
                    events.append(evt)
            except Exception:  # noqa: BLE001
                pass

        task = asyncio.create_task(reader())

        # 20 s of idle microphone + pings: the link must stay open.
        next_ping = time.time() + 1
        for _ in range(int(20 / (BLOCK / 16000))):
            await ws.send(json.dumps({"type": "audio", "pcm": pcm_b64(silence)}))
            if time.time() >= next_ping:
                await ws.send(json.dumps({"type": "ping", "t": time.time()}))
                next_ping += 5
            await asyncio.sleep(BLOCK / 16000)

        check("socket stayed open for 20 s of idle audio", ws.state.name == "OPEN",
              f"state={ws.state.name}")
        check("pings were answered while idle", pongs >= 3, f"{pongs} pongs")

        # Eight answers: the interview should close itself after the last one
        # rather than waiting for the renderer's grace timer.
        answer = np.concatenate([continuous(load(), seconds=7.0),
                                 np.zeros(int(16000 * 1.4), dtype=np.float32)])
        for turn in range(8):
            mark = len(events)
            for i in range(0, len(answer) - BLOCK, BLOCK):
                await ws.send(json.dumps({"type": "audio", "pcm": pcm_b64(answer[i:i + BLOCK])}))
                await asyncio.sleep(BLOCK / 16000)
            wait_until = time.time() + 20
            while time.time() < wait_until and \
                    sum(1 for e in events if e.get("type") == "turn") <= turn:
                await asyncio.sleep(0.2)
            # A person waits for the agent to finish its sentence before
            # answering again. Talking over it interrupts the model and makes
            # it restart its greeting, which is a test artefact, not behaviour.
            wait_until = time.time() + 25
            while time.time() < wait_until:
                if any(e.get("type") == "agent_turn_end" for e in events[mark:]):
                    break
                await asyncio.sleep(0.2)
            await asyncio.sleep(0.4)

        deadline = time.time() + 40
        while time.time() < deadline and not any(
                e.get("type") in ("ready_to_close", "verdict") for e in events):
            await asyncio.sleep(0.2)
        check("the interview closes itself after eight answers",
              any(e.get("type") == "ready_to_close" for e in events),
              f"turns={sum(1 for e in events if e.get('type') == 'turn')}")
        if ws.state.name == "OPEN":
            await ws.send(json.dumps({"type": "end"}))
        deadline = time.time() + 60
        while time.time() < deadline and not any(e.get("type") == "verdict" for e in events):
            await asyncio.sleep(0.2)
        try:
            await asyncio.wait_for(task, timeout=5)
        except asyncio.TimeoutError:
            task.cancel()

    verdict = next((e["verdict"] for e in events if e.get("type") in ("verdict", "ready_to_close")), None)
    errors = [e for e in events if e.get("type") == "error"]
    check("no error frame was sent", not errors, errors[0].get("message", "") if errors else "")
    check("the session ended with a verdict", verdict is not None)
    if verdict:
        check("the verdict is a conversation verdict",
              verdict.get("mode") == "conversation" and "conversation" in verdict,
              f"mode={verdict.get('mode')} status={verdict.get('status')}")
        audio_frames = sum(1 for e in events if e.get("type") == "agent_audio")
        if any(e.get("type") == "ready" and e.get("agent") == "live" for e in events):
            check("the agent actually voiced the conversation", audio_frames > 0,
                  f"audio_frames={audio_frames}")
        speech_sec = float(verdict.get("speechSeconds") or 0)
        if speech_sec >= 45:
            check("a conversation with 45 s or more is scored", verdict.get("status") == "assessed",
                  f"status={verdict.get('status')} score={verdict.get('score')}")
        else:
            check("speech below the gate is refused, not scored",
                  verdict.get("status") == "insufficient_evidence" and verdict.get("score") is None,
                  f"speech={speech_sec}s")
        reply_text = "".join(e.get("text", "") for e in events if e.get("type") == "agent_text")
        prompts = sum(1 for e in events if e.get("type") == "prompt")
        print(f"      prompts={prompts} reply={reply_text[:200]!r}")
        print(f"      turns={verdict.get('turnCount')} speech={speech_sec}s audio={audio_frames} "
              f"score={verdict.get('score')} tier={(verdict.get('tier') or {}).get('tier')} "
              f"lifetime={time.time() - started:.1f}s")
    print()
    if failures:
        print(f"{len(failures)} websocket check(s) failed: {', '.join(failures)}")
        return 1
    print("all websocket checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
