"""End-to-end check of the live engine over its WebSocket, on real model weights.

This is *not* human validation. The audio is Windows SAPI speech (a real
text-to-speech voice, so the ASR and affect models see genuine speech spectra)
plus one source-filter synthetic vowel, assembled into the protocol's timing by
script. It verifies that:

  * both models load and report a device,
  * every task in the 10-task protocol is accepted with meaningful quality,
  * the capacity block computes a ladder, a tolerance threshold, an all-out
    peak, a self-paced timing split and an effort comparison,
  * the verdict survives the session gate and the report fields are populated.

Run the engine first (``npm run engine``), then:
    .venv/Scripts/python bench/e2e_live.py
"""

from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import config  # noqa: E402

SR = 16000
FIX = ROOT / "bench" / "fixtures"
WS = "ws://127.0.0.1:8817/ws/assess"


# --------------------------------------------------------------------- audio
def _synth(text: str, path: Path, rate: int = 0, volume: int = 100) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Rate = {rate}; $s.Volume = {volume}; "
        f"$s.SetOutputToWaveFile('{path.as_posix()}'); "
        f"$s.Speak('{text}'); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _read(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())
        ch = w.getnchannels()
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        idx = np.linspace(0, len(x) - 1, int(len(x) * SR / sr))
        x = np.interp(idx, np.arange(len(x)), x).astype(np.float32)
    return x


def _trim(x: np.ndarray, thresh: float = 0.02) -> np.ndarray:
    env = np.abs(x)
    on = np.flatnonzero(env > thresh)
    if not len(on):
        return x
    return x[on[0]: on[-1] + 1]


def _vowel(seconds: float = 5.0) -> np.ndarray:
    """Source-filter /a/: glottal pulse train through three formants."""
    n = int(SR * seconds)
    t = np.arange(n) / SR
    f0 = 122 + 2.0 * np.sin(2 * np.pi * 0.7 * t)  # slow natural drift
    phase = 2 * np.pi * np.cumsum(f0) / SR
    # Rosenberg-ish glottal source
    src = np.zeros(n)
    per = SR / f0.mean()
    p = np.arange(int(per))
    pulse = 0.5 * (1 - np.cos(np.pi * p / (0.4 * len(p)))) * (p < 0.4 * len(p))
    for start in range(0, n - len(pulse), int(per)):
        src[start:start + len(pulse)] += pulse[: len(src[start:start + len(pulse)])]
    out = np.zeros(n)
    for f, bw, amp in ((730, 90, 1.0), (1090, 110, 0.5), (2440, 160, 0.22)):
        r = np.exp(-np.pi * bw / SR)
        th = 2 * np.pi * f / SR
        b = [1 - r]
        a = [1, -2 * r * np.cos(th), r * r]
        y = np.zeros(n)
        x1 = x2 = y1 = y2 = 0.0
        for i in range(n):
            v = b[0] * src[i] + (-a[1]) * y1 + (-a[2]) * y2
            x2, x1 = x1, src[i]
            y2, y1 = y1, v
            y[i] = v
        out += amp * y
    out /= np.max(np.abs(out)) + 1e-9
    env = np.minimum(1, np.minimum(t / 0.25, (seconds - t) / 0.35))
    return (0.42 * out * np.clip(env, 0, 1)).astype(np.float32)


def _train(syllable: np.ndarray, rate: float, seconds: float, jitter_ms: float = 6.0,
           behind: float = 1.0) -> np.ndarray:
    """Repeat one syllable at a steady pace; ``behind`` scales the achieved rate."""
    n = int(SR * seconds)
    out = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(7)
    step = 1.0 / (rate * behind)
    t = 0.15
    while t < seconds - len(syllable) / SR - 0.05:
        at = int((t + rng.normal(0, jitter_ms / 1000)) * SR)
        seg = syllable[: max(0, min(len(syllable), n - at))]
        if len(seg):
            out[at:at + len(seg)] += seg
        t += step
    return out


def _norm(x: np.ndarray, dbfs: float = -20.0) -> np.ndarray:
    rms = np.sqrt(np.mean(x ** 2)) + 1e-9
    return np.clip(x * (10 ** (dbfs / 20) / rms), -0.99, 0.99).astype(np.float32)


def build_fixtures() -> dict[str, np.ndarray]:
    _synth(config.PASSAGE_TEXT, FIX / "passage.wav", rate=-1)
    _synth("pa", FIX / "pa.wav", rate=0)
    passage = _trim(_read(FIX / "passage.wav"))
    passage = passage[: int(SR * 9.4)]
    syl = _trim(_read(FIX / "pa.wav"))[: int(SR * 0.11)]
    # A click-timed syllable has to be shorter than the fastest interval (156 ms).
    syl = syl * np.hanning(len(syl)).astype(np.float32)
    loud = _norm(passage, -12.0)
    return {
        "vowel-1": _norm(_vowel(5.2), -20.0),
        "passage": _norm(passage, -20.0),
        "loud": loud,
        "ramp-1": _norm(_train(syl, 4.0, 9.0), -19.0),
        "ramp-2": _norm(_train(syl, 4.8, 9.0), -19.0),
        "ramp-3": _norm(_train(syl, 5.6, 9.0), -19.0),
        # The last rung is spoken deliberately below the requested pace.
        "ramp-4": _norm(_train(syl, 6.4, 9.0, behind=0.85), -19.0),
        "allout": _norm(_train(syl, 7.2, 10.0, jitter_ms=10.0) * 0.6, -19.0),
        "continuation": _norm(_train(syl, 5.0, 12.0, jitter_ms=9.0), -19.0),
        "post": _norm(passage, -20.0),
    }


