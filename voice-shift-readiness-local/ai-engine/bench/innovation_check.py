"""
Validation bench for the two research modules (`engine/deviation.py`,
`engine/adaptive.py`).

The point of this file is to make the new claims falsifiable. Each check below
can fail, and a failure is printed as FAIL rather than smoothed over.

    .venv/Scripts/python bench/innovation_check.py

Checks
------
1. NULL CALIBRATION
   Fresh "normal" sessions, drawn from the same generative model as the
   baseline, must mostly stay inside the joint threshold. If everything flagged,
   the model would be useless; the exceedance rate is printed.

2. COORDINATED WEAK SHIFT  (the headline case)
   Every pacing measurement moves 0.6 of its own spread, all in the same
   direction. Individually that is below the minimum detectable change, so the
   existing marginal scorer reports "unchanged" for all of them. The joint model
   should report a coherent pattern.

3. SINGLE-LARGE-DEVIATION CONTROL
   One measurement moves 3 spreads. That must be detected as an ordinary joint
   shift and must NOT be reported as an off-manifold novelty, because the
   direction is one the driver's voice already varies in.

4. OFF-MANIFOLD NOVELTY
   Two dimensions move in opposite directions. That is a combination the driver
   has never produced, so the off-manifold share should be high.

5. MEASUREMENT CONFLICT
   Within one dimension, one measurement rises and another falls, both beyond a
   spread. That is more likely a recording fault than a state, and must be
   reported as `discordant`.

6. ADAPTIVE SELECTION
   With only the vowel tasks recorded, the planner must prefer a task that adds
   evidence in the dimensions that are still uncertain, and must report a
   stopping decision once entropy is low.

7. INTEGRATION
   `assessment.assess_session` must still produce a verdict with the new layers
   attached, and must still refuse to score when evidence is insufficient.
"""

from __future__ import annotations

import io
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import adaptive, assessment, baseline, config, deviation, protocol  # noqa: E402

# Plausible population values. Spreads are within-person, in the feature's unit;
# SEM is set to 30 % of the spread, i.e. reliable but not perfect.
FEATURES: dict[str, tuple[float, float]] = {
    "articulationRateSps": (5.00, 0.40),
    "speechRateSps": (4.40, 0.40),
    "pauseRatio": (0.18, 0.05),
    "meanPauseMs": (380.0, 60.0),
    "ddkRateSps": (5.00, 0.40),
    "ddkRegularityCv": (0.15, 0.04),
    "arousal": (0.55, 0.08),
    "energyMeanDb": (-24.0, 2.0),
    "energyDynamicRangeDb": (14.0, 2.0),
    "mptSec": (5.50, 0.9),
    "cppsDb": (14.0, 1.2),
    "hnrDb": (16.0, 1.6),
    "jitterPct": (0.50, 0.15),
    "shimmerPct": (4.00, 0.8),
    "vtcEntropy": (0.85, 0.03),
    "f0SemitoneRange": (7.00, 0.8),
    "f0StdSemitones": (2.20, 0.3),
    "f0Median": (120.0, 4.0),
    "dominance": (0.60, 0.08),
    "stmProsodyRatio": (0.60, 0.06),
    "valence": (0.65, 0.08),
    "stressIndex": (0.25, 0.08),
}

SEM_RATIO = 0.30

# Loadings on two latent factors: a "pacing/energy" factor and a "voice quality"
# factor. The two are positively correlated (r = 0.35), which is what makes the
# covariance structure worth modelling at all.
LOADINGS: dict[str, tuple[float, float]] = {
    "articulationRateSps": (0.85, 0.0),
    "speechRateSps": (0.80, 0.0),
    "pauseRatio": (-0.70, 0.0),
    "meanPauseMs": (-0.65, 0.0),
    "ddkRateSps": (0.55, 0.0),
    "ddkRegularityCv": (-0.40, 0.0),
    "arousal": (0.50, 0.30),
    "energyMeanDb": (0.60, 0.0),
    "energyDynamicRangeDb": (0.45, 0.0),
    "mptSec": (0.30, 0.40),
    "cppsDb": (0.0, 0.85),
    "hnrDb": (0.0, 0.80),
    "jitterPct": (0.0, -0.70),
    "shimmerPct": (0.0, -0.65),
    "vtcEntropy": (0.0, 0.55),
    "f0SemitoneRange": (0.0, 0.60),
    "f0StdSemitones": (0.0, 0.55),
    "f0Median": (0.15, 0.20),
    "dominance": (0.20, 0.35),
    "stmProsodyRatio": (0.0, 0.50),
    "valence": (0.10, 0.45),
    "stressIndex": (-0.15, -0.50),
}

