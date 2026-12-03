"""
Correctness checks for the capacity model.

Each check has a known answer because the signal is generated with one: bursts
placed at a known rate, a known timing offset, a known clock/motor variance
split. If the estimator cannot recover a number it was handed, no amount of
real-audio testing will rescue it.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python bench/capacity_check.py

Synthetic audio only. This validates the implementation, not the physiology.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import capacity, config  # noqa: E402

SR = 16_000
CHECKS: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


# --------------------------------------------------------------------- helpers
def bursts(rate: float, seconds: float, offset: float = 0.0, jitter: float = 0.0,
           rng: np.random.Generator | None = None, amp: float = 0.5) -> np.ndarray:
    """Synthetic /pataka/: short noise bursts at 1/rate spacing."""
    rng = rng or np.random.default_rng(0)
    n = int(seconds * SR)
    x = np.zeros(n, dtype=np.float64)
    t = offset
    burst_len = int(0.028 * SR)
    while t < seconds - 0.05:
        i = int(t * SR)
        env = np.exp(-np.linspace(0, 6, burst_len))
        seg = rng.normal(0, 1, burst_len) * env * amp
        j = min(n, i + burst_len)
        x[i:j] += seg[: j - i]
        t += 1.0 / rate + (float(rng.normal(0, jitter)) if jitter > 0 else 0.0)
    # a little room noise so the onset detector has a floor to work against
    x += rng.normal(0, 0.004, n)
    return x.astype(np.float32)


# ------------------------------------------------------------------ 1. onsets
truth = 5.6
x = bursts(truth, 9.0, offset=1.2)
det = capacity.onset_times(x, SR)
iv = capacity._interval_stats(det["onsets"])
rate = float(iv.get("rate") or 0.0)
record("onset rate recovered", abs(rate - truth) / truth < 0.03,
       f"true {truth:.2f}, measured {rate:.2f} syl/s, {len(det['onsets'])} onsets")

# --------------------------------------------------------------- 2. synchrony
offset = 1.0
x = bursts(4.8, 9.0, offset=offset, jitter=0.004)
det = capacity.onset_times(x, SR)
clicks = offset + np.arange(int((9.0 - offset) * 4.8)) / 4.8
sync = capacity.synchrony(det["onsets"], clicks)
record("synchrony offset and spread",
       sync["meanAsynchronyMs"] is not None and abs(sync["meanAsynchronyMs"]) < 25
       and (sync["sdAsynchronyMs"] or 999) < 45,
       f"mean {sync['meanAsynchronyMs']} ms, SD {sync['sdAsynchronyMs']} ms, "
       f"matched {sync['matched']}")

# a driver who drifts late by 8 ms/s must be detected as falling behind
late = det["onsets"] + 0.008 * det["onsets"]
sync_late = capacity.synchrony(late, clicks)
record("drift detected", (sync_late["driftMsPerS"] or 0) > 5,
       f"drift {sync_late['driftMsPerS']} ms/s")

# ------------------------------------------------------------- 3. tolerance
steps = [
    {"rate": 4.0, "success": True, "syllables": 36, "achievedRate": 4.0},
    {"rate": 4.8, "success": True, "syllables": 43, "achievedRate": 4.75},
    {"rate": 5.6, "success": False, "syllables": 40, "achievedRate": 5.2},
    {"rate": 6.4, "success": False, "syllables": 38, "achievedRate": 5.4},
]
tol = capacity.tolerance(steps)
ok = tol["rStar"] is not None and 4.8 < float(tol["rStar"]) < 5.6
record("tolerance curve between the held and failed steps", ok,
       f"r* {tol['rStar']} ({tol.get('method')}), CI {tol.get('ci')}, status {tol['status']}")

cens = capacity.tolerance([{**s, "success": True} for s in steps])
record("all-held ladder is censored high",
       cens["status"] == "censored" and cens["censored"] == "high" and float(cens["rStar"]) > 6.4,
       f"r* {cens['rStar']} (censored {cens['censored']})")

none = capacity.tolerance([{**s, "success": False} for s in steps])
record("no-step-held ladder is censored low",
       none["status"] == "censored" and none["censored"] == "low",
       f"r* {none['rStar']} (censored {none['censored']})")

# ------------------------------------------------- 4. Wing-Kristofferson
rng = np.random.default_rng(3)
sigma_t, sigma_m = 0.020, 0.008          # 20 ms clock, 8 ms motor
clock = rng.normal(0, sigma_t, 400)
motor = rng.normal(0, sigma_m, 400)
intervals = clock[1:] + motor[1:] - motor[:-1] + 0.18
wk = capacity.wing_kristofferson(intervals)
ok = (wk["status"] == "ok"
      and abs(wk["sigmaTMs"] - sigma_t * 1000) < 6
      and abs(wk["sigmaMMs"] - sigma_m * 1000) < 4)
record("two-process decomposition recovers known variances", ok,
       f"sigma_T {wk['sigmaTMs']} ms (true 20), sigma_M {wk['sigmaMMs']} ms (true 8), "
       f"rho1 {wk['rho1']}")

# paced, autocorrelated data (positive lag-1 covariance) must be refused
noise = np.zeros(200)
for i in range(1, 200):
    noise[i] = 0.6 * noise[i - 1] + rng.normal(0, 0.02)
paced = 0.20 + noise[1:]
wk_bad = capacity.wing_kristofferson(paced)
record("paced series is refused by the model",
       wk_bad["status"] in ("model_rejected", "unavailable"),
       f"status {wk_bad['status']}, rho1 {wk_bad.get('rho1')}")

# --------------------------------------------------------- 5. fatigability
series = [{"syllables": 36, "rate": 6.0}, {"syllables": 80, "rate": 5.8},
          {"syllables": 120, "rate": 5.55}, {"syllables": 170, "rate": 5.35}]
fat = capacity.fatigue_slope(series)
record("fatigability slope is negative for a declining series",
       fat["slopePer100"] is not None and fat["slopePer100"] < 0,
       f"{fat['slopePer100']} syl/s per 100 syllables ({fat['status']})")

# ------------------------------------------------------------ 6. channel probe
probe = capacity.channel_probe({"energyMeanDb": -30.0, "f0Median": 120.0},
                               {"energyMeanDb": -21.0, "f0Median": 126.0})
record("loudness response inside the plausible band",
       probe["status"] == "ok" and abs(probe["gainDb"] - 9.0) < 0.01,
       f"gain {probe['gainDb']} dB, F0 {probe['f0ShiftSt']} st")

weak = capacity.channel_probe({"energyMeanDb": -30.0}, {"energyMeanDb": -28.0})
record("weak loudness response flagged", weak["status"] == "weak", weak["note"])

# ------------------------------------------------------- 7. silence handling
empty = capacity.onset_times(np.zeros(SR, dtype=np.float32), SR)
record("silence yields no onsets", len(empty["onsets"]) == 0,
       f"{len(empty['onsets'])} onsets on pure silence")

# ---------------------------------------------------------- 8. config sanity
rates = [s["rate"] for s in config.CAPACITY["ladder"]]
record("ladder is monotonically increasing", all(b > a for a, b in zip(rates, rates[1:])),
       f"{rates}")

total_speech = sum(float(t.get("fixed_s") or t["target_s"]) for t in config.TASKS)
record("protocol fits the 3-minute brief", total_speech <= 100.0,
       f"{total_speech:.0f} s of recording across {len(config.TASKS)} tasks")

# ------------------------------------------------- 9. metronome bleed rejection
# The clicks leave through the speakers, so the microphone records them. A click
# onset lands exactly on the beat: unfiltered, a silent driver would score
# perfect synchrony. The detector must remove bleed without touching syllables.
hz = float(config.CAPACITY["click_hz"])
clean = bursts(5.6, 9.0, offset=1.25)
bleed = clean.copy()
t = 1.25
while t < 8.95:
    i = int(t * SR)
    n = min(int(0.045 * SR), len(bleed) - i)
    if n > 0:
        tt = np.arange(n) / SR
        # Louder than the voice: the worst realistic speaker-bleed case.
        bleed[i:i + n] += 0.9 * np.sin(2 * np.pi * hz * tt) * np.exp(-tt / 0.012)
    t += 1.0 / 5.6

base = capacity.onset_times(clean, SR)
mixed = capacity.onset_times(bleed, SR)
rate_mixed = float(capacity._interval_stats(mixed["onsets"]).get("rate") or 0.0)
record("metronome bleed does not create onsets",
       abs(len(mixed["onsets"]) - len(base["onsets"])) <= 2,
       f"{len(base['onsets'])} clean, {len(mixed['onsets'])} with a click at every beat")
record("rate survives metronome bleed", abs(rate_mixed - 5.6) / 5.6 < 0.04,
       f"{rate_mixed:.2f} syl/s under bleed")

failed = [c for c in CHECKS if not c[1]]
print()
if failed:
    print(f"RESULT: FAIL — {len(failed)}/{len(CHECKS)} checks failed")
    for name, _, detail in failed:
        print(f"  - {name}: {detail}")
    sys.exit(1)
print(f"RESULT: PASS — {len(CHECKS)}/{len(CHECKS)} capacity checks")
