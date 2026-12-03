"""
Numerical audit of the novel methods.

The existing benches prove the behaviours; this one checks the *arithmetic* of
the distinctive parts against their stated definitions, so a refactor cannot
quietly change a formula:

- MDC is exactly 1.96*sqrt(2)*SEM
- the MDC indifference band scores "unchanged" at 0.96 and only moves beyond it
- population scoring cannot exceed the 0.92 ceiling
- Lombard correction is bounded, positive-only, and switches from prior to
  measured slope only inside the published window
- congruence has four states and delay wins
- the two conversation caps can only lower a tier and never change the score
- the fatigue signature counts only beyond-MDC movement in the stated direction
- response-onset thresholds behave as declared
- capacity tolerance censors correctly and reserve is peak/r*
- Wing-Kristofferson refuses a model it cannot fit
- confidence equals coverage*sqrt(quality)*agreement
- conversation and protocol scoring agree on the same measurements

Run: python -m bench.math_audit
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import (  # noqa: E402
    analysis, assessment, baseline as baseline_mod, capacity, config, conversation, deviation, fusion,
)

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def approx(a, b, tol=1e-6) -> bool:
    return a is not None and abs(float(a) - float(b)) <= tol


# --------------------------------------------------------------------- MDC
sem = 2.4
mdc = 1.96 * math.sqrt(2) * sem
stats = {"median": 120.0, "mad": 2.0, "n": 8, "sem": sem, "spread": sem,
         "mdc": mdc, "reliability": 0.8}
base = {"usable": 8, "features": {"f0Median": stats}}
spec = config.MEASUREMENTS["f0Median"]

inside = fusion.score_dimensions({"f0Median": 120.0 + 0.5 * mdc}, base, 0.9)
outside = fusion.score_dimensions({"f0Median": 120.0 + 2.0 * mdc}, base, 0.9)


def row(dims, key):
    for d in dims:
        for r in d["measurements"]:
            if r["key"] == key:
                return r
    return None


r_in = row(inside, "f0Median")
r_out = row(outside, "f0Median")
b3 = baseline_mod.build_baseline(
    [{"features": {"f0Median": 118.0}, "quality": 0.9},
     {"features": {"f0Median": 121.0}, "quality": 0.9},
     {"features": {"f0Median": 123.0}, "quality": 0.9}])["features"]["f0Median"]
check("MDC = 1.96*sqrt(2)*SEM (within output rounding)",
      abs(b3["mdc"] - 1.96 * math.sqrt(2) * b3["sem"]) <= 2e-3
      and abs(b3["mdc"] / b3["sem"] - 1.96 * math.sqrt(2)) <= 1e-3,
      f"sem={b3['sem']} mdc={b3['mdc']} ratio={b3['mdc'] / b3['sem']:.4f}")

seven = baseline_mod.build_baseline(
    [{"features": {"f0Median": 118.0 + k}, "quality": 0.9} for k in range(7)])
check("baseline reports calibrated at seven sessions",
      seven["usable"] == 7 and bool(seven["calibrated"]) and seven["target"] == 7,
      f"usable={seven['usable']} calibrated={seven['calibrated']} target={seven['target']}")
check("sub-MDC difference scores unchanged (0.96, z=0)",
      r_in is not None and approx(r_in["ratio"], 0.96, 1e-6) and r_in["z"] == 0 and r_in["changed"] is False,
      f"ratio={r_in and r_in['ratio']} z={r_in and r_in['z']}")
check("beyond-MDC difference moves and is marked changed",
      r_out is not None and r_out["ratio"] < 0.96 and r_out["changed"] is True,
      f"ratio={r_out and r_out['ratio']} delta={r_out and r_out['delta']}")

pop = fusion.score_dimensions({"f0Median": 120.0}, None, 0.9)
r_pop = row(pop, "f0Median")
check("population ratio is capped by REF_FACTOR 0.92",
      r_pop is not None and r_pop["basis"] == "population" and r_pop["ratio"] <= 0.92 + 1e-9,
      f"ratio={r_pop and r_pop['ratio']} basis={r_pop and r_pop['basis']}")

# ------------------------------------------------------------- reliability
low = {"usable": 8, "features": {"f0Median": {**stats, "reliability": 0.0}}}
low_dims = fusion.score_dimensions({"f0Median": 120.0 + 2.0 * mdc}, low, 0.9)
check("reliability changes evidence weight, not the ratio",
      approx(row(low_dims, "f0Median")["ratio"], r_out["ratio"]),
      f"ratio={row(low_dims, 'f0Median')['ratio']} vs {r_out['ratio']}")

# ---------------------------------------------------------------- Lombard
def task(floor, level, f0=120.0):
    return {"profile": {"features": {"energyMeanDb": level, "f0Median": f0},
                        "acoustic": {"quality": {"noiseFloorDb": floor, "score": 0.9}}}}


prior = assessment.lombard_correction(
    [task(-60, -40), task(-50, -32), task(-40, -24)],
    {"energyMeanDb": -32.0, "f0Median": 120.0}, {"features": {}})
check("Lombard stays inside its bounds with an implausible slope",
      prior["source"] == "prior" and 0 <= prior["levelCorrectionDb"] <= config.LOMBARD["max_correction_db"]
      and 0 <= prior["f0CorrectionSt"] <= 4.0,
      f"source={prior['source']} level={prior['levelCorrectionDb']} st={prior['f0CorrectionSt']}")

meas = assessment.lombard_correction(
    [task(-58, -40), task(-56, -39), task(-54, -38)],
    {"energyMeanDb": -39.0, "f0Median": 120.0}, {"features": {}})
check("Lombard accepts a slope inside 0.15-0.60 as measured",
      meas["source"] == "measured" and 0.15 <= meas["slope"] <= 0.60,
      f"source={meas['source']} slope={meas['slope']}")

quiet = assessment.lombard_correction(
    [task(-70, -50)], {"energyMeanDb": -50.0, "f0Median": 120.0}, {"features": {}})
check("Lombard never inflates a quieter-than-reference room",
      quiet["levelCorrectionDb"] == 0.0 and quiet["f0CorrectionSt"] == 0.0)

# -------------------------------------------------------------- congruence
def cong(range_st, arousal, pause, lat, lex):
    return fusion.turn_congruence(
        {"f0SemitoneRange": range_st, "arousal": arousal, "valence": 0.0,
         "pauseRatio": pause, "onsetLatencyMs": lat},
        {"score": lex, "text": "I am fine and ready to drive"}, None)


c_mask = cong(2.0, -0.6, 0.2, 800, 0.6)
c_vent = cong(6.0, 0.6, 0.1, 800, -0.6)
c_delay = cong(5.0, 0.1, 0.6, 3000, 0.0)
c_none = fusion.turn_congruence({"f0SemitoneRange": 0.0}, {"score": 0.0, "text": "x"}, None)
check("congruence: masking on positive words with flat voice", c_mask["status"] == "masking_suspected")
check("congruence: venting on negative words with lively voice", c_vent["status"] == "normal_venting")
check("congruence: delay wins over the other states", c_delay["status"] == "cognitive_delay")
check("congruence: no pitch track reports low confidence, not a state",
      c_none["status"] == "congruent" and c_none["confidence"] <= 0.2)

# ------------------------------------------------------- conversation caps
def profile(seed: int):
    rng = np.random.default_rng(seed)
    t = np.arange(int(16000 * 6.0)) / 16000
    f0 = 118 + 8 * np.sin(2 * np.pi * 0.6 * t + seed) + rng.normal(0, 0.5, t.size)
    carrier = np.sin(2 * np.pi * np.cumsum(f0) / 16000) + 0.3 * np.sin(4 * np.pi * np.cumsum(f0) / 16000)
    env = 0.55 + 0.45 * np.sin(2 * np.pi * 3.4 * t) ** 2
    return (0.15 * carrier * env).astype(np.float32)


preset = {"affect": {"arousal": 0.1, "dominance": 0.2, "valence": 0.3, "raw": [0.1, 0.2, 0.3],
                     "confidence": 0.8},
          "asr": {"text": "I slept six hours and the vehicle check was fine, traffic was heavy "
                          "on the airport road but I am ready for the shift today.",
                  "confidence": 0.9, "language": "en", "words": []}}
turns = []
for i in range(9):
    p = analysis.analyze(profile(i), 16000,
                         {"task": "dialogue", "taskKind": "passage", "preset": preset,
                          "onsetLatencyMs": 600 + 300 * i})
    turns.append({"profile": p, "assessment": {"congruence": {"status": "congruent"}}})

sessions = []
first = turns[0]["profile"]["features"]
for k in range(3):
    sessions.append({"features": {key: float(v) * (1.0 + 0.01 * (k - 1)) for key, v in first.items()},
                     "quality": 0.9,
                     "replicateSem": {key: abs(float(v)) * 0.02
                                      for key, v in first.items()
                                      if key in ("f0Median", "pauseRatio", "cppsDb", "hnrDb")}})
bl = baseline_mod.build_baseline(sessions)
plain = conversation.verdict(turns, bl)
check("a conversation does not claim jitter was withheld",
      not any("jitter/shimmer withheld" in (f.get("text") or "")
              for f in (plain.get("findings") or [])),
      f"findings={len(plain.get('findings') or [])}")

for t in turns:
    t["assessment"]["congruence"] = {"status": "masking_suspected", "confidence": 0.7,
                                     "rationale": "positive words, flat delivery", "lexicalValence": 0.6}
masked = conversation.verdict(turns, bl)
check("masking cap lowers a green verdict to amber", plain["score"] == masked["score"]
      and masked["modifiers"] and "masking_cap" in masked["modifiers"]
      and masked["tier"]["tier"] != "green",
      f"{plain['tier']['tier']} -> {masked['tier']['tier']}, score {plain['score']} -> {masked['score']}")
check("cap never changes the score", plain["score"] == masked["score"])

for t in turns:
    t["assessment"]["congruence"] = {"status": "cognitive_delay", "confidence": 0.8,
                                     "rationale": "long pauses", "lexicalValence": 0.0}
delayed = conversation.verdict(turns, bl)
check("severe hesitation escalates to review", delayed["tier"]["tier"] == "red"
      and "delay_cap" in (delayed.get("modifiers") or []),
      f"tier={delayed['tier']['tier']} modifiers={delayed.get('modifiers')}")

# ---------------------------------------------------------- conversation gate
few = conversation.verdict(turns[:2], bl)
check("conversation gate refuses two turns", few["status"] == "insufficient_evidence"
      and few["score"] is None and any("more answered turn" in m for m in few["insufficient"]),
      "; ".join(few.get("insufficient") or []))

# ------------------------------------------------------------ confidence rule
conf_ok = (plain["status"] != "assessed" or approx(
    plain["confidence"],
    plain["coverage"] * math.sqrt(max(0.05, plain["quality"])) * plain["agreement"], 2e-3))
check("confidence = coverage*sqrt(quality)*agreement", conf_ok,
      f"{plain['confidence']} vs computed")

# --------------------------------------------------------------- signature
sig_turns = [{"profile": {"features": {"f0Median": 110.0, "f0SemitoneRange": 3.0,
                                       "articulationRateSps": 3.6, "hnrDb": 14.0,
                                       "shimmerPct": 4.0, "pauseRatio": 0.55}},
              "assessment": {"qualityScore": 0.9, "flags": [], "congruence": {"status": "congruent"}}}]
sig_base = {"usable": 8, "features": {k: {"median": v, "mdc": 1e-3, "n": 8, "sem": 0.5}
                                      for k, v in {"f0Median": 120.0, "f0SemitoneRange": 5.0,
                                                   "articulationRateSps": 4.5, "hnrDb": 18.0,
                                                   "shimmerPct": 2.0, "pauseRatio": 0.3}.items()}}
sig_verdict = {"features": sig_turns[0]["profile"]["features"]}
sig = conversation.signature(sig_verdict, sig_base)
check("signature counts all six features moving as reported", sig["agreed"] == 6 and sig["status"] == "consistent",
      f"{sig['agreed']}/{sig['available']} status={sig['status']}")
sig_none = conversation.signature({"features": {}}, None)
check("signature claims nothing without a baseline", sig_none["status"] == "needs_baseline")

# ----------------------------------------------------------------- latency
rows = [{"onsetLatencyMs": v} for v in (700, 800, 900, 2500, 2600)]
lat = conversation.latency(turns, rows)
check("latency: two very slow turns read as alert with the right median",
      lat["status"] == "alert" and lat["medianMs"] == 900 and lat["slowTurns"] == 2,
      f"status={lat['status']} median={lat['medianMs']} slow={lat['slowTurns']}")

# ----------------------------------------------------------------- capacity
rates = [4.0, 4.8, 5.6, 6.4]
tol_hi = capacity.tolerance([{"rate": r, "success": True} for r in rates])
tol_mid = capacity.tolerance([{"rate": r, "success": s}
                             for r, s in zip(rates, [True, True, False, False])])
check("tolerance censors high when every step was held",
      tol_hi.get("status") == "censored" and tol_hi.get("censored") == "high"
      and (tol_hi.get("rStar") or 0) > max(rates),
      f"r*={tol_hi.get('rStar')} status={tol_hi.get('status')} censored={tol_hi.get('censored')}")
check("tolerance threshold falls between the tested steps",
      min(rates) - 0.5 <= (tol_mid.get("rStar") or 0) <= max(rates) + 0.5
      and tol_mid.get("status") in ("ok", "coarse"),
      f"r*={tol_mid.get('rStar')} status={tol_mid.get('status')}")

rng = np.random.default_rng(7)
clock = rng.normal(0.25, 0.02, 30)
motor = rng.normal(0.0, 0.015, 31)
wk_ok = capacity.wing_kristofferson(clock + motor[1:] - motor[:-1])
check("Wing-Kristofferson recovers a non-negative split on clock+motor data",
      wk_ok.get("status") == "ok" and (wk_ok.get("sigmaTMs") or 0) > 0
      and 0 <= (wk_ok.get("clockShare") or -1) <= 1,
      f"status={wk_ok.get('status')} share={wk_ok.get('clockShare')} T={wk_ok.get('sigmaTMs')} M={wk_ok.get('sigmaMMs')}")
rising = np.array([0.20 + 0.01 * i for i in range(24)], dtype=float)
wk_bad = capacity.wing_kristofferson(rising)
check("Wing-Kristofferson rejects a positive lag-1 covariance",
      wk_bad.get("status") == "model_rejected", f"status={wk_bad.get('status')}")

# ------------------------------------------------------- joint never scores
joint_base = dict(bl)
joint_base["deviation"] = deviation.build(
    [{"features": s["features"], "quality": 0.9} for s in sessions], bl.get("features") or {})
with_joint = conversation.verdict(turns, joint_base)
check("joint layer does not change the score", with_joint["score"] == plain["score"],
      f"{with_joint['score']} vs {plain['score']}")

# ------------------------------------- protocol and conversation agree once scored
conv = assessment.assess_session(turns, None, bl, mode="conversation")
proto = assessment.assess_session(turns, None, bl, mode="protocol")
check("conversation and protocol merge to the same measurements",
      conv["features"] == proto["features"] and conv["dimensions"] == proto["dimensions"],
      "same features and dimensions")
check("tier bands are 82/62", assessment._tier(82.0)["tier"] == "green"
      and assessment._tier(81.9)["tier"] == "amber" and assessment._tier(61.9)["tier"] == "red")

print()
if failures:
    print(f"{len(failures)} audit check(s) failed: {', '.join(failures)}")
    raise SystemExit(1)
print("all numerical audit checks passed")
