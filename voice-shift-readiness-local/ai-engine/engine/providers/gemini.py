"""
Google Gemini provider.

One audio call answers both instruments, because Gemini measures the recording
once: it returns the transcript with word timings *and* the three continuous
affect attributes in the same structured JSON object. The result is cached per
recording so the pipeline's `affect` + `asr` pair costs exactly one request.

Transport is the documented REST surface (`:generateContent`, or
`:streamGenerateContent?alt=sse` when streaming is enabled) over `requests`,
which the engine already depends on. The model id, base URL, extra headers and
generation parameters all come from provider settings — nothing about the
deployment (model name, key, gateway) is compiled in.

Affect convention matches the local model exactly: arousal / dominance /
valence on [-1, +1] circumplex axes, so fusion, stress index and every
downstream number are unchanged by the swap.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import threading
import time
from typing import Any

import numpy as np
import requests

from .base import ProviderError, audio_digest, clamp, to_wav_bytes
from .live import GeminiLiveSession, websocket_url
from .ratelimit import RateLimiter

log = logging.getLogger("engine.providers.gemini")

RETRY_STATUS = {408, 429, 500, 502, 503, 504}

# Names that cannot serve this pipeline: image/audio-out models reject or ignore
# audio input, embeddings return vectors, and transcription-only models do not
# rate affect. Everything else in the live list is fair game, and the ranking
# below prefers stable Flash-class chat models.
_EXCLUDED = (
    "tts", "image", "embed", "lyria", "banana", "robotics", "live", "gemma",
    "transcribe", "native-audio", "computer-use", "deep-research", "aqa", "veo", "imagen",
)
_VERSION = re.compile(r"(\d+)(?:[.\-](\d+))?")

# Live sessions can only be analysed by a conversational bidi model: the
# transcription models answer with text and no tool call, the translation model
# rewrites the audio, and the extended-thinking variant requires asynchronous
# tool declarations this pipeline does not use.
_LIVE_EXCLUDED = ("transcribe", "translate", "robotics", "genie", "native-audio", "extended-thinking")
FATAL_HINTS = {
    400: "Gemini rejected the request. Check the model id and generation parameters in provider settings.",
    401: "Gemini authentication failed (401). The API key was rejected.",
    403: "Gemini authentication failed (403). The key is valid but not authorised for this model or API.",
    404: "Gemini could not find that model (404). Fetch the model list and pick one that supports generateContent.",
    429: "Gemini quota or rate limit reached (429). Wait, or switch model in provider settings.",
}

# The instrument prompt. It states the measurement convention rather than
# asking for an opinion, because every value it returns is used as a number.
SYSTEM_INSTRUCTION = (
    "You are an acoustic measurement instrument inside a voice-readiness pipeline. "
    "You never converse, advise, diagnose or add commentary. "
    "You transcribe exactly what is audible, and you rate the speaker's vocal affect "
    "from prosody only. You answer with a single JSON object matching the schema, "
    "with no markdown and no extra text."
)

USER_PROMPT = (
    "This is one short recording of a single speaker.\n"
    "1. Transcribe the speech verbatim. Keep disfluencies (um, uh, er) as words. "
    "Do not add punctuation that changes word content, and do not clean up grammar.\n"
    "2. For every word give start and end in seconds from the beginning of the audio, "
    "and a per-word confidence p in [0,1]. Timings must increase monotonically.\n"
    "3. Rate the speaker's voice on three continuous attributes, judged from prosody "
    "(pitch range, level, tempo, tension, spectral quality) and NOT from the meaning of "
    "the words. Use the full scale:\n"
    "   arousal   -1 = flat, low-energy, slow and monotone ... +1 = highly activated, "
    "loud, fast, wide pitch movement\n"
    "   dominance -1 = hesitant, soft, retreating ... +1 = assured, projected, steady\n"
    "   valence   -1 = strained, distressed, negative timbre ... +1 = relaxed, warm, "
    "positive timbre\n"
    "   0 is a neutral, ordinary speaking voice.\n"
    "4. affectConfidence in [0,1] is how confident you are in those three ratings given "
    "the audio quality and amount of speech.\n"
    "5. notes: at most one short sentence, only about audio problems (clipping, noise, "
    "almost no speech). Empty string when the audio is clean."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "transcript": {"type": "STRING"},
        "words": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "w": {"type": "STRING"},
                    "start": {"type": "NUMBER"},
                    "end": {"type": "NUMBER"},
                    "p": {"type": "NUMBER"},
                },
                "required": ["w", "start", "end"],
            },
        },
        "confidence": {"type": "NUMBER"},
        "arousal": {"type": "NUMBER"},
        "dominance": {"type": "NUMBER"},
        "valence": {"type": "NUMBER"},
        "affectConfidence": {"type": "NUMBER"},
        "notes": {"type": "STRING"},
    },
    "required": ["transcript", "words", "confidence", "arousal", "dominance", "valence"],
}


class _Cache:
    """One-entry result cache keyed by recording digest."""

    def __init__(self, ttl_s: float = 180.0) -> None:
        self.ttl_s = ttl_s
        self._lock = threading.Lock()
        self._key: str | None = None
        self._at = 0.0
        self._value: dict | None = None

    def get(self, key: str) -> dict | None:
        with self._lock:
            if self._key == key and (time.time() - self._at) < self.ttl_s:
                return self._value
            return None

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self._key = key
            self._at = time.time()
            self._value = value


class GeminiProvider:
    id = "gemini"

    def __init__(self, settings: dict, api_key: str | None = None) -> None:
        self.settings = dict(settings or {})
        self._api_key = (api_key or self.settings.get("apiKey") or "").strip()
        self._lock = threading.Lock()
        self._call_lock = threading.Lock()
        self._cache = _Cache()
        self.model = (self.settings.get("model") or "").strip()
        self._resolved_model: str | None = None
        self.last_error: str | None = None
        self.last_latency_ms = 0.0
        self.requests_made = 0
        self._live_model: str | None = None
        self._live_models: list[str] | None = None
        self.limiter = RateLimiter(
            limit=int(self.settings.get("rateLimitCalls") or 3),
            window=float(self.settings.get("rateLimitWindowSec") or 60.0),
        )
        self._affect = _GeminiAffect(self)
        self._asr = _GeminiAsr(self)

    # ------------------------------------------------------------------ config
    @property
    def base_url(self) -> str:
        return (self.settings.get("baseUrl") or "https://generativelanguage.googleapis.com").rstrip("/")

    @property
    def api_version(self) -> str:
        return (self.settings.get("apiVersion") or "v1beta").strip("/")

    @property
    def timeout_s(self) -> float:
        try:
            return float(self.settings.get("timeoutSec") or 60.0)
        except (TypeError, ValueError):
            return 60.0

    def _headers(self) -> dict:
        headers = {
            "content-type": "application/json",
            "x-goog-api-key": self._api_key,
            "user-agent": "shift-note-engine/2.1",
        }
        extra = self.settings.get("headers") or {}
        if isinstance(extra, dict):
            for key, value in extra.items():
                if isinstance(key, str) and isinstance(value, (str, int, float)):
                    headers[key] = str(value)
        return headers

    def _url(self, verb: str, model: str | None = None, sse: bool = False) -> str:
        base = self.base_url
        if base.endswith("/" + self.api_version):
            prefix = base
        else:
            prefix = f"{base}/{self.api_version}"
        name = model or self._model_name()
        if not name.startswith("models/"):
            name = f"models/{name}"
        url = f"{prefix}/{name}:{verb}"
        return url + ("?alt=sse" if sse else "")

    def _model_name(self) -> str:
        with self._lock:
            if self._resolved_model:
                return self._resolved_model
        if self.model:
            name = self.model.split("/")[-1] if self.model.startswith("models/") else self.model
            with self._lock:
                self._resolved_model = name
            return name
        # No model configured: ask the API which audio-capable model to use.
        resolved = self._pick_default_model()
        with self._lock:
            self._resolved_model = resolved
        return resolved

    def _pick_default_model(self) -> str:
        """Choose from the key's live model list instead of hardcoding a name.

        The ranking prefers a stable (non-preview) Flash-class chat model at the
        highest version, because those accept audio input and answer in the
        latency budget a nine-second task allows. Image, speech-synthesis,
        embedding, music and transcription-only models are excluded: they either
        reject audio or cannot produce the affect rating.
        """
        models = self.list_models()
        usable = [m for m in models if "generateContent" in (m.get("methods") or [])]
        if not usable:
            raise ProviderError(
                "Gemini returned no model that supports generateContent for this key. "
                "Set a model id in provider settings."
            )
        candidates = [m["name"] for m in usable if not any(b in m["name"].lower() for b in _EXCLUDED)]
        pool = candidates or [m["name"] for m in usable]
        preferred = [str(p).lower() for p in (self.settings.get("preferredModels") or ["flash"])]

        def rank(name: str) -> tuple:
            low = name.lower()
            match = _VERSION.search(low)
            version = float(f"{match.group(1)}.{match.group(2) or 0}") if match else 0.0
            family = 1 if any(tok in low for tok in preferred) else 0
            stable = 0 if ("preview" in low or "exp" in low) else 1
            return (family, stable, version, -len(name))

        return sorted(pool, key=rank, reverse=True)[0]

    # ------------------------------------------------------------------- state
    def statuses(self) -> list[dict]:
        ready = bool(self._api_key) and not self.last_error
        model = self._resolved_model or self.model or "auto"
        return [
            {
                "id": f"gemini/{model}",
                "kind": "affect-regression",
                "license": "Google Gemini API terms of service",
                "latent": "3 continuous attributes: arousal, dominance, valence on [-1,+1]",
                "ready": ready,
                "device": "cloud",
                "dtype": "remote",
                "loadMs": 0.0,
                "lastLatencyMs": round(self.last_latency_ms, 1),
                "error": self.last_error or (None if self._api_key else "no Gemini API key configured"),
                "provider": "gemini",
            },
            {
                "id": f"gemini/{model}",
                "kind": "asr",
                "license": "Google Gemini API terms of service",
                "ready": ready,
                "device": "cloud",
                "computeType": "remote",
                "loadMs": 0.0,
                "lastLatencyMs": round(self.last_latency_ms, 1),
                "error": self.last_error or (None if self._api_key else "no Gemini API key configured"),
                "provider": "gemini",
            },
        ]

    def describe(self) -> dict:
        return {
            "active": self.id,
            "label": "Gemini",
            "model": self._resolved_model or self.model or "",
            "ready": bool(self._api_key),
            "detail": (
                (
                    "live conversation: the transcript and affect stream as each turn "
                    "closes; the calibration protocol uses batch instead"
                    if self.live_enabled
                    else "one audio call per recording: transcript, word timings and affect"
                )
                if self._api_key
                else "no API key configured"
            ),
            "error": self.last_error,
            "cloud": True,
            "live": self.live_enabled,
            "rate": self.limiter.state(),
        }

    def load(self) -> None:
        """Nothing to warm: the model lives behind the API. Validates config only."""
        if not self._api_key:
            self.last_error = "no Gemini API key configured — add one in provider settings or set GEMINI_API_KEY"
            return
        self.last_error = None
        log.info("gemini provider ready (model=%s)", self.model or "auto")

    def affect(self):
        return self._affect

    def asr(self):
        return self._asr

    # -------------------------------------------------------------------- live
    @property
    def live_enabled(self) -> bool:
        return bool(self.settings.get("live", True))

    def live_model(self) -> str:
        """The Live model id, from settings or the key's own bidi model list."""
        with self._lock:
            if self._live_model:
                return self._live_model
        configured = (self.settings.get("liveModel") or "").strip()
        name = configured.split("/")[-1] if configured else self._pick_live_model()
        with self._lock:
            self._live_model = name
        return name

    def live_models(self) -> list[str]:
        """The Live chain: configured primary first, then ranked backups.

        One provider call opens the session for the whole check-in, so a single
        failed model used to cost the entire assessment. Each entry is tried in
        order and every attempt takes a slot from the shared call budget.
        """
        with self._lock:
            if self._live_models:
                return list(self._live_models)

        configured = (self.settings.get("liveModel") or "").strip()
        chain: list[str] = []
        if configured:
            chain.append(configured.split("/")[-1])

        explicit = self.settings.get("liveFallbacks")
        if isinstance(explicit, list):
            chain.extend(str(m).split("/")[-1] for m in explicit if str(m).strip())

        # Ranking the API's model list costs one of the three calls a minute, so
        # it is only consulted when the configured chain is short. With a primary
        # and two backups there is nothing left to discover.
        if len(chain) < max(1, int(self.settings.get("liveMaxAttempts") or 3)):
            try:
                ranked = self._ranked_live_models()
            except ProviderError as exc:
                log.warning("live model list unavailable: %s", exc)
                ranked = []
            for name in ranked:
                if name not in chain:
                    chain.append(name)

        chain = chain[: max(1, int(self.settings.get("liveMaxAttempts") or 3))]
        with self._lock:
            self._live_models = chain
        return chain

    def _ranked_live_models(self) -> list[str]:
        models = self.list_models()
        usable = [m for m in models if "bidiGenerateContent" in (m.get("methods") or [])]
        pool = [m["name"] for m in usable if not any(b in m["name"].lower() for b in _LIVE_EXCLUDED)]
        if not pool:
            raise ProviderError(
                "Gemini returned no Live (bidiGenerateContent) model for this key. "
                "Set a live model id in provider settings."
            )

        def rank(name: str) -> tuple:
            low = name.lower()
            match = _VERSION.search(low)
            version = float(f"{match.group(1)}.{match.group(2) or 0}") if match else 0.0
            conversational = 1 if "live" in low else 0
            stable = 0 if ("preview" in low or "exp" in low) else 1
            return (conversational, stable, version, -len(name))

        return sorted(pool, key=rank, reverse=True)

    def _pick_live_model(self) -> str:
        """Choose a conversational bidi model without compiling a name in.

        `gemini-3.8-live` is what the ranking lands on for this key, but the list
        is read from the API so a rename or a newer stable Live model is picked up
        without touching this file.
        """
        models = self.list_models()
        usable = [m for m in models if "bidiGenerateContent" in (m.get("methods") or [])]
        pool = [m["name"] for m in usable if not any(b in m["name"].lower() for b in _LIVE_EXCLUDED)]
        if not pool:
            raise ProviderError(
                "Gemini returned no Live (bidiGenerateContent) model for this key. "
                "Set a live model id in provider settings."
            )

        def rank(name: str) -> tuple:
            low = name.lower()
            match = _VERSION.search(low)
            version = float(f"{match.group(1)}.{match.group(2) or 0}") if match else 0.0
            conversational = 1 if "live" in low else 0
            stable = 0 if ("preview" in low or "exp" in low) else 1
            return (conversational, stable, version, -len(name))

        return sorted(pool, key=rank, reverse=True)[0]

    def stream(self, ctx: dict | None = None):
        """Open a Live session, or None when batch transport should be used."""
        if not self.live_enabled or not self._api_key:
            return None
        try:
            chain = self.live_models()
        except ProviderError as exc:
            log.warning("live models unavailable: %s", exc)
            return None
        if not chain:
            return None
        api_key = self._api_key
        base_url = self.base_url
        api_version = self.api_version

        def url_for(model: str) -> str:
            return websocket_url(base_url, api_version, api_key)

        return GeminiLiveSession(
            url_for, chain, settings=self.settings, ctx=ctx, limiter=self.limiter
        ).open()

    # --------------------------------------------------------------- transport
    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        last_exc: Exception | None = None
        attempts = int(self.settings.get("maxRetries") or 3)
        for attempt in range(attempts):
            # Every HTTP call — first try or retry — spends one slot of the same
            # budget the Live sessions use. The wait is bounded: a task that has
            # to queue behind three minutes of traffic is better measured from
            # the locally computed instruments than left hanging on the socket.
            waited = self.limiter.acquire(timeout=float(self.settings.get("rateWaitSec") or 20.0))
            if waited is None:
                raise ProviderError(
                    "call budget busy: 3 cloud calls a minute are already in flight, "
                    "so this take was measured without cloud instruments"
                )
            if waited > 1.0:
                log.info("batch call waited %.1fs for the call budget", waited)
            try:
                res = requests.request(
                    method, url, headers=self._headers(), timeout=(10.0, self.timeout_s),
                    **kwargs,
                )
            except requests.RequestException as exc:
                last_exc = exc
                if attempt + 1 >= attempts:
                    raise ProviderError(f"could not reach Gemini: {exc}") from exc
                time.sleep(0.6 * (2**attempt))
                continue

            if res.status_code < 400:
                self.requests_made += 1
                return res

            detail = _error_message(res)
            if res.status_code == 429:
                # The limiter already paces calls below the per-minute ceiling, so
                # a 429 here means the key's quota is spent, not that we were
                # early. Retrying only delays the honest answer.
                wait = _retry_after(res) or 0.0
                if 0 < wait <= 3.0 and attempt + 1 < attempts:
                    log.warning("gemini 429 -> retrying once in %.1fs", wait)
                    time.sleep(wait)
                    continue
                raise ProviderError(f"{FATAL_HINTS[429]} {detail}".strip())
            if res.status_code in RETRY_STATUS and attempt + 1 < attempts:
                wait = _retry_after(res) or 0.6 * (2**attempt)
                log.warning("gemini %s -> retrying in %.1fs", res.status_code, wait)
                time.sleep(min(wait, 8.0))
                continue

            hint = FATAL_HINTS.get(res.status_code, f"Gemini returned HTTP {res.status_code}.")
            raise ProviderError(f"{hint} {detail}".strip())
        raise ProviderError(str(last_exc) if last_exc else "Gemini request failed")

    def list_models(self) -> list[dict]:
        if not self._api_key:
            raise ProviderError("no Gemini API key configured")
        url = f"{self.base_url}/{self.api_version}/models?pageSize=200"
        res = self._request("GET", url)
        payload = res.json()
        out: list[dict] = []
        for item in payload.get("models") or []:
            name = str(item.get("name") or "").split("/")[-1]
            if not name:
                continue
            out.append(
                {
                    "name": name,
                    "displayName": item.get("displayName") or name,
                    "methods": item.get("supportedGenerationMethods") or [],
                    "inputTokenLimit": item.get("inputTokenLimit"),
                }
            )
        # Newest-looking first keeps the picker useful without ranking models.
        out.sort(key=lambda m: m["name"], reverse=True)
        return out

    def test_connection(self) -> dict:
        t0 = time.perf_counter()
        if not self._api_key:
            raise ProviderError("no Gemini API key configured")
        models = self.list_models()
        usable = [m for m in models if "generateContent" in (m["methods"] or [])]
        chosen = self.model or (self._pick_default_model() if usable else "")
        elapsed = (time.perf_counter() - t0) * 1000.0
        self.last_error = None
        return {
            "ok": True,
            "latencyMs": round(elapsed, 1),
            "models": len(models),
            "usable": len(usable),
            "model": chosen,
            "message": f"Connected. {len(usable)} model(s) accept generateContent.",
        }

    # --------------------------------------------------------------- inference
    def analyse(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict:
        """One Gemini call: transcript + word timings + affect, cached per audio."""
        if not self._api_key:
            raise ProviderError("no Gemini API key configured")

        digest = audio_digest(audio16k)
        cached = self._cache.get(digest)
        if cached is not None:
            return cached

        audio = np.asarray(audio16k, dtype=np.float32).reshape(-1)
        duration = float(audio.size) / 16000.0
        if duration < 0.2:
            raise ProviderError("recording too short to analyse")

        wav = to_wav_bytes(audio, 16000)
        user_text = USER_PROMPT
        task = (ctx or {}).get("task")
        kind = (ctx or {}).get("kind")
        if task or kind:
            user_text += (
                f"\nContext: this recording is the '{task or kind}' task of a structured voice "
                "protocol. Use it only to interpret what you hear; never invent speech to match "
                "an expected prompt."
            )

        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": user_text},
                        {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}},
                    ],
                }
            ],
            "generationConfig": self._generation_config(),
            "safetySettings": [
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
            ],
        }

        stream = bool(self.settings.get("stream", True))
        t0 = time.perf_counter()
        with self._call_lock:
            try:
                if stream:
                    text = self._post_streaming(body)
                else:
                    text = self._post_once(body)
            except ProviderError as exc:
                self.last_error = str(exc)
                raise
            finally:
                self.last_latency_ms = (time.perf_counter() - t0) * 1000.0

        parsed = _parse_json(text)
        result = self._shape(parsed, duration)
        self.last_error = None
        self._cache.put(digest, result)
        return result

    def _generation_config(self) -> dict:
        params = self.settings.get("params") or {}
        config: dict[str, Any] = {
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        }
        if isinstance(params, dict):
            # Shallow merge: keys the schema needs stay authoritative.
            for key, value in params.items():
                if key in ("responseMimeType", "responseSchema"):
                    continue
                config[key] = value
        config.setdefault("temperature", 0.1)
        config.setdefault("maxOutputTokens", 2048)
        return config

    def _post_once(self, body: dict) -> str:
        res = self._request("POST", self._url("generateContent"), json=body)
        return _text_from_payload(res.json())

    def _post_streaming(self, body: dict) -> str:
        res = self._request("POST", self._url("streamGenerateContent", sse=True), json=body, stream=True)
        chunks: list[str] = []
        try:
            for raw in res.iter_lines(decode_unicode=True):
                if not raw:
                    continue
                line = raw.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    payload = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if payload.get("error"):
                    raise ProviderError(str((payload.get("error") or {}).get("message") or "stream error"))
                chunks.append(_text_from_payload(payload))
        finally:
            res.close()
        text = "".join(chunks)
        if not text:
            raise ProviderError("Gemini returned an empty response (the recording may contain no speech).")
        return text

    def _shape(self, parsed: dict, duration: float) -> dict:
        text = str(parsed.get("transcript") or "").strip()
        words: list[dict] = []
        prev_end = 0.0
        for item in parsed.get("words") or []:
            if not isinstance(item, dict):
                continue
            w = str(item.get("w") or "").strip()
            if not w:
                continue
            try:
                start = float(item.get("start") or 0.0)
                end = float(item.get("end") or start)
            except (TypeError, ValueError):
                continue
            start = clamp(start, 0.0, duration)
            end = clamp(max(end, start), 0.0, duration)
            if start < prev_end:
                start = prev_end
            prev_end = end
            try:
                p = float(item.get("p") if item.get("p") is not None else parsed.get("confidence") or 0.0)
            except (TypeError, ValueError):
                p = 0.0
            words.append({"w": w, "start": round(start, 3), "end": round(end, 3), "p": round(clamp(p, 0.0, 1.0), 3)})

        confidence = _num(parsed.get("confidence"), 0.7)
        affect_conf = _num(parsed.get("affectConfidence"), 0.5)
        notes = str(parsed.get("notes") or "").strip()
        model = self._resolved_model or self.model or "auto"
        return {
            "text": text,
            "words": words,
            "confidence": round(clamp(confidence, 0.0, 1.0), 3),
            "empty": not text,
            "engine": f"gemini/{model}",
            "device": "cloud",
            "latencyMs": round(self.last_latency_ms, 1),
            "notes": notes,
            "affectConfidence": round(clamp(affect_conf, 0.0, 1.0), 3),
            "affect": {
                "arousal": round(clamp(_num(parsed.get("arousal"), 0.0), -1.0, 1.0), 4),
                "dominance": round(clamp(_num(parsed.get("dominance"), 0.0), -1.0, 1.0), 4),
                "valence": round(clamp(_num(parsed.get("valence"), 0.0), -1.0, 1.0), 4),
                "confidence": round(clamp(affect_conf, 0.0, 1.0), 3),
            },
        }


