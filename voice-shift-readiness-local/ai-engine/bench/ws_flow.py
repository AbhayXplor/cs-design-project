"""Drive a full structured assessment through the live engine over WebSocket.

This is the same transport the browser uses (`/ws/assess`), so it exercises the
recorder state machine, the task gate, per-task analysis, protocol completion and
final scoring against a *running* server rather than calling the functions
directly. Audio is synthesised with known properties.

Run:  .venv/Scripts/python bench/ws_flow.py            (engine must be on :8817)
      .venv/Scripts/python bench/ws_flow.py --partial  (only 3 tasks: decline)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bench.protocol_check import synth_pataka, synth_vowel  # noqa: E402

SR = 16000
HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "speech-synth.wav"


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        rate = w.getframerate()
        chans = w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if chans > 1:
        x = x.reshape(-1, chans).mean(axis=1)
    if rate != SR:
        n = int(round(len(x) * SR / rate))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def take_for(task_id: str) -> np.ndarray:
    if task_id.startswith("vowel"):
        return synth_vowel(duration=5.0, f0=118.0, jitter=0.004, seed=3)
    if task_id == "pataka":
        return synth_pataka(duration=4.0, rate=4.6)
    return read_wav(FIXTURE)


def frames(x: np.ndarray, ms: int = 20):
    step = int(SR * ms / 1000)
    for i in range(0, len(x) - step + 1, step):
        yield (x[i : i + step] * 32768.0).astype("<i2").tobytes()


async def run(partial: bool) -> dict:
    import base64

    import websockets

    uri = "ws://127.0.0.1:8817/ws/assess"
    verdict: dict | None = None
    async with websockets.connect(uri, max_size=16 * 1024 * 1024) as ws:

        async def recv_until(want: set[str], timeout: float = 60.0) -> dict:
            end = asyncio.get_running_loop().time() + timeout
            while True:
                left = end - asyncio.get_running_loop().time()
                if left <= 0:
                    raise TimeoutError(f"waiting for {want}")
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=left))
                if msg.get("type") in want:
                    return msg
                if msg.get("type") == "error":
                    raise RuntimeError(msg.get("message"))

        await ws.send(json.dumps({
            "type": "start", "driverId": "bench", "driverName": "Bench Driver",
            "calibrated": False, "baseline": None,
        }))
        ready = await recv_until({"ready"})
        protocol = ready["protocol"]
        print(f"  protocol: {len(protocol)} tasks · min speech {ready['session']['minSpeechSec']} s")

        order = [t["id"] for t in protocol]
        if partial:
            order = order[:3]

        results = []
        for task_id in order:
            await ws.send(json.dumps({"type": "task_begin", "taskId": task_id}))
            armed = await recv_until({"task_armed"})
            audio = take_for(task_id)
            for f in frames(audio):
                await ws.send(json.dumps({"type": "audio", "pcm": base64.b64encode(f).decode()}))
            await ws.send(json.dumps({"type": "task_end"}))
            res = await recv_until({"task_result"}, timeout=120)
            results.append(res)
            print(
                f"  {task_id:<8} accepted={str(res['accepted']):<5} "
                f"speech={res['speechSec']:>5.1f}s quality={res['quality']:.2f} "
                f"tier={res['profile']['timings']['totalMs']}ms reasons={res['reasons']}"
            )

        await ws.send(json.dumps({"type": "finish"}))
        while verdict is None:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=120))
            if msg.get("type") == "verdict":
                verdict = msg["verdict"]
            elif msg.get("type") == "error":
                raise RuntimeError(msg.get("message"))

    return {"protocol": protocol, "results": results, "verdict": verdict}


def summarise(out: dict) -> None:
    v = out["verdict"]
    print("\n  verdict")
    print(f"    status      {v['status']}")
    print(f"    score       {v['score']}  tier={v['tier']['label']}  confidence={v['confidence']:.2f}"
          f" ({v.get('confidenceKind')})")
    u = v.get("uncertainty") or {}
    print(f"    interval    {u.get('low')} - {u.get('high')}  ({u.get('method')})")
    print(f"    tasks       {v.get('taskCount')} of {v.get('protocol', {}).get('total')}")
    print(f"    dimensions  {[(d['key'], None if d['score'] is None else round(d['score'])) for d in v['dimensions']]}")
    rep = v.get("repeat") or {}
    print(f"    repeat      {rep.get('status')} index={rep.get('index')} exceeded={rep.get('exceeded')}/{rep.get('of')}")
    lb = v.get("lombard") or {}
    print(f"    lombard     applied={lb.get('applied')} floor={lb.get('noiseFloorDb')} src={lb.get('source')}")
    print(f"    findings    {len(v.get('findings') or [])}")
    for f in (v.get("findings") or [])[:6]:
        print(f"      [{f['kind']}] {f['text']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--partial", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    out = asyncio.run(run(args.partial))
    summarise(out)
    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out["verdict"], indent=1), encoding="utf-8")
        print(f"\n  wrote {p}")

    v = out["verdict"]
    ok = True
    if args.partial:
        ok = v["status"] == "insufficient_evidence" and v["score"] is None
        print(f"\n  {'PASS' if ok else 'FAIL'} — partial protocol must decline to score")
    else:
        ok = (
            v["status"] == "assessed"
            and isinstance(v["score"], (int, float))
            # The protocol's own length, so adding or retiring a task cannot
            # silently invalidate this check.
            and v.get("taskCount") == (v.get("protocol") or {}).get("total")
            and (v.get("repeat") or {}).get("status") != "unavailable"
            and v.get("lombard") is not None
            and bool(v.get("findings"))
        )
        print(f"\n  {'PASS' if ok else 'FAIL'} — completed protocol must produce a scored verdict")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
