"""
Microphone and level-handling checks.

The complaint these answer: "it says I am speaking too quietly when I am
speaking loudly". Two independent causes were possible -

  1. the live status compared absolute dBFS with a fixed -44 dB cut, so a
     correct voice into a low-gain input was called quiet; and
  2. the level was averaged over the last 0.5 s, which in a paced run is mostly
     the silence between syllables.

Both are properties of the code, not of the driver, so both are testable here
without a real microphone: the same synthetic voice is fed to the recorder at
two input gains and through a burst train with gaps.

    PYTHONIOENCODING=utf-8 .venv/Scripts/python bench/mic_check.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import config  # noqa: E402
from engine.server import TaskRecorder  # noqa: E402

SR = 16_000
FRAME = int(SR * 0.020)
CHECKS: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def voice(seconds: float, level_db: float, f0: float = 118.0) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    x = np.zeros_like(t)
    for k in range(1, 24):
        if k * f0 > 7000:
            break
        x += (1.0 / k) * np.sin(2 * np.pi * k * f0 * t)
    x *= 10 ** (level_db / 20.0) / max(1e-9, np.sqrt(np.mean(x ** 2)))
    return x.astype(np.float32)


def pataka(seconds: float, level_db: float, rate: float = 4.0) -> np.ndarray:
    """Bursts with real gaps: the case that broke the 0.5 s averaging."""
    rng = np.random.default_rng(4)
    x = np.zeros(int(seconds * SR), dtype=np.float32)
    t = 0.3
    while t < seconds - 0.1:
        i = int(t * SR)
        n = int(0.055 * SR)
        env = np.exp(-np.linspace(0, 5, n))
        seg = (rng.normal(0, 1, n) * env).astype(np.float32)
        seg *= 10 ** (level_db / 20.0) / max(1e-9, float(np.sqrt(np.mean(seg ** 2))))
        j = min(len(x), i + n)
        x[i:j] += seg[: j - i]
        t += 1.0 / rate
    x += np.random.default_rng(5).normal(0, 10 ** (-62 / 20.0), len(x)).astype(np.float32)
    return x


def run(task_id: str, audio: np.ndarray, room: np.ndarray | None = None) -> dict:
    rec = TaskRecorder(send=lambda evt: None)
    rec.begin(task_id)
    events: list[dict] = []
    if room is not None:
        audio = audio + room[: len(audio)]
    # A second of room after the take: the vowel ends on silence, and without it
    # the recorder is still waiting for the end of the utterance when the audio
    # runs out.
    audio = np.concatenate([audio, np.zeros(int(SR * 1.0), dtype=np.float32)])
    pcm = np.clip(audio, -1.0, 1.0)
    for start in range(0, len(pcm) - FRAME, FRAME):
        chunk = (pcm[start:start + FRAME] * 32767.0).astype("<i2").tobytes()
        events.extend(rec.feed(chunk))
    captures = [e for e in events if e["type"] == "capture"]
    analysed = [e for e in events if e["type"] == "__analyse__"]
    return {
        "captures": captures,
        "analysed": analysed,
        "voicing": [e for e in events if e["type"] == "voicing"],
        "speechMs": rec.speech_ms,
        "floorDb": rec.floor_db,
    }


print("voice-shift microphone handling — synthetic input checks\n")

# ---------------------------------------------------------- 1. input gain
# Same voice, two input gains 22 dB apart. Both must be usable: -52 dBFS is a
# perfectly clean digital signal, it is just a quieter recording.
loud_in = run("vowel-1", voice(4.0, -30.0))
quiet_in = run("vowel-1", voice(4.0, -52.0))
record("normal-gain voice is accepted", bool(loud_in["analysed"]) and loud_in["speechMs"] > 2500,
       f"speech {loud_in['speechMs']} ms, floor {loud_in['floorDb']:.0f} dB")
record("low-gain voice is not called quiet",
       bool(quiet_in["voicing"]) and "quiet" not in {c["status"] for c in quiet_in["captures"]},
       f"speech {quiet_in['speechMs']} ms, statuses "
       f"{sorted({c['status'] for c in quiet_in['captures']})}")
record("low-gain take is still analysed",
       bool(quiet_in["analysed"]) and quiet_in["speechMs"] > 2500,
       f"{len(quiet_in['analysed'])} analysis trigger(s)")

# ------------------------------------------------- 2. speech in a burst train
# Gaps between syllables mean a short averaging window is mostly silence.
paced = run("ramp-2", pataka(8.0, -40.0))
record("paced bursts are not called quiet",
       "quiet" not in {c["status"] for c in paced["captures"]},
       f"statuses {sorted({c['status'] for c in paced['captures']})}, "
       f"speech {paced['speechMs']} ms")

# --------------------------------------------------------- 3. a noisy room
# Speech 10 dB above a loud floor: usable, but it must be reported as noisy
# rather than as a quiet driver.
rng = np.random.default_rng(9)
room = rng.normal(0, 10 ** (-42 / 20.0), int(6 * SR)).astype(np.float32)
noisy = run("vowel-1", voice(4.0, -30.0), room=room)
statuses = {c["status"] for c in noisy["captures"]}
record("loud room is not reported as a quiet voice",
       "quiet" not in statuses and bool(noisy["voicing"]),
       f"statuses {sorted(statuses)}, speech {noisy['speechMs']} ms")

# ------------------------------------------------------------- 4. silence
silent = run("vowel-1", np.zeros(int(3 * SR), dtype=np.float32))
silent_statuses = {c["status"] for c in silent["captures"]}
record("silence never reports good",
       silent_statuses.issubset({"waiting", "quiet"}),
       f"statuses {sorted(silent_statuses)}")

failed = [c for c in CHECKS if not c[1]]
print()
if failed:
    print(f"RESULT: FAIL — {len(failed)}/{len(CHECKS)} checks failed")
    for name, _, detail in failed:
        print(f"  - {name}: {detail}")
    raise SystemExit(1)
print(f"RESULT: PASS — {len(CHECKS)}/{len(CHECKS)} microphone checks")
