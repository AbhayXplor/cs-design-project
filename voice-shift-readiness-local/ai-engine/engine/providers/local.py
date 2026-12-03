"""
Local provider: the in-process models this project already shipped.

Nothing about their behaviour changes here; the wrapper only adds the provider
identity and lets the model ids / device be configured from the UI instead of
being edited in source.
"""

from __future__ import annotations

import logging

import numpy as np

from ..asr import SpeechRecognizer
from ..ser import AffectModel

log = logging.getLogger("engine.providers.local")


class _LocalAffect:
    def __init__(self, model: AffectModel) -> None:
        self._m = model

    def status(self) -> dict:
        return {**self._m.status(), "provider": "local"}

    def load(self) -> None:
        self._m.load()

    def predict(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None:
        # `predict` answers None until the weights are in memory, which used to
        # cost the early tasks their affect when a check-in started before the
        # model finished loading (right after launch, or right after switching
        # provider). Loading is idempotent and locked, so wait for it instead.
        if not self._m.status().get("ready"):
            self._m.load()
        return self._m.predict(audio16k)


class _LocalAsr:
    def __init__(self, model: SpeechRecognizer) -> None:
        self._m = model

    def status(self) -> dict:
        return {**self._m.status(), "provider": "local"}

    def load(self) -> None:
        self._m.load()

    def transcribe(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None:
        # Same as affect: a task must not be read without its transcript just
        # because the recogniser was still warming up.
        if not self._m.status().get("ready"):
            self._m.load()
        return self._m.transcribe(audio16k)


class LocalProvider:
    id = "local"

    def __init__(self, settings: dict) -> None:
        cfg = dict(settings or {})
        self.settings = cfg
        device = (cfg.get("device") or "auto").strip().lower()
        self._affect_model = AffectModel(
            model_id=(cfg.get("affectModel") or "").strip() or None,
            device_preference=device,
        )
        self._asr_model = SpeechRecognizer(
            model_id=(cfg.get("asrModel") or "").strip() or None,
            device_preference=device,
        )
        self._affect = _LocalAffect(self._affect_model)
        self._asr = _LocalAsr(self._asr_model)

    def load(self) -> None:
        self._affect_model.load()
        self._asr_model.load()

    def statuses(self) -> list[dict]:
        return [self._affect.status(), self._asr.status()]

    def describe(self) -> dict:
        affect = self._affect_model.status()
        asr = self._asr_model.status()
        ready = bool(affect.get("ready") or asr.get("ready"))
        model = affect.get("id") if affect.get("ready") else asr.get("id")
        return {
            "active": self.id,
            "label": "Local model",
            "model": model or "",
            "ready": ready,
            "detail": f"{'affect + asr' if affect.get('ready') and asr.get('ready') else 'partially loaded'} · in-process",
            "error": affect.get("error") or asr.get("error"),
            "cloud": False,
        }

    def affect(self):
        return self._affect

    def asr(self):
        return self._asr

    def test_connection(self) -> dict:
        """Load both models for real and report what happened."""
        self.load()
        affect = self._affect_model.status()
        asr = self._asr_model.status()
        ok = bool(affect.get("ready") or asr.get("ready"))
        message = "Both models loaded." if affect.get("ready") and asr.get("ready") else (
            "Only one model loaded." if ok else "Neither model could load."
        )
        errors = " ".join(str(x) for x in (affect.get("error"), asr.get("error")) if x)
        return {
            "ok": ok,
            "latencyMs": round(max(float(affect.get("loadMs") or 0.0), float(asr.get("loadMs") or 0.0)), 1),
            "message": f"{message} {errors}".strip(),
            "affectReady": bool(affect.get("ready")),
            "asrReady": bool(asr.get("ready")),
        }