# ----------------------------------------------------------------- instruments
class _GeminiAffect:
    """Shape adapter: Gemini's single call, presented as the affect instrument."""

    def __init__(self, provider: GeminiProvider) -> None:
        self._p = provider

    def status(self) -> dict:
        return self._p.statuses()[0]

    def load(self) -> None:
        self._p.load()

    def predict(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None:
        try:
            out = self._p.analyse(audio16k, ctx)
        except ProviderError as exc:
            log.warning("gemini affect unavailable: %s", exc)
            return None
        affect = out["affect"]
        return {
            "arousal": affect["arousal"],
            "dominance": affect["dominance"],
            "valence": affect["valence"],
            "raw": [affect["arousal"], affect["dominance"], affect["valence"]],
            "confidence": affect["confidence"],
            "source": out["engine"],
            "latencyMs": out["latencyMs"],
        }


class _GeminiAsr:
    """Shape adapter: the same call, presented as the ASR instrument."""

    def __init__(self, provider: GeminiProvider) -> None:
        self._p = provider

    def status(self) -> dict:
        return self._p.statuses()[1]

    def load(self) -> None:
        self._p.load()

    def transcribe(self, audio16k: np.ndarray, ctx: dict | None = None) -> dict | None:
        try:
            out = self._p.analyse(audio16k, ctx)
        except ProviderError as exc:
            log.warning("gemini asr unavailable: %s", exc)
            return None
        payload = {
            "text": out["text"],
            "words": out["words"],
            "confidence": out["confidence"],
            "engine": out["engine"],
            "device": "cloud",
            "latencyMs": out["latencyMs"],
        }
        if out.get("notes"):
            payload["notes"] = out["notes"]
        if out["empty"]:
            payload["empty"] = True
        return payload


# --------------------------------------------------------------------- helpers
def _num(value: Any, fallback: float) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return fallback
    if not np.isfinite(out):
        return fallback
    return out


def _text_from_payload(payload: dict) -> str:
    parts: list[str] = []
    for cand in payload.get("candidates") or []:
        for part in ((cand.get("content") or {}).get("parts") or []):
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
    if not parts:
        feedback = payload.get("promptFeedback") or {}
        blocked = feedback.get("blockReason")
        if blocked:
            raise ProviderError(f"Gemini blocked the request ({blocked}).")
    return "".join(parts)


def _parse_json(text: str) -> dict:
    body = (text or "").strip()
    if body.startswith("```"):
        body = body.strip("`")
        if body.lower().startswith("json"):
            body = body[4:]
    body = body.strip()
    start, end = body.find("{"), body.rfind("}")
    if start == -1 or end <= start:
        raise ProviderError("Gemini did not return JSON for this recording.")
    try:
        parsed = json.loads(body[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Gemini returned malformed JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ProviderError("Gemini returned JSON that is not an object.")
    return parsed


def _error_message(res: requests.Response) -> str:
    try:
        payload = res.json()
    except Exception:  # noqa: BLE001 - body may not be JSON
        return (res.text or "")[:240]
    err = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err, dict):
        return str(err.get("message") or "")[:240]
    return str(err or "")[:240]


def _retry_after(res: requests.Response) -> float | None:
    value = res.headers.get("retry-after")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None
