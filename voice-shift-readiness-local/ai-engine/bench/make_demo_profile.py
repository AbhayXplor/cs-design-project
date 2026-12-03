"""
Build the built-in demo profile.

The demo driver is not hand-written JSON: it is what this engine actually said
about a synthetic speaker across nine sessions, so every block in the report is
produced by the same code path a real check-in uses. The audio is parametric
(no human recording), which is stated on the profile itself.

Run from ai-engine/:  .venv/Scripts/python bench/make_demo_profile.py
Writes:               ../src/lib/demo-sessions.ts
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.protocol_check import (  # noqa: E402
    SR,
    build_tasks,
    load_fixture,
    synth_pataka,
    synth_vowel,
    time_stretch,
)
from engine import assessment, baseline, protocol  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "src" / "lib" / "demo-sessions.ts"
DRIVER = "drv-demo"
DAYS = 18


def paced_run(rate: float, tolerance: float, seed: int, seconds: float = 9.0) -> np.ndarray:
    """Bursts on the click grid, at a pace the chosen tolerance can hold."""
    spec = protocol.click_spec({"clicks": {"rate": rate, "count_in": 4}, "fixed_s": seconds})
    rng = np.random.default_rng(seed)
    x = np.zeros(int(seconds * SR), dtype=np.float32)
    times = spec["firstSec"] + np.arange(spec["count"]) * spec["intervalSec"]
    miss = 0 if rate <= tolerance - 0.5 else (5 if rate <= tolerance else 2)
    jitter = 0.010 + 0.004 * max(0.0, rate - 4.0)
    for k, t in enumerate(times):
        if miss and k % miss == 0:
            continue
        start = int((t + float(rng.normal(0, jitter))) * SR)
        n = int(0.05 * SR)
        if start < 0 or start + n >= len(x):
            continue
        env = np.exp(-np.linspace(0, 6, n))
        seg = (rng.normal(0, 1, n) * env).astype(np.float32)
        seg *= 10 ** (-24 / 20.0) / max(1e-9, float(np.sqrt(np.mean(seg ** 2))))
        x[start:start + n] += seg
    x += rng.normal(0, 0.0022, len(x)).astype(np.float32)
    return x


def session_audio(index: int, passage: np.ndarray) -> dict:
    """Nine sessions with believable day-to-day variation, no randomness."""
    f0 = [118, 117, 119, 116, 118, 121, 114, 112, 118][index]
    jitter = [0.004, 0.004, 0.005, 0.004, 0.004, 0.004, 0.008, 0.010, 0.004][index]
    rate = [4.4, 4.6, 4.6, 4.5, 4.7, 4.8, 4.3, 3.9, 4.5][index]
    stretch = [1.00, 0.99, 1.01, 1.00, 0.98, 0.99, 1.04, 1.07, 1.00][index]
    room = [None, None, -50.0, None, -46.0, None, None, None, None][index]
    tolerance = [5.5, 5.6, 5.5, 5.6, 5.7, 5.8, 5.2, 4.6, 5.4][index]
    return {
        "vowel": synth_vowel(duration=5.0, f0=float(f0), jitter=float(jitter), seed=index),
        "pataka": synth_pataka(duration=9.0, rate=float(rate), seed=10 + index),
        "passage": time_stretch(passage, float(stretch)),
        "ramps": [paced_run(rate_sps, float(tolerance), 40 + index * 4 + j)
                  for j, rate_sps in enumerate((4.0, 4.8, 5.6, 6.4))],
        "room": room,
    }


def main() -> int:
    passage = load_fixture()
    payload: list[dict] = []
    sessions: list[dict] = []
    now = int(__import__("time").time() * 1000)

    for i in range(9):
        spec = session_audio(i, passage)
        post = time_stretch(spec["passage"], 1.004)  # same sentence, minutes later
        tasks = build_tasks(spec["vowel"], spec["pataka"], spec["passage"], post,
                            loud=spec["passage"] * 1.9, room_db=spec["room"],
                            ramps=spec["ramps"])
        bl = baseline.build_baseline(payload) if payload else None
        verdict = assessment.assess_session(tasks, {}, bl)
        if verdict["status"] != "assessed":
            print(f"  session {i}: {verdict['status']} — {verdict['insufficient']}")
            continue
        if i == 8:
            # The most recent one is today, so the console opens on a verdict.
            at = now - 90 * 60 * 1000
        else:
            at = now - (DAYS - i * 2) * 24 * 3600 * 1000
            at -= at % (24 * 3600 * 1000)
            at += 6 * 3600 * 1000 + 40 * 60 * 1000
        record = {
            "id": f"demo-{i + 1:02d}",
            "driverId": DRIVER,
            "at": int(at),
            "excluded": False,
            "score": verdict["score"],
            "tier": (verdict.get("tier") or {}).get("tier", "none"),
            "confidence": verdict["confidence"],
            "coverage": verdict["coverage"],
            "quality": verdict["quality"],
            "durationSec": round(float(verdict.get("speechSeconds") or 0)),
            "turns": int(verdict.get("taskCount") or 0),
            "features": verdict.get("features") or {},
            "verdict": verdict,
            "transcript": [],
            "replicateSem": (verdict.get("errorModel") or {}).get("sem") or None,
            "demo": True,
        }
        sessions.append(record)
        payload.append({"excluded": False, "quality": record["quality"],
                        "features": record["features"],
                        "replicateSem": record["replicateSem"]})
        cap = verdict.get("capacity") or {}
        tol = cap.get("tolerance") or {}
        print(f"  session {i + 1}: score {verdict['score']}  r* {tol.get('rStar')}  "
              f"repeat {(verdict.get('repeat') or {}).get('status')}  "
              f"err {(verdict.get('errorModel') or {}).get('status')}")

    body = json.dumps(sessions, separators=(",", ":"))
    OUT.write_text(
        "/* Generated by ai-engine/bench/make_demo_profile.py — do not edit by hand.\n"
        " * Synthetic speaker, real engine output: nine sessions, assessed in order so\n"
        " * each one is compared with the baseline that existed at the time. */\n"
        "import type { StoredSession } from \"../types\";\n\n"
        f"export const DEMO_SESSIONS = {body} as unknown as StoredSession[];\n",
        encoding="utf-8",
    )
    print(f"\nwrote {OUT.name}: {len(sessions)} sessions, {len(body) / 1024:.0f} KB")
    return 0 if sessions else 1


if __name__ == "__main__":
    raise SystemExit(main())
