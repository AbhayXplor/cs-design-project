"""
Model providers.

The analysis pipeline consumes two *instruments* and nothing else:

    affect    audio16k -> {arousal, dominance, valence, ...}   (or None)
    asr       audio16k -> {text, words, confidence, ...}       (or None)

Everything acoustic (F0, jitter, HNR, CPP, onsets, pacing, quality) and every
number that follows it (baseline, deviation, capacity, fusion, tiers) is
computed locally and is provider-independent. Only these two instruments are
swappable, which is what keeps the verdict comparable across providers.

Providers shipped:
  local   in-process wav2vec2 affect regression + faster-whisper ASR
  gemini  Google Gemini API (one audio call returns both)
"""

from .registry import ROUTER, Router  # noqa: F401
