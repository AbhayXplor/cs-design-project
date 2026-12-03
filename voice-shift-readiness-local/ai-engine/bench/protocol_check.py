"""
Controlled validation of the structured assessment.

Synthetic audio with *known* manipulations, so every claim in the report has a
number behind it. This is not human validation: it uses a parametric vowel
model and a TTS fixture, so it proves the pipeline responds to the changes it
claims to measure, not that it detects real fatigue in real drivers.

Checks
  1. healthy vs degraded        — slower, quieter, flatter speech must score lower
  2. loud + noisy (Lombard)     — same voice in a noisy room must not score higher
  3. repeat consistency         — identical takes stable, altered take flagged
  4. minimum detectable change  — trivial differences must not be flagged
  5. insufficient evidence      — too few tasks must decline to score
  6. baseline contamination     — a poor-quality session must not enter the baseline

Run:  .venv/Scripts/python bench/protocol_check.py
"""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import analysis, assessment, baseline, config, protocol  # noqa: E402


def load_models() -> None:
    """Optional: run the real SER + ASR path instead of DSP-only."""
    from engine.asr import SpeechRecognizer
    from engine.ser import AffectModel

    ser, asr = AffectModel(), SpeechRecognizer()
    ser.load()
    asr.load()
    analysis.bind_models(ser, asr)
    print(f"     models: affect={ser.status()['device']} asr={asr.status()['device']}")

SR = 16000
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, bool(ok), detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


# --------------------------------------------------------------- synthesis
def synth_vowel(duration: float = 5.0, f0: float = 118.0, jitter: float = 0.004,
                noise: float = 0.0006, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(duration * SR)) / SR
    ph = 2 * np.pi * f0 * t + jitter * np.sin(2 * np.pi * 3.7 * t)
    x = np.zeros_like(t)
    for k in range(1, 30):
        f = k * f0
        if f > 7000:
            break
        amp = 1.0 / k
        if 600 < f < 1200:
            amp *= 3.0
        if 1000 < f < 1400:
            amp *= 1.6
        x += amp * np.sin(k * ph)
    # amplitude envelope: gentle attack/release, mild tremor
    env = np.minimum(1.0, np.minimum(t / 0.18, (duration - t) / 0.25))
    x = x * np.clip(env, 0, 1)
    x = 0.14 * x / np.max(np.abs(x)) + noise * rng.standard_normal(len(t))
    return x.astype(np.float32)


