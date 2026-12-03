"""
Dimensional affect regression (arousal / dominance / valence).

Checkpoint: audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim
  - wav2vec2-large pruned to 12 transformer layers, fine-tuned on MSP-Podcast
    for continuous attribute regression.
  - Outputs ~[0,1] which the app maps onto [-1,+1] circumplex coordinates.
  - Licence: CC BY-NC-SA 4.0 -> research / non-commercial use only.

transformers>=5 removed `Wav2Vec2ForSpeechClassification`, so the regression
head is reconstructed here with the exact layer names the checkpoint ships.
"""

from __future__ import annotations

import logging
import threading
import time

import numpy as np

from . import config

log = logging.getLogger("engine.ser")


def _build_classes():
    import torch.nn as nn
    import torch as _torch
    from transformers import Wav2Vec2Model, Wav2Vec2PreTrainedModel

    class RegressionHead(nn.Module):
        def __init__(self, cfg):
            super().__init__()
            self.dense = nn.Linear(cfg.hidden_size, cfg.hidden_size)
            self.dropout = nn.Dropout(cfg.final_dropout)
            self.out_proj = nn.Linear(cfg.hidden_size, cfg.num_labels)

        def forward(self, x):
            x = self.dropout(x)
            x = _torch.tanh(self.dense(x))
            return self.out_proj(x)

    class EmotionModel(Wav2Vec2PreTrainedModel):
        # transformers>=5 finalises loading by reading `all_tied_weights_keys`
        # from the model. This checkpoint has no tied weights, so the correct
        # mapping is empty; without the attribute every load fails with
        # "'EmotionModel' object has no attribute 'all_tied_weights_keys'".
        _tied_weights_keys: list[str] = []
        all_tied_weights_keys: dict[str, str] = {}

        def __init__(self, cfg):
            super().__init__(cfg)
            self.wav2vec2 = Wav2Vec2Model(cfg)
            self.classifier = RegressionHead(cfg)
            self.num_labels = getattr(cfg, "num_labels", 3)

        def forward(self, input_values):
            hidden = self.wav2vec2(input_values)[0]
            pooled = hidden.mean(dim=1)
            return pooled, self.classifier(pooled)

    return EmotionModel


class AffectModel:
    """Lazily loaded, thread-safe, CPU-fallback dimensional affect model."""

    def __init__(self, model_id: str | None = None, device_preference: str = "auto") -> None:
        self.model_id = (model_id or config.SER_MODEL_ID)
        self.device_preference = (device_preference or "auto").lower()
        self._lock = threading.Lock()
        self._ready = False
        self._error: str | None = None
        self.device = "cpu"
        self.dtype = None
        self.load_ms = 0.0
        self.last_latency_ms = 0.0
        self._processor = None
        self._model = None
        self._torch = None

    # ------------------------------------------------------------------ state
    def status(self) -> dict:
        return {
            "id": self.model_id,
            "kind": "affect-regression",
            "license": config.SER_LICENSE,
            "latent": config.SER_LATENT,
            "ready": self._ready,
            "device": self.device,
            "dtype": str(self.dtype),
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
                import torch
                from transformers import AutoProcessor

                self._torch = torch
                use_cuda = torch.cuda.is_available() and self.device_preference != "cpu"
                self.device = "cuda" if use_cuda else "cpu"
                self.dtype = torch.float16 if use_cuda else torch.float32

                self._processor = AutoProcessor.from_pretrained(self.model_id)
                Model = _build_classes()
                model = Model.from_pretrained(self.model_id)
                model.eval()
                if use_cuda:
                    model = model.half()
                self._model = model.to(self.device)
                self._ready = True
                self.load_ms = (time.perf_counter() - t0) * 1000.0
                log.info("affect model ready on %s in %.0f ms", self.device, self.load_ms)
            except Exception as exc:  # noqa: BLE001 - surfaced through /health
                self._error = f"{type(exc).__name__}: {exc}"
                log.warning("affect model unavailable: %s", self._error)

    # --------------------------------------------------------------- inference
    def predict(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None:
        if not self._ready:
            # Same as the recogniser: load on first use rather than answering
            # None while the weights are still coming in.
            self.load()
        if not self._ready:
            return None
        torch = self._torch
        with self._lock:
            t0 = time.perf_counter()
            try:
                inputs = self._processor(audio16k, sampling_rate=config.SR, return_tensors="pt")
                x = inputs["input_values"].to(device=self.device, dtype=self.dtype)
                with torch.no_grad():
                    out = self._model(x)
                logits = out[1] if isinstance(out, tuple) else out
                raw = torch.sigmoid(logits).detach().float().cpu().numpy().reshape(-1)
            except Exception as exc:  # noqa: BLE001
                self._error = f"{type(exc).__name__}: {exc}"
                log.warning("affect inference failed: %s", self._error)
                return None
            finally:
                self.last_latency_ms = (time.perf_counter() - t0) * 1000.0

        if raw.size < 3:
            return None
        arousal, dominance, valence = (float(raw[0]), float(raw[1]), float(raw[2]))
        # MSP-Podcast heads are trained on [0,1] targets; map to circumplex axes.
        return {
            "arousal": round(arousal * 2.0 - 1.0, 4),
            "dominance": round(dominance * 2.0 - 1.0, 4),
            "valence": round(valence * 2.0 - 1.0, 4),
            "raw": [round(arousal, 4), round(dominance, 4), round(valence, 4)],
            "source": self.model_id,
            "latencyMs": round(self.last_latency_ms, 1),
        }