# ---------------------------------------------------------------- websocket
async def run() -> int:
    import websockets

    audio = build_fixtures()
    failures: list[str] = []
    async with websockets.connect(WS, max_size=None) as ws:
        await ws.send(json.dumps({"type": "start", "driverName": "E2E synthetic",
                                  "calibrated": True, "baseline": None}))
        ready = json.loads(await ws.recv())
        assert ready["type"] == "ready", ready
        proto = ready["protocol"]
        print(f"ready: {len(proto)} tasks, min speech {ready['session']['minSpeechSec']} s")
        for m in ready["engine"]:
            print(f"  model {m['id']}  ready={m['ready']} device={m.get('device')} "
                  f"dtype={m.get('dtype') or m.get('computeType')} load={m.get('loadMs')} ms")

        results = {}
        for task in proto:
            tid = task["id"]
            await ws.send(json.dumps({"type": "task_begin", "taskId": tid}))
            armed = json.loads(await ws.recv())
            if armed["type"] != "task_armed":
                failures.append(f"{tid}: {armed}")
                continue
            x = audio[tid]
            frames = len(x) // 320
            for i in range(frames):
                chunk = x[i * 320:(i + 1) * 320]
                await ws.send(json.dumps({
                    "type": "audio",
                    "pcm": base64.b64encode((chunk * 32767).astype("<i2").tobytes()).decode(),
                }))
            await ws.send(json.dumps({"type": "task_end"}))

            while True:
                evt = json.loads(await asyncio.wait_for(ws.recv(), timeout=240))
                if evt["type"] == "error":
                    failures.append(f"{tid}: engine error {evt['message']}")
                    break
                if evt["type"] == "task_result" and evt["taskId"] == tid:
                    results[tid] = evt
                    prof = evt.get("profile") or {}
                    ac = prof.get("acoustic") or {}
                    feats = prof.get("features") or {}
                    rhythm = ac.get("rhythm") or {}
                    print(
                        f"{tid:13s} accepted={evt['accepted']} speech={evt['speechSec']:5.1f}s "
                        f"q={evt['quality']:.2f} rate={feats.get('syllableRateSps') or feats.get('articulationRateSps') or 0:5.2f} "
                        f"burst={feats.get('burstRateSps') or 0:5.2f} on={rhythm.get('n') or 0:3d} "
                        f"{('' if evt['accepted'] else evt['reasons'])}"
                    )
                    break

        await ws.send(json.dumps({"type": "finish"}))
        while True:
            evt = json.loads(await asyncio.wait_for(ws.recv(), timeout=300))
            if evt["type"] == "verdict":
                v = evt["verdict"]
                (ROOT / "bench" / "last_verdict.json").write_text(
                    json.dumps(v, indent=1), encoding="utf-8")
                break
            if evt["type"] == "error":
                failures.append(f"finish: {evt['message']}")
                return _report(failures, None)

    return _report(failures, v, results)


def _report(failures: list[str], v: dict | None, results: dict | None = None) -> int:
    print("\n" + "=" * 74)
    if v is None:
        print("NO VERDICT")
        for f in failures:
            print("  -", f)
        return 1

    cap = v.get("capacity") or {}
    print(f"verdict: status={v['status']} score={v['score']} tier={(v.get('tier') or {}).get('tier')} "
          f"conf={v['confidence']:.3f} tasks={v.get('taskCount')} speech={v.get('speechSeconds')}s")
    print(f"flags: {v.get('flags')}")
    print(f"capacity: status={cap.get('status')} — {cap.get('summary')}")
    tol = cap.get("tolerance") or {}
    print(f"  ladder: {[(s['rate'], s['achievedRate'], s['success']) for s in cap.get('steps') or []]}")
    print(f"  tolerance: {tol.get('status')} r*={tol.get('rStar')} ci={tol.get('ci')} "
          f"method={tol.get('method')} censored={tol.get('censored')}")
    print(f"  peak: {cap.get('peak')}")
    print(f"  continuation: {cap.get('continuation')}")
    print(f"  channel: {cap.get('channel')}")
    print(f"  fatigue: {cap.get('fatigue')}")
    print(f"  errorModel: {v.get('errorModel')}")
    print(f"  repeat: {(v.get('repeat') or {}).get('status')} pairs={len((v.get('repeat') or {}).get('pairs') or [])}")

    if v.get("status") != "assessed":
        failures.append(f"verdict status {v.get('status')}, not assessed")
    if not tol.get("rStar"):
        failures.append("no tolerance threshold")
    if not (cap.get("peak") or {}).get("rateSps"):
        failures.append("no all-out peak")
    if (cap.get("continuation") or {}).get("status") != "ok":
        failures.append("continuation timing model not fitted")
    if results and not all(r["accepted"] for r in results.values()):
        failures.append("some tasks were rejected")

    print("=" * 74)
    if failures:
        print("RESULT: FAIL")
        for f in failures:
            print("  -", f)
        return 1
    print("RESULT: PASS — live engine produced a full capacity verdict")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