def synth_pataka(duration: float = 4.0, rate: float = 4.6, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    x = np.zeros(n, dtype=np.float32)
    t_period = 1.0 / rate
    t = 0.10
    while t < duration - 0.12:
        start = int(t * SR)
        length = int(0.11 * SR)
        tt = np.arange(length) / SR
        burst = np.sin(2 * np.pi * 700 * tt) * np.exp(-tt / 0.035)
        end = min(n, start + length)
        x[start:end] += burst[: end - start].astype(np.float32)
        t += t_period
    x += 0.0005 * rng.standard_normal(n).astype(np.float32)
    return 0.2 * x / (np.max(np.abs(x)) or 1.0)


def load_fixture() -> np.ndarray:
    path = Path(__file__).parent / "fixtures" / "speech-synth.wav"
    with wave.open(str(path), "rb") as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        from scipy.signal import resample

        x = resample(x, int(round(len(x) * SR / sr))).astype(np.float32)
    return x


def time_stretch(x: np.ndarray, factor: float) -> np.ndarray:
    """Resample to change duration: factor > 1 makes the clip longer (slower)."""
    idx = np.arange(0, len(x) - 1, 1.0 / max(factor, 1e-3))
    return np.interp(idx, np.arange(len(x)), x).astype(np.float32)


def add_noise(x: np.ndarray, floor_db: float = -46.0, seed: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed)
    rms = 10 ** (floor_db / 20.0)
    return (x + rms * rng.standard_normal(len(x)).astype(np.float32)).astype(np.float32)


def build_tasks(vowel, pataka, passage, repeat, loud=None,
                room_db: float | None = None,
                ramps: list[np.ndarray] | None = None) -> list[dict]:
    # Task ids and order must match engine/config.py, including the session gate:
    # a partial list would abstain for lack of coverage rather than score.
    # The repeat pair is passage + post; the loudness probe is its own task.
    ramps = ramps or [pataka] * 4
    specs = [
        ("vowel-1", "vowel", vowel),
        ("passage", "passage", passage),
        ("loud", "loud", loud if loud is not None else passage),
        ("ramp-1", "ramp", ramps[0]),
        ("ramp-2", "ramp", ramps[1]),
        ("ramp-3", "ramp", ramps[2]),
        ("ramp-4", "ramp", ramps[3]),
        ("allout", "pataka", pataka),
        ("continuation", "continuation", pataka),
        ("post", "repeat", repeat),
    ]
    out = []
    for task_id, kind, audio in specs:
        if room_db is not None:
            # A noisy room affects the whole session, not one task: the engine
            # estimates the driver's exposure from the median floor.
            audio = add_noise(audio, floor_db=room_db)
        profile = analysis.analyze(audio, SR, {"task": task_id, "taskKind": kind})
        # The click schedule travels with the record, exactly as the server sends
        # it: without it the capacity block cannot align beats to syllables.
        out.append({"taskId": task_id, "profile": profile,
                    "clicks": protocol.click_spec(config.TASK_BY_ID[task_id])})
    return out


def as_session_features(tasks: list[dict], quality: float = 1.0) -> dict:
    return {
        "excluded": False,
        "quality": quality,
        "features": assessment.merge_features(tasks),
    }


def main() -> int:
    print("voice-shift structured assessment — controlled checks\n")
    if "--models" in sys.argv:
        load_models()
    else:
        print("     (DSP only — pass --models to exercise SER/ASR)")
    passage = load_fixture()

    print("1. Healthy vs degraded speech")
    healthy = build_tasks(synth_vowel(), synth_pataka(), passage, passage)
    slow = time_stretch(passage, 1.18) * 0.72
    degraded = build_tasks(
        synth_vowel(f0=112.0, jitter=0.010, noise=0.0022),
        synth_pataka(rate=3.4),
        slow, time_stretch(slow, 1.02),
    )
    bl_h = baseline.build_baseline([as_session_features(healthy)] * 6)
    v_healthy = assessment.assess_session(healthy, {}, bl_h)
    v_degraded = assessment.assess_session(degraded, {}, bl_h)
    print(f"     healthy   score={v_healthy['score']} tier={v_healthy['tier']['label']}")
    print(f"     degraded  score={v_degraded['score']} tier={v_degraded['tier']['label']}")
    check("degraded scores lower", (v_degraded["score"] or 100) < (v_healthy["score"] or 0) - 3,
          f"{v_healthy['score']} -> {v_degraded['score']}")
    # Articulation rate is syllables per second of speech, so uniform time
    # stretching cannot move it — the slowed fixture has to come from the
    # syllable-timed task. (The stretched passage is used in check 3 instead.)
    h_ddk = healthy[7]["profile"]["features"].get("ddkRateSps", 99)
    d_ddk = degraded[7]["profile"]["features"].get("ddkRateSps", 0)
    check("degraded articulation is slower", d_ddk < h_ddk - 0.4,
          f"{h_ddk} -> {d_ddk} syl/s (pa-ta-ka)")

    print("\n2. Lombard correction (same voice, louder in a noisy room)")
    loud = passage * 1.9
    lombard_tasks = build_tasks(synth_vowel(), synth_pataka(), passage, passage,
                                loud=loud, room_db=-38.0)
    v_loud = assessment.assess_session(lombard_tasks, {}, bl_h)
    raw_level = v_loud["rawFeatures"].get("energyMeanDb")
    corr_level = v_loud["features"].get("energyMeanDb")
    print(f"     raw level {raw_level} dBFS -> corrected {corr_level} dBFS "
          f"({v_loud['lombard']['levelCorrectionDb']} dB, source={v_loud['lombard']['source']})")
    print(f"     score loud={v_loud['score']} vs quiet={v_healthy['score']}")
    check("correction applied", bool(v_loud["lombard"]["applied"]),
          f"{v_loud['lombard']['levelCorrectionDb']} dB level, "
          f"{v_loud['lombard']['f0CorrectionSt']} st pitch")
    check("loud room does not inflate the score",
          abs((v_loud["score"] or 0) - (v_healthy["score"] or 0)) < 12,
          f"delta {round((v_loud['score'] or 0) - (v_healthy['score'] or 0), 1)} points")

    print("\n3. Repeat-phrase consistency")
    stable = assessment.assess_session(healthy, {}, bl_h)
    print(f"     identical takes -> {stable['repeat']['status']} (index {stable['repeat']['index']})")
    check("identical takes are stable", stable["repeat"]["status"] == "stable",
          stable["repeat"]["note"])
    altered = build_tasks(synth_vowel(), synth_pataka(), passage, time_stretch(passage, 1.45) * 0.55)
    v_altered = assessment.assess_session(altered, {}, bl_h)
    print(f"     altered second take -> {v_altered['repeat']['status']} "
          f"(index {v_altered['repeat']['index']})")
    check("altered second take is flagged",
          v_altered["repeat"]["status"] in ("borderline", "unstable"),
          f"{sum(1 for p in v_altered['repeat']['pairs'] if p['exceeded'])} of "
          f"{len(v_altered['repeat']['pairs'])} pairs beyond MDC")

    print("\n4. Minimum detectable change")
    # Compare what the report actually compares: the merged session features.
    nudged = dict(assessment.merge_features(healthy))
    nudged["energyMeanDb"] = float(nudged.get("energyMeanDb", -25)) + 0.05
    comp = baseline.compare(nudged, bl_h)
    trivial = comp.get("energyMeanDb", {})
    check("trivial change is not flagged", not trivial.get("changed", True),
          f"delta {trivial.get('delta')} vs MDC {trivial.get('mdc')}")
    moved = dict(nudged)
    moved["energyMeanDb"] = float(nudged["energyMeanDb"]) - 9.0
    check("large change is flagged",
          baseline.compare(moved, bl_h).get("energyMeanDb", {}).get("changed", False),
          "9 dB drop exceeds MDC")

    print("\n5. Insufficient evidence")
    partial = assessment.assess_session(healthy[:2], {}, bl_h)
    check("two tasks decline to score", partial["status"] == "insufficient_evidence",
          "; ".join(partial["insufficient"]))

    print("\n6. Baseline protection")
    bad = as_session_features(degraded, quality=0.2)
    bl_mixed = baseline.build_baseline([as_session_features(healthy)] * 6 + [bad])
    check("poor-quality session excluded from baseline",
          bl_mixed["usable"] == 6 and bl_mixed["excludedQuality"] == 1,
          f"usable={bl_mixed['usable']} excludedQuality={bl_mixed['excludedQuality']}")
    check("MDC present for every baseline feature",
          all("mdc" in s for s in bl_mixed["features"].values()),
          f"{len(bl_mixed['features'])} features carry SEM/MDC")

    print("\n7. Per-check timing")
    t_healthy = np.mean([t["profile"]["timings"]["totalMs"] for t in healthy])
    print(f"     mean task analysis {t_healthy:.0f} ms "
          f"(vowel {healthy[0]['profile']['timings']['totalMs']:.0f} ms, "
          f"passage {healthy[4]['profile']['timings']['totalMs']:.0f} ms)")
    print(f"     vowel features: {sorted(healthy[0]['profile']['features'])}")
    pert = healthy[0]["profile"]["acoustic"]["perturbation"]
    check("vowel yields cycle perturbation", bool(pert.get("reliable")),
          f"jitter {pert.get('jitterPct')} %, shimmer {pert.get('shimmerPct')} %, "
          f"{pert.get('cycles')} cycles")

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {len(RESULTS) - len(failed)}/{len(RESULTS)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
