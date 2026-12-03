"""
Provider contracts.

A provider owns one affect instrument and one ASR instrument. Both are lazy,
thread-safe and report their own status, because the UI has always shown model
state as data rather than hiding it. Returning None from an instrument call is
part of the contract: the pipeline degrades to DSP-only evidence and lowers
coverage instead of failing the assessment.
"""

from __future__ import annotations

import hashlib
import io
import wave
from typing import Protocol, runtime_checkable

import numpy as np


# --------------------------------------------------------------------- audio
def to_wav_bytes(audio: np.ndarray, sr: int) -> bytes:
    """16-bit mono WAV for providers that take a container rather than PCM."""
    x = np.asarray(audio, dtype=np.float32).reshape(-1)
    pcm = np.clip(x, -1.0, 1.0)
    pcm16 = (pcm * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm16.tobytes())
    return buf.getvalue()


def audio_digest(audio: np.ndarray) -> str:
    """Stable cache key for a recording (used to answer two instruments once)."""
    x = np.asarray(audio, dtype=np.float32).reshape(-1)
    h = hashlib.sha1()
    h.update(str(x.size).encode("ascii"))
    h.update(np.ascontiguousarray(x).tobytes())
    return h.hexdigest()


# ----------------------------------------------------------------- contracts
@runtime_checkable
class Instrument(Protocol):
    def status(self) -> dict: ...

    def load(self) -> None: ...


@runtime_checkable
class AffectInstrument(Instrument, Protocol):
    def predict(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None: ...


@runtime_checkable
class AsrInstrument(Instrument, Protocol):
    def transcribe(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None: ...


@runtime_checkable
class Provider(Protocol):
    id: str

    def load(self) -> None: ...

    def statuses(self) -> list[dict]: ...

    def describe(self) -> dict: ...

    def affect(self) -> AffectInstrument: ...

    def asr(self) -> AsrInstrument: ...


class ProviderError(RuntimeError):
    """A provider failed in a way the user can act on (key, model, quota)."""


def clamp(value: float, lo: float, hi: float) -> float:
    return float(max(lo, min(hi, value)))
