"""Stage-by-stage timing and level diagnostics for the DSP pipeline."""

from __future__ import annotations

import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import dsp  # noqa: E402

FIXTURE = ROOT / "bench" / "fixtures" / "speech-synth.wav"


def read(path: Path):
    with wave.open(str(path), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr, width


def step(name, fn):
    t = time.perf_counter()
    out = fn()
    print(f"{name:28s} {(time.perf_counter() - t) * 1000:9.1f} ms")
    return out


x, sr, width = read(FIXTURE)
print(f"file: {FIXTURE.name}  {len(x) / sr:.2f}s @ {sr} Hz  width {width * 8}-bit")
print(f"raw rms            {dsp.to_db(dsp.rms(x)):8.2f} dBFS   peak {np.max(np.abs(x)):.4f}")

y = step("resample->16k", lambda: dsp.resample(x, sr, 16000))
print(f"resampled rms      {dsp.to_db(dsp.rms(y)):8.2f} dBFS   n={len(y)}")

z = step("bandpass", lambda: dsp.bandpass(y, 16000, 60.0, 7600.0))
print(f"bandpassed rms     {dsp.to_db(dsp.rms(z)):8.2f} dBFS")

vad = step("voice_activity", lambda: dsp.voice_activity(z, 16000))
print(f"frames {vad['n']}  floor {vad['noise_floor_db']:.1f} dB  coverage {vad['mask'].mean():.3f}")
segs = step("segments", lambda: dsp.segments(vad['mask'], vad['hop_s']))
print(f"segments {len(segs)}  speech {sum(b - a for a, b in segs):.2f}s")

pitch = step("pitch_track", lambda: dsp.pitch_track(z, 16000, 0.040, 0.010))
print(f"voiced frames {pitch['voiced'].sum()} / {len(pitch['voiced'])}")
fv = pitch['f0'][pitch['voiced']]
if fv.size:
    print(f"f0 median {np.median(fv):.1f} Hz  p05 {np.percentile(fv, 5):.1f}  p95 {np.percentile(fv, 95):.1f}")

vq = step("voice_quality", lambda: dsp.voice_quality(z, 16000, pitch))
print("voice quality", vq)

spec = step("spectral_features", lambda: dsp.spectral_features(z, 16000, vad['mask'], vad['hop_s']))
print("spectral", {k: v for k, v in spec.items() if k not in ('mfccMean', 'mfccStd')})

en = step("energy_stats", lambda: dsp.energy_stats(z, 16000, vad['mask'], vad['hop_s']))
print("energy", en)

q = step("quality_audit", lambda: dsp.quality_audit(z, 16000, vad))
print("quality", q)

print("\ndb distribution (percentiles):",
      [round(float(np.percentile(vad['db'], p)), 1) for p in (1, 5, 12, 25, 50, 75, 95)])

# --- full analyze() twice: separates first-call warm-up from steady state
from engine import analysis  # noqa: E402

for run in (1, 2):
    t = time.perf_counter()
    prof = analysis.analyze(y, 16000, {"onsetLatencyMs": 700})
    print(f"analyze run {run}: {(time.perf_counter() - t) * 1000:8.1f} ms  "
          f"(dsp {prof['timings']['dspMs']} / affect {prof['timings']['affectMs']} / asr {prof['timings']['asrMs']})")
