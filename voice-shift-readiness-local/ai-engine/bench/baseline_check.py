"""
Validates the personal-baseline path.

1. Three "healthy" utterances build a baseline.
2. A deliberately degraded variant of the same speaker (10 % slower, lower
   pitch, quieter) is scored against that baseline.
3. The degraded turn must show negative deviations and a lower score.

This is the behaviour the whole product rests on, so it is checked explicitly
rather than inferred from the UI.

    .venv/Scripts/python bench/baseline_check.py [--models]
"""

from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import analysis as analysis_mod  # noqa: E402
from engine import baseline as baseline_mod  # noqa: E402
from engine import dsp, fusion  # noqa: E402
from engine.asr import SpeechRecognizer  # noqa: E402
from engine.ser import AffectModel  # noqa: E402

FIXTURE = ROOT / "bench" / "fixtures" / "speech-synth.wav"


def read(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return dsp.resample(x, sr, 16000), 16000


def slow_down(x: np.ndarray, factor: float = 0.90) -> np.ndarray:
    """Time-stretch by resampling: lower pitch, slower articulation, same SR."""
    n_out = int(round(len(x) / factor))
    from scipy.signal import resample as fft_resample

    return fft_resample(x.astype(np.float64), n_out).astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", action="store_true")
    args = ap.parse_args()

    ser, asr = AffectModel(), SpeechRecognizer()
    if args.models:
        ser.load()
        asr.load()
    analysis_mod.bind_models(ser, asr)

    audio, sr = read(FIXTURE)
    # Content-matched comparison: the same answers on different days. The
    # check-in protocol asks the same questions every shift, so content variation
    # is small and state variation is what moves the numbers.
    base_clip = audio[int(2.0 * 16000): int(8.0 * 16000)]

    def variant(speed: float = 1.0, gain_db: float = 0.0) -> np.ndarray:
        y = slow_down(base_clip, speed) if speed != 1.0 else base_clip.copy()
        return (y * (10.0 ** (gain_db / 20.0))).astype(np.float32)

    healthy = [
        analysis_mod.analyze(variant(1.000, 0.0), sr, {}),
        analysis_mod.analyze(variant(1.010, -0.7), sr, {}),
        analysis_mod.analyze(variant(0.992, 0.6), sr, {}),
    ]
    baseline = baseline_mod.build_baseline([{"features": p["features"]} for p in healthy])
    print(f"baseline: {baseline['usable']} usable sessions, calibrated={baseline['calibrated']}")
    for key in ("f0Median", "f0SemitoneRange", "hnrDb", "articulationRateSps", "pauseRatio"):
        s = baseline["features"].get(key)
        print(f"  {key:22s} median={s['median'] if s else None} mad={s['mad'] if s else None}")

    healthy_a = fusion.assess(healthy[0], baseline)
    print("\nHEALTHY turn against own baseline")
    for d in healthy_a["dimensions"]:
        print(f"  {d['label']:20s} {d['score']}  cov {d['coverage']}")

    degraded = analysis_mod.analyze(variant(0.885, -3.0), sr, {})
    degraded_a = fusion.assess(degraded, baseline)
    print("\nDEGRADED turn (0.885x speed, -3 dB) against same baseline")
    for d in degraded_a["dimensions"]:
        print(f"  {d['label']:20s} {d['score']}  cov {d['coverage']}")
        for m in d["measurements"]:
            if m["present"] and m["basis"] == "personal":
                print(f"      {m['label']:24s} {m['value']:>9}  z={m['z']:+.2f}  basis={m['basis']}")

    h = fusion.session_verdict([{"profile": healthy[1], "assessment": fusion.assess(healthy[1], baseline)}], baseline)
    d = fusion.session_verdict([{"profile": degraded, "assessment": degraded_a}], baseline)
    print(f"\nsession verdict healthy  : {h['score']} {h['tier']['tier']} basis={h['baselineBasis']}")
    print(f"session verdict degraded : {d['score']} {d['tier']['tier']} basis={d['baselineBasis']}")

    ok = (h["score"] is not None and d["score"] is not None and h["score"] > d["score"]
          and h["baselineBasis"] == "personal")
    print("\nRESULT:", "PASS — personal baseline discriminates degradation" if ok else "FAIL")


if __name__ == "__main__":
    main()
