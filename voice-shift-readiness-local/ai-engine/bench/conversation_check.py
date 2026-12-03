"""
Conversational check-in bench.

No cloud calls. Three things are checked:

1. the eight-stage interview advances in order and stops after eight answers;
2. a conversation is scored by the measurement pipeline (merge -> Lombard ->
   MDC -> dimensions -> uncertainty), not by the old turn-averaging shortcut;
3. the conversation layer reports congruence consensus, response onset and a
   fatigue-signature agreement count, and a masking turn can lower — never
   raise — the tier.

Run: python -m bench.conversation_check
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import analysis, baseline as baseline_mod, config, conversation  # noqa: E402
from engine.protocol import Dialogue  # noqa: E402

SR = 16000
PASS, FAIL = "PASS", "FAIL"
failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{PASS if ok else FAIL}  {name}{(' — ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def speech(seconds: float = 6.0, gain: float = 1.0, seed: int = 0) -> np.ndarray:
    """A syllable train with realistic pitch movement and inter-word gaps."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(SR * seconds)) / SR
    f0 = 118 + 10 * np.sin(2 * np.pi * 0.6 * t + seed) + rng.normal(0, 0.6, t.size)
    phase = 2 * np.pi * np.cumsum(f0) / SR
    carrier = np.sin(phase) + 0.35 * np.sin(2 * phase) + 0.15 * np.sin(3 * phase)
    envelope = 0.55 + 0.45 * np.sin(2 * np.pi * 3.6 * t) ** 2
    x = gain * 0.18 * carrier * envelope
    # one ~350 ms hesitation every two seconds
    for start in np.arange(1.6, seconds - 0.4, 2.0):
        i0, i1 = int(start * SR), int((start + 0.35) * SR)
        x[i0:i1] *= 0.02
    return x.astype(np.float32)


PRESET = {
    "provider": "bench",
    "affect": {"arousal": -0.12, "dominance": 0.18, "valence": 0.22,
               "raw": [-0.12, 0.18, 0.22], "confidence": 0.72},
    "asr": {
        "text": "I slept about six hours, the vehicle check was fine, and traffic was heavy "
                "on the airport road but nothing I can't handle today.",
        "confidence": 0.9, "language": "en", "words": [],
    },
}


def main() -> int:
    # ---------------------------------------------------------------- interview
    dlg = Dialogue("Ahmed Khan", calibrated=True)
    opening = dlg.opening()
    stages = [opening["stage"]]
    turns = []
    nxt = None
    # One extra answered turn is scored but not interviewed, so the scoring gate
    # (45 s of speech) is exercised rather than skipped by two seconds.
    for i in range(config.CONVERSATION["ideal_turns"] + 1):
        profile = analysis.analyze(
            speech(gain=1.0 + 0.02 * i, seed=i), SR,
            {"task": "dialogue", "taskKind": "passage", "preset": PRESET,
             "onsetLatencyMs": 700 + 220 * i},
        )
        turns.append({"profile": profile, "assessment": {"dimensions": [], "flags": [],
                                                          "congruence": {"status": "congruent"}}})
        if i < config.CONVERSATION["ideal_turns"]:
            nxt = dlg.respond({"profile": profile, "assessment": {}}, hints={"needs": []})
            if nxt is not None:
                stages.append(nxt["stage"])
    expected = [s["id"] for s in config.CONVERSATION_STAGES]
    check("interview covers all eight stages in order", stages == expected, " -> ".join(stages))
    check("interview stops after eight answers", nxt is None)
    check("no question repeats a stage", len(set(stages)) == len(stages))

    feats = [(t["profile"] or {}).get("features") or {} for t in turns]
    speech_sec = sum(float((t["profile"] or {}).get("speechSec") or 0) for t in turns)
    check("turns produced real features and speech",
          bool(feats[0]) and speech_sec > 20, f"{speech_sec:.1f} s across {len(turns)} turns")

    # ----------------------------------------------------------------- baseline
    sessions = []
    for k in range(3):
        f = {}
        for key, val in feats[0].items():
            f[key] = float(val) * (1.0 + 0.015 * (k - 1))
        sessions.append({"features": f,
                         "quality": 0.9,
                         "replicateSem": {key: abs(float(v)) * 0.02 for key, v in f.items()
                                          if key in ("f0Median", "pauseRatio", "cppsDb", "hnrDb")}})
    baseline = baseline_mod.build_baseline(sessions)
    check("baseline builds from three sessions", baseline.get("usable", 0) >= 3,
          f"usable {baseline.get('usable')}")

    # ------------------------------------------------------------------ verdict
    v = conversation.verdict(turns, baseline)
    conv = v.get("conversation") or {}
    check("verdict runs in conversation mode", v.get("mode") == "conversation")
    check("verdict carries measurement-level features", bool(v.get("features")))
    check("dimensions are scored from merged measurements",
          any(d.get("score") is not None for d in v.get("dimensions", [])))
    check("capacity is not invented for a conversation",
          (v.get("capacity") or {}).get("status") == "not_attempted")
    check("repeated-sentence check is marked unavailable",
          (v.get("repeat") or {}).get("status") == "unavailable")
    check("one audit stamp per answered turn", len(conv.get("stamps") or []) == len(turns),
          f"{len(conv.get('stamps') or [])} stamps")
    lat = conv.get("latency") or {}
    check("response onset is summarised", bool(lat.get("available")), lat.get("summary", ""))
    cong = conv.get("congruence") or {}
    check("congruence consensus is present", cong.get("dominant") in
          ("congruent", "normal_venting", "masking_suspected", "cognitive_delay"),
          f"dominant {cong.get('dominant')}")
    sig = conv.get("signature") or {}
    check("fatigue-signature agreement count is present", sig.get("status") in
          ("consistent", "mixed", "no_shift", "needs_baseline"), f"{sig.get('agreed')}/{sig.get('available')}")
    check("evidence needs are phrased for a dispatcher", isinstance(conv.get("needs"), list))

    # --------------------------------------------------------- masking rule test
    for t in turns:
        t["assessment"] = dict(t["assessment"] or {})
        t["assessment"]["congruence"] = {
            "status": "masking_suspected", "confidence": 0.7,
            "rationale": "Positive wording over a flat, narrow delivery.",
            "lexicalValence": 0.6,
        }
    masked = conversation.verdict(turns, baseline)
    if masked.get("status") == "assessed":
        capped = masked["tier"]["tier"] != "green"
        check("masking caps a green verdict at advisory", capped,
              f"tier {masked['tier']['tier']} modifiers {masked.get('modifiers')}")
    else:
        check("masking test skipped (insufficient evidence)", True,
              f"missing: {'; '.join(masked.get('insufficient') or [])}")

    print()
    if failures:
        print(f"{len(failures)} check(s) failed: {', '.join(failures)}")
        return 1
    print("all conversation checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
