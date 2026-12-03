"""
Smoke test for the analysis pipeline.

Usage:
    .venv/Scripts/python bench/smoke.py                 # DSP only
    .venv/Scripts/python bench/smoke.py --models        # DSP + affect + ASR

Prints the feature vector, the five dimension scores and the fused verdict for
the bundled fixture, so a change to any threshold can be checked in one command.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import analysis as analysis_mod  # noqa: E402
from engine import fusion  # noqa: E402
from engine.asr import SpeechRecognizer  # noqa: E402
from engine.ser import AffectModel  # noqa: E402

FIXTURE = ROOT / "bench" / "fixtures" / "speech-synth.wav"


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        width = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise SystemExit(f"expected 16-bit wav, got {width * 8}-bit")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", action="store_true")
    ap.add_argument("--audio", default=str(FIXTURE))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    ser, asr = AffectModel(), SpeechRecognizer()
    if args.models:
        print("loading models…", flush=True)
        ser.load()
        asr.load()
        print("ser:", ser.status())
        print("asr:", asr.status())
    analysis_mod.bind_models(ser, asr)

    audio, sr = read_wav(Path(args.audio))
    print(f"audio {args.audio}: {len(audio) / sr:.2f}s @ {sr} Hz", flush=True)

    t0 = time.perf_counter()
    profile = analysis_mod.analyze(audio, sr, {"onsetLatencyMs": 780})
    elapsed = (time.perf_counter() - t0) * 1000
    assess = fusion.assess(profile, None)
    verdict = fusion.session_verdict([{"profile": profile, "assessment": assess}], None)

    print(f"analysed in {elapsed:.0f} ms (dsp {profile['timings']['dspMs']} / "
          f"affect {profile['timings']['affectMs']} / asr {profile['timings']['asrMs']})")
    t = profile.get("transcript")
    print(f"transcript: {t['text'] if t else '(none)'}")
    print(f"words: {len((t or {}).get('words') or [])}  asr confidence {(t or {}).get('confidence')}")
    print("\nfeatures")
    for k, v in profile["features"].items():
        print(f"  {k:24s} {v}")
    print("\ndimensions")
    for d in assess["dimensions"]:
        print(f"  {d['label']:22s} {str(d['score']):>7s}  weight {d['weight']:.2f}  coverage {d['coverage']:.2f}")
    print("\ncongruence:", assess["congruence"]["status"], "-", assess["congruence"]["rationale"])
    print("quality:", profile["acoustic"]["quality"])
    print("flags:", assess["flags"])
    print("\nverdict")
    for k in ("status", "score", "confidence", "coverage", "agreement"):
        print(f"  {k:12s} {verdict[k]}")
    print(f"  tier         {verdict['tier']['label']} ({verdict['tier']['tier']})")
    print(f"  insufficient {verdict['insufficient']}")
    for r in verdict["recommendations"]:
        print(f"  - {r['label']}")

    if args.json:
        print("JSON " + json.dumps({"profile": profile, "assessment": assess, "verdict": verdict}))


if __name__ == "__main__":
    main()
