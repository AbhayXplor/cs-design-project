"""
End-to-end check of the Live transport through the real task path.

Simulates the browser: pushes the fixture into a Live session as 20 ms frames at
real-time pace (exactly what `MicCapture` does), then runs the same
`analysis.analyze()` the assessment endpoint runs, with the streamed payloads as
the preset. Prints what came from the session, what fell back to batch, and the
resulting profile.

Run:  .venv/Scripts/python bench/live_task_check.py
"""

from __future__ import annotations

import os
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine import analysis, config  # noqa: E402
from engine.providers.gemini import GeminiProvider  # noqa: E402
from engine.providers.live import as_instruments  # noqa: E402

FIXTURE = ROOT / "bench" / "fixtures" / "passage.wav"
FRAME = 320  # 20 ms @ 16 kHz, the recorder's frame size


def key() -> str:
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if os.environ.get(name):
            return os.environ[name].strip()
    raise SystemExit("no GEMINI_API_KEY in the environment")


def load_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        from math import gcd

        from scipy.signal import resample_poly

        g = gcd(int(sr), 16000)
        x = resample_poly(x, 16000 // g, int(sr) // g).astype(np.float32)
    return x


def main() -> None:
    audio = load_16k(FIXTURE)
    settings = dict(config.PROVIDERS["gemini"])
    settings["live"] = True
    settings["liveModel"] = settings.get("liveModel") or ""
    provider = GeminiProvider(settings, api_key=key())

    print(f"fixture: {audio.size / 16000.0:.2f}s @16k mono")
    model = provider.live_model()
    print(f"resolved live model: {model}")

    session = provider.stream({"task": "passage", "taskKind": "passage"})
    if session is None:
        raise SystemExit("provider did not open a live session")

    t0 = time.perf_counter()
    for i in range(0, audio.size, FRAME):
        session.push(audio[i : i + FRAME])
        time.sleep(FRAME / 16000.0)
    push_done = time.perf_counter()
    print(f"streamed {audio.size / 16000.0:.2f}s of audio in {push_done - t0:.2f}s (real time)")

    result = session.finish()
    tail = time.perf_counter() - push_done
    print(f"tail after last frame: {tail * 1000:.0f}ms")
    print(f"model: {session.model} | error: {session.error}")
    print(f"attempts: {session.attempts}")
    print(f"messages: {session.messages} | kinds: {session.debug} | sent={session.sent_chunks} chunks, {session._bytes} bytes")
    print(f"ready={session._ready.is_set()} drained={session._drained} events={len(session.events)}")
    if not result:
        print("NO RESULT — batch fallback would run for both instruments")
        return

    print(f"engine:  {result['engine']}")
    print(f"text:    {result['text'][:200]!r}")
    print(f"affect:  {result['affect']}")
    print(f"error:   {result['error']}")
    print(f"segments: {result.get('segments')} | latency {result.get('latencyMs')}ms")

    preset = as_instruments(result)
    print(f"preset instruments: {sorted(preset)}")
    ctx = {"task": "passage", "taskKind": "passage", "onsetLatencyMs": None, "clicks": None}
    if preset:
        ctx["preset"] = preset

    started = time.perf_counter()
    profile = analysis.analyze(audio, 16000, ctx)
    elapsed = (time.perf_counter() - started) * 1000.0

    print(f"\nanalysis total: {elapsed:.0f}ms  (dsp {profile['timings']['dspMs']}ms, "
          f"affect {profile['timings']['affectMs']}ms, asr {profile['timings']['asrMs']}ms)")
    print(f"provider block: {profile['provider']}")
    print(f"transcript engine: {(profile['transcript'] or {}).get('engine')}")
    print(f"affect source:     {(profile['affect'] or {}).get('source')}")
    keys = ["speechRateSps", "articulationRateSps", "pauseRatio", "f0Median", "f0SemitoneRange",
            "hnrDb", "arousal", "valence", "dominance", "stressIndex", "fillerRate", "lexicalPolarity"]
    print("features:", {k: profile["features"].get(k) for k in keys})
    print("flags:", profile["flags"])

    if "--compare" in sys.argv:
        # The same audio through the batch instruments. Every DSP-derived feature
        # must be identical: only the two model instruments are allowed to differ.
        batch = {
            "affect": provider.affect().predict(audio),
            "asr": provider.asr().transcribe(audio),
            "provider": "gemini",
        }
        batch_ctx = {k: v for k, v in ctx.items() if k != "preset"}
        batch_ctx["preset"] = batch
        batch_profile = analysis.analyze(audio, 16000, batch_ctx)

        dsp_keys = [k for k in set(profile["features"]) | set(batch_profile["features"])
                    if k not in ("arousal", "valence", "dominance", "stressIndex",
                                 "speechRateSps", "articulationRateSps", "fillerRate",
                                 "lexicalPolarity")]
        diffs = {k: (profile["features"].get(k), batch_profile["features"].get(k))
                 for k in sorted(dsp_keys) if profile["features"].get(k) != batch_profile["features"].get(k)}
        print(f"\nparity over {len(dsp_keys)} DSP features: {len(diffs)} differ")
        for k, pair in diffs.items():
            print(f"  {k}: live={pair[0]} batch={pair[1]}")
        print("batch text:  ", repr((batch_profile["transcript"] or {}).get("text", "")[:120]))
        print("batch affect:", batch_profile["affect"] and
              {k: batch_profile["affect"].get(k) for k in ("arousal", "dominance", "valence")})
        print("batch timings:", batch_profile["timings"])


if __name__ == "__main__":
    main()
