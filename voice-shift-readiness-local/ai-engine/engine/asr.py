"""
Local speech recognition via faster-whisper (CTranslate2).

`small.en` is used by default: on this class of laptop GPU it transcribes a
5-second utterance in a few hundred milliseconds, which is inside the silence
window the dialogue protocol already waits for. Device selection degrades
gracefully to CPU int8, and the model itself is optional — without it the app
still scores prosody, voice quality and affect, and simply reports lower
evidence coverage.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

import numpy as np

from . import config

log = logging.getLogger("engine.asr")


def _register_torch_cuda_libs() -> None:
    """CTranslate2 needs cuBLAS/cuDNN on PATH; torch already ships them."""
    try:
        import torch

        lib = Path(torch.__file__).parent / "lib"
        if lib.is_dir():
            os.add_dll_directory(str(lib))  # type: ignore[attr-defined]
            os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
    except Exception:  # noqa: BLE001 - best effort only
        pass


class SpeechRecognizer:
    def __init__(self, model_id: str | None = None, device_preference: str = "auto") -> None:
        self._lock = threading.Lock()
        self._ready = False
        self._error: str | None = None
        self.device = "n/a"
        self.compute_type = "n/a"
        self.device_preference = (device_preference or "auto").lower()
        self.model_id = model_id or config.ASR_MODEL_ID
        self.load_ms = 0.0
        self.last_latency_ms = 0.0
        self._model = None

    def status(self) -> dict:
        return {
            "id": f"faster-whisper/{self.model_id}",
            "kind": "asr",
            "license": config.ASR_LICENSE,
            "ready": self._ready,
            "device": self.device,
            "computeType": self.compute_type,
            "loadMs": round(self.load_ms, 1),
            "lastLatencyMs": round(self.last_latency_ms, 1),
            "error": self._error,
        }

    def load(self) -> None:
        with self._lock:
            if self._ready or self._error:
                return
            t0 = time.perf_counter()
            try:
                _register_torch_cuda_libs()
                from faster_whisper import WhisperModel

                if self.device_preference == "cpu":
                    attempts = [("cpu", "int8")]
                elif self.device_preference == "cuda":
                    attempts = [("cuda", "float16")]
                else:
                    attempts = [("cuda", "float16"), ("cpu", "int8")]
                last_exc: Exception | None = None
                for device, compute in attempts:
                    try:
                        model = WhisperModel(self.model_id, device=device, compute_type=compute,
                                             download_root=str(Path(__file__).resolve().parent.parent / "models"))
                        # force a real decode so a missing CUDA lib fails here, not mid-session
                        list(model.transcribe(np.zeros(16000, dtype=np.float32), language="en", beam_size=1)[0])
                        self._model = model
                        self.device, self.compute_type = device, compute
                        self._ready = True
                        break
                    except Exception as exc:  # noqa: BLE001
                        last_exc = exc
                        log.warning("whisper %s/%s unavailable: %s", device, compute, exc)
                if not self._ready:
                    raise last_exc or RuntimeError("no whisper backend initialised")
                self.load_ms = (time.perf_counter() - t0) * 1000.0
                log.info("asr ready on %s/%s in %.0f ms", self.device, self.compute_type, self.load_ms)
            except Exception as exc:  # noqa: BLE001
                self._error = f"{type(exc).__name__}: {exc}"
                log.warning("asr unavailable: %s", self._error)

    def transcribe(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None:
        if not self._ready:
            # Loading is idempotent and locked. Waiting keeps a take from losing
            # its transcript just because it ended before the model was warm.
            self.load()
        if not self._ready:
            return None
        t0 = time.perf_counter()
        with self._lock:
            try:
                segs, info = self._model.transcribe(
                    audio16k.astype(np.float32),
                    language="en",
                    beam_size=3,
                    temperature=0.0,
                    condition_on_previous_text=False,
                    word_timestamps=True,
                    vad_filter=False,
                    no_speech_threshold=0.6,
                )
                words: list[dict] = []
                texts: list[str] = []
                probs: list[float] = []
                for s in segs:
                    if s.no_speech_prob is not None and s.no_speech_prob > 0.6:
                        continue
                    if s.avg_logprob is not None and s.avg_logprob < -1.2:
                        continue
                    if s.text.strip():
                        texts.append(s.text.strip())
                        probs.append(float(np.exp(s.avg_logprob)) if s.avg_logprob is not None else 0.5)
                    for w in (s.words or []):
                        words.append({"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3),
                                      "p": round(float(w.probability or 0.0), 3)})
            except Exception as exc:  # noqa: BLE001
                self._error = f"{type(exc).__name__}: {exc}"
                log.warning("asr inference failed: %s", self._error)
                return None
            finally:
                self.last_latency_ms = (time.perf_counter() - t0) * 1000.0

        text = " ".join(texts).strip()
        if not text:
            return {"text": "", "words": [], "confidence": 0.0, "empty": True,
                    "engine": f"faster-whisper/{self.model_id}", "latencyMs": round(self.last_latency_ms, 1)}
        return {
            "text": text,
            "words": words,
            "confidence": round(float(np.mean(probs)) if probs else 0.6, 3),
            "engine": f"faster-whisper/{self.model_id}",
            "device": self.device,
            "latencyMs": round(self.last_latency_ms, 1),
        }