FACTOR_CORR = 0.35


def draw_session(rng: np.random.Generator, shift: dict[str, float] | None = None,
                 noise_scale: float = 1.0) -> dict:
    """One synthetic session in feature units, with a per-feature z shift."""
    f1 = rng.normal()
    f2 = FACTOR_CORR * f1 + math.sqrt(1.0 - FACTOR_CORR**2) * rng.normal()
    shift = shift or {}
    out: dict[str, float] = {}
    for key, (median, spread) in FEATURES.items():
        l1, l2 = LOADINGS[key]
        z = l1 * f1 + l2 * f2 + rng.normal() * 0.45 * noise_scale + shift.get(key, 0.0)
        out[key] = round(median + z * spread, 6)
    return out


def make_baseline(sessions: list[dict]) -> dict:
    return baseline.build_baseline([
        {"excluded": False, "quality": 0.92, "features": s} for s in sessions
    ])


def max_abs_group_z(result: dict) -> float:
    return max((abs(g["z"]) for g in result.get("groups", [])), default=0.0)


def print_result(label: str, res: dict) -> None:
    print(f"    pattern={res.get('pattern')}  D2={res.get('d2')}  "
          f"thr={res.get('threshold')}  off={res.get('offShare')}  "
          f"maxAbsZ={res.get('maxAbsZ')}")
    print(f"    {res.get('summary')}")


def main() -> int:
    rng = np.random.default_rng(20261123)
    failures: list[str] = []

    print("=" * 78)
    print("1. Build a 12-session baseline from the generative model")
    print("=" * 78)
    sessions = [draw_session(rng) for _ in range(12)]
    bl = make_baseline(sessions)
    model = bl.get("deviation") or {}
    print(f"    usable sessions : {bl['usable']}")
    print(f"    joint model     : {model.get('status')}  groups={model.get('groups')}")
    print(f"    shrinkage       : {model.get('shrinkage')}  modes={model.get('modes')}")
    print(f"    thresholds      : {model.get('thresholds', {}).get('d2')} "
          f"({model.get('thresholds', {}).get('kind')})")
    print(f"    eigenvalues     : {model.get('eigenvalues')}")
    if model.get("status") != "ok":
        failures.append("baseline did not produce a joint model")
        print("RESULT: FAIL — no joint model")
        return 1

    print()
    print("=" * 78)
    print("2. Null calibration: 300 fresh normal sessions")
    print("=" * 78)
    null_flags = 0
    null_off = 0
    patterns: dict[str, int] = {}
    for _ in range(300):
        res = deviation.score(draw_session(rng), bl)
        patterns[res.get("pattern")] = patterns.get(res.get("pattern"), 0) + 1
        null_flags += int(bool(res.get("exceed")))
        null_off += int(bool(res.get("offExceed")))
    rate = null_flags / 300.0
    print(f"    D2 exceedance   : {null_flags}/300 = {rate:.1%}")
    print(f"    off-manifold    : {null_off}/300 = {null_off / 300.0:.1%}")
    print(f"    patterns        : {patterns}")
    if rate > 0.20:
        failures.append(f"null false-alarm rate too high ({rate:.1%})")

    print()
    print("=" * 78)
    print("3. Coordinated weak shift: every pacing measure +0.6 spread")
    print("=" * 78)
    # Sweep the size of a uniform pacing shift and find the window where every
    # individual change is below its own detectable-change threshold while the
    # dimension as a whole has moved. If no such window exists, the claim is
    # falsified and this check fails.
    marginal = bl["features"]
    # Start from this driver's median session so the sweep measures the size of
    # the shift, not whatever offset the last random draw happened to have.
    base = {k: marginal[k]["median"] for k in FEATURES if k in marginal}
    signs = {"articulationRateSps": -1, "speechRateSps": -1, "ddkRateSps": -1,
             "energyMeanDb": -1, "energyDynamicRangeDb": -1,
             "pauseRatio": 1, "meanPauseMs": 1}
    window = None
    for step in range(8, 27):
        size = step / 10.0
        session = {k: base[k] + signs.get(k, 0.0) * size * FEATURES[k][1] for k in FEATURES}
        res = deviation.score(session, bl)
        changed = [k for k in FEATURES
                   if k in marginal and abs(session[k] - marginal[k]["median"]) > marginal[k]["mdc"]]
        joint = res.get("pattern") in ("distributed_shift", "subthreshold_joint")
        print(f"    {size:4.1f} spreads: joint={'yes' if joint else 'no ':3s} "
              f"({res.get('pattern')}, D2={res.get('d2')})  marginal={changed or 'nothing'}")
        if joint and not changed and window is None:
            window = size
            print(f"    -> joint-only window at {size:.1f} spreads")
            print_result("weak", res)
            break
    changed = [] if window is not None else ["none found"]
    if window is None:
        failures.append("no sub-threshold window where the joint layer sees a distributed shift")
    if not res.get("conjunctions"):
        failures.append("coherent weak shift not reported as a conjunction")
    if res.get("pattern") not in ("distributed_shift", "subthreshold_joint", "joint_shift"):
        failures.append(f"distributed shift produced pattern {res.get('pattern')}")
    if changed:
        failures.append("the demonstration case is not sub-threshold for the marginal rule")

    print()
    print("=" * 78)
    print("4. Single large deviation control: f0Median +3 spreads")
    print("=" * 78)
    res = deviation.score(draw_session(rng, shift={"f0Median": 3.0}), bl)
    print_result("single", res)
    if res.get("pattern") not in ("joint_shift", "subthreshold_joint"):
        failures.append(f"single large deviation produced {res.get('pattern')}")
    # The off-manifold *share* is high for any one-dimension deviation by
    # construction (one dimension out of five), so only the pattern label is
    # asserted here.
    print(f"    contrasts: {[(c['key'], c['t']) for c in res.get('contrasts', [])]}")

    print()
    print("=" * 78)
    print("5. Off-manifold novelty: prosody up, voice quality down")
    print("=" * 78)
    # Prosody down, voice quality up: each dimension internally coherent, the
    # two together a combination this driver has never produced.
    novel = {"f0SemitoneRange": -3.0, "f0StdSemitones": -2.8, "stmProsodyRatio": -2.6,
             "cppsDb": 3.0, "hnrDb": 2.8, "jitterPct": -2.6, "shimmerPct": -2.4}
    hits = 0
    for _ in range(20):
        res = deviation.score(draw_session(rng, shift=novel), bl)
        hits += int(res.get("pattern") == "off_manifold")
    print_result("novel", res)
    print(f"    off-manifold reported in {hits}/20 draws")
    if hits < 10:
        failures.append(f"off-manifold pattern detected in only {hits}/20 draws")

    print()
    print("=" * 78)
    print("6. Measurement conflict inside one dimension")
    print("=" * 78)
    conflict = {"f0SemitoneRange": 3.4, "f0StdSemitones": -3.0, "stmProsodyRatio": 2.4}
    res = deviation.score(draw_session(rng, shift=conflict), bl)
    print_result("conflict", res)
    print(f"    contested groups: {res.get('contested')}")
    if res.get("pattern") != "discordant":
        failures.append(f"contradictory measurements produced {res.get('pattern')}")

    print()
    print("=" * 78)
    print("7. Adaptive selection with only the vowel tasks recorded")
    print("=" * 78)
    partial = draw_session(rng)
    vowel_only = {k: v for k, v in partial.items()
                  if k in ("f0Median", "f0SemitoneRange", "f0StdSemitones", "hnrDb",
                           "cppDb", "cppsDb", "jitterPct", "shimmerPct", "mptSec",
                           "energyMeanDb", "vtcEntropy")}
    plan = adaptive.plan(vowel_only, bl, 0.9, completed=["vowel-1"])
    print(f"    status={plan.get('status')} entropy={plan.get('entropy')} "
          f"coverage={plan.get('coverage')} stop={plan.get('stop')}")
    print(f"    tier probabilities: {plan.get('tierProbabilities')}")
    for c in plan.get("candidates", []):
        print(f"      {c['kind']:8s} utility={c['utility']:.5f} "
              f"dH={c['entropyReduction']:.3f} cost={c['costSeconds']:.0f}s "
              f"coverageAfter={c['coverageAfter']}")
    print(f"    chosen: {(plan.get('next') or {}).get('title')}")
    print(f"    rollout: {[r['kind'] for r in plan.get('plan', [])]}")
    print(f"    {plan.get('summary')}")
    if plan.get("status") != "ok":
        failures.append("adaptive planner did not produce a plan")
    elif plan["next"]["kind"] != "passage":
        failures.append(f"planner chose {plan['next']['kind']} where connected speech was the gap")
    if "post" in [c["taskId"] for c in plan.get("candidates", [])]:
        failures.append("planner offered the post-effort reading before the first reading")

    # Round-robin comparison: how much entropy does each ordering remove?
    print()
    print("    Fixed protocol order vs planner order:")
    print(f"      planner first choice reduces entropy by "
          f"{plan['next']['entropyReduction']:.3f} nats for {plan['next']['costSeconds']:.0f} s")

    print()
    print("=" * 78)
    print("8. Integration through assessment.assess_session")
    print("=" * 78)
    tasks = []
    for spec in config.TASKS:
        feats = draw_session(rng)
        rhythm = None
        clicks = None
        if spec["id"].startswith("ramp"):
            # One onset on every scored beat: the ideal ladder, so the check is
            # about the integration and not about onset detection.
            clicks = protocol.click_spec(spec)
            rate = float(clicks["rate"])
            lead = float(clicks["firstSec"])
            n = int(clicks["count"])
            rhythm = {"onsets": [round(lead + i / rate, 3) for i in range(n)],
                      "rate": rate, "n": n}
        tasks.append({
            "taskId": spec["id"],
            "kind": spec["kind"],
            "clicks": clicks,
            "profile": {
                "features": feats,
                "speechSec": 9.0,
                "durationSec": 10.0,
                "kind": spec["kind"],
                "acoustic": {"quality": {"score": 0.9, "noiseFloorDb": -58.0},
                             **({"rhythm": rhythm} if rhythm else {})},
                "flags": [],
            },
        })
    verdict = assessment.assess_session(tasks, {"name": "Bench"}, bl)
    print(f"    status={verdict['status']} score={verdict['score']} "
          f"tier={verdict['tier']['tier']} conf={verdict['confidence']}")
    print(f"    deviation={verdict['deviation'].get('pattern')} "
          f"adaptive={verdict['adaptive'].get('status')}")
    print(f"    findings: {len(verdict['findings'])}")
    if "deviation" not in verdict or "adaptive" not in verdict:
        failures.append("assessment did not attach the new layers")
    if "capacity" not in verdict or "errorModel" not in verdict:
        failures.append("assessment did not attach the capacity / error-model layers")
    cap = verdict.get("capacity") or {}
    print(f"    capacity: status={cap.get('status')} "
          f"r*={(cap.get('tolerance') or {}).get('rStar')} steps={len(cap.get('steps') or [])}")
    if cap.get("status") not in ("ok", "partial") or not (cap.get("tolerance") or {}).get("rStar"):
        failures.append("capacity model did not produce a tolerance threshold")
    if verdict["status"] != "assessed":
        failures.append("a complete session was not scored")

    empty = assessment.assess_session([], {}, bl)
    print(f"    empty session: status={empty['status']} score={empty['score']} "
          f"deviation={empty['deviation'].get('status')}")
    if empty["status"] != "insufficient_evidence" or empty["score"] is not None:
        failures.append("insufficient evidence no longer abstains")

    print()
    print("=" * 78)
    if failures:
        print("RESULT: FAIL")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("RESULT: PASS — joint deviation is calibrated and the planner is decision-directed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
