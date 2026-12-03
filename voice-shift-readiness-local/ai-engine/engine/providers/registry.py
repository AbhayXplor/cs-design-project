"""
Provider selection + persisted provider settings.

Exactly one provider is active at a time and the analysis pipeline asks this
module for the instruments on every recording, so switching provider takes
effect on the next task without restarting the engine or the UI.

Settings live in a JSON file owned by the user (`ai-engine/data/providers.json`,
git-ignored) and are edited from the app's provider panel. The Gemini key may
instead come from the environment (`GEMINI_API_KEY` / `GOOGLE_API_KEY`), which is
the recommended route; a key held in the settings file is never sent back to the
browser — only its presence is reported.
"""

from __future__ import annotations

import json
import logging
import os
import stat
import threading
import time
from pathlib import Path

from .. import config
from .base import ProviderError
from .gemini import GeminiProvider
from .local import LocalProvider

log = logging.getLogger("engine.providers.registry")

PROVIDERS = {
    "gemini": {
        "label": "Gemini",
        "cloud": True,
        "description": "Google Gemini API. One Live session spans the whole check-in: the transcript and "
        "the three affect attributes stream while you speak, each task reads only its own window, and "
        "context carries across the protocol. The batch call is the per-task fallback.",
        "fields": ["model", "apiKey", "baseUrl", "apiVersion", "timeoutSec", "stream", "params",
                   "headers", "live", "liveModel", "liveFallbacks", "liveMaxAttempts",
                   "liveTimeoutSec", "liveConnectTimeoutSec", "liveSilenceMs", "liveLanguages",
                   "liveVocabulary", "rateLimitCalls", "rateLimitWindowSec", "rateWaitSec"],
    },
    "local": {
        "label": "Local model",
        "cloud": False,
        "description": "In-process affect regression and speech recognition on this machine. "
        "No audio or transcript leaves the computer.",
        "fields": ["affectModel", "asrModel", "device"],
    },
}

_ENV_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY")


def _load_env_file() -> None:
    """Read ai-engine/.env so the project's key outranks whatever the shell has.

    The shell copy is kept as a fallback under GEMINI_API_KEY_BACKUP, so a key
    that hits its quota can be swapped for the other one without editing a file.
    """
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if name and value:
            os.environ[name] = value


_load_env_file()


def env_api_keys() -> list[str]:
    """Primary key first, then the backup, without duplicates."""
    keys: list[str] = []
    for name in _ENV_KEYS + ("GEMINI_API_KEY_BACKUP",):
        value = (os.environ.get(name) or "").strip()
        if value and value not in keys:
            keys.append(value)
    return keys


def _settings_path() -> Path:
    raw = config.PROVIDERS.get("settingsPath") or "data/providers.json"
    path = Path(raw)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path


def _defaults() -> dict:
    gem = dict(config.PROVIDERS.get("gemini") or {})
    loc = dict(config.PROVIDERS.get("local") or {})
    return {
        "active": config.PROVIDERS.get("default") or "local",
        "gemini": {
            "model": gem.get("model", ""),
            "apiKey": "",
            "baseUrl": gem.get("baseUrl", "https://generativelanguage.googleapis.com"),
            "apiVersion": gem.get("apiVersion", "v1beta"),
            "timeoutSec": gem.get("timeoutSec", 60),
            "stream": gem.get("stream", True),
            "maxRetries": gem.get("maxRetries", 3),
            "params": dict(gem.get("params") or {}),
            "headers": dict(gem.get("headers") or {}),
            "preferredModels": list(gem.get("preferredModels") or ["flash"]),
            # Streaming applies to the conversational check-in; the calibration
            # protocol uses the batch instruments either way.
            "live": bool(gem.get("live", True)),
            # An empty saved value must not win over the default: it used to mean
            # "let the ranking choose", which quietly demoted the primary model.
            "liveModel": (gem.get("liveModel") or "").strip() or "gemini-3.8-live",
            "liveFallbacks": list(gem.get("liveFallbacks") or []),
            "liveMaxAttempts": gem.get("liveMaxAttempts", 3),
            "liveTimeoutSec": gem.get("liveTimeoutSec", 8),
            "liveConnectTimeoutSec": gem.get("liveConnectTimeoutSec", 12),
            "liveSilenceMs": gem.get("liveSilenceMs", 600),
            "liveLanguages": list(gem.get("liveLanguages") or ["en-US"]),
            "liveVocabulary": list(gem.get("liveVocabulary") or []),
            "rateLimitCalls": gem.get("rateLimitCalls", 3),
            "rateLimitWindowSec": gem.get("rateLimitWindowSec", 60),
            "rateWaitSec": gem.get("rateWaitSec", 8),
        },
        "local": {
            "affectModel": loc.get("affectModel", ""),
            "asrModel": loc.get("asrModel", ""),
            "device": loc.get("device", "auto"),
        },
    }


def env_api_key() -> str:
    for name in _ENV_KEYS:
        value = (os.environ.get(name) or "").strip()
        if value:
            return value
    return ""


class Router:
    """The single object the pipeline talks to; routes to the active provider."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._settings: dict | None = None
        self._provider = None
        self._key: tuple | None = None
        self._last_error: str | None = None
        # Why the last live session did not open, and a hold after a quota
        # error: retrying a key that has been rate-limited only deepens the
        # lockout and spends the whole call budget on doomed handshakes.
        self.live_error: str | None = None
        self._live_hold_until = 0.0

    # ---------------------------------------------------------------- settings
    def settings(self) -> dict:
        with self._lock:
            if self._settings is None:
                self._settings = self._load()
            return self._settings

    def _load(self) -> dict:
        base = _defaults()
        path = _settings_path()
        try:
            if path.is_file():
                stored = json.loads(path.read_text(encoding="utf-8"))
                for section in ("gemini", "local"):
                    if isinstance(stored.get(section), dict):
                        base[section].update(
                            {k: v for k, v in stored[section].items() if k in base[section]}
                        )
                # A saved empty `liveModel` means "auto", which used to let the
                # ranking decide and quietly demoted the primary model. The
                # primary is a product decision, so restore it.
                if not str(base["gemini"].get("liveModel") or "").strip():
                    base["gemini"]["liveModel"] = _defaults()["gemini"]["liveModel"]
                if stored.get("active") in PROVIDERS:
                    base["active"] = stored["active"]
        except Exception as exc:  # noqa: BLE001 - a broken file must not stop the engine
            log.warning("provider settings unreadable (%s); using defaults", exc)
        return base

    def _save(self, settings: dict) -> None:
        path = _settings_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
            try:
                os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
        except Exception as exc:  # noqa: BLE001
            log.warning("could not persist provider settings: %s", exc)

    def public_settings(self) -> dict:
        settings = self.settings()
        env_key = env_api_key()
        stored_key = (settings["gemini"].get("apiKey") or "").strip()
        return {
            "active": settings["active"],
            "providers": PROVIDERS,
            "gemini": {
                **{k: v for k, v in settings["gemini"].items() if k != "apiKey"},
                "apiKeySet": bool(env_key or stored_key),
                "apiKeySource": "env" if env_key else ("settings" if stored_key else "none"),
            },
            "local": dict(settings["local"]),
        }

    def update(self, patch: dict) -> dict:
        """Merge a validated patch, persist it, and rebuild the active provider."""
        if not isinstance(patch, dict):
            raise ProviderError("provider settings must be an object")
        with self._lock:
            settings = json.loads(json.dumps(self.settings()))
            if "active" in patch:
                if patch["active"] not in PROVIDERS:
                    raise ProviderError(f"unknown provider '{patch['active']}'")
                settings["active"] = patch["active"]
            for section in ("gemini", "local"):
                incoming = patch.get(section)
                if not isinstance(incoming, dict):
                    continue
                for key, value in incoming.items():
                    if key not in settings[section]:
                        continue
                    if key == "apiKey":
                        value = (value or "").strip()
                    if key in ("timeoutSec", "maxRetries", "liveTimeoutSec", "liveMaxAttempts",
                               "liveConnectTimeoutSec", "liveSilenceMs", "rateLimitCalls",
                               "rateLimitWindowSec", "rateWaitSec"):
                        try:
                            value = float(value)
                        except (TypeError, ValueError):
                            raise ProviderError(f"{key} must be a number") from None
                    if key == "live":
                        value = bool(value)
                    if key in ("liveLanguages", "liveVocabulary", "liveFallbacks"):
                        if value in (None, ""):
                            value = []
                        if isinstance(value, str):
                            value = [part.strip() for part in value.split(",") if part.strip()]
                        if not isinstance(value, list):
                            raise ProviderError(f"{key} must be a list of strings")
                        value = [str(part).strip() for part in value if str(part).strip()]
                    if key in ("params", "headers"):
                        if value in (None, ""):
                            value = {}
                        if not isinstance(value, dict):
                            raise ProviderError(f"{key} must be a JSON object")
                    if key == "stream":
                        value = bool(value)
                    settings[section][key] = value
            self._settings = settings
            self._save(settings)
            self._provider = None
            self._key = None
            self._last_error = None
            self.live_error = None
            self._live_hold_until = 0.0
        log.info("provider settings updated (active=%s)", settings["active"])
        return self.public_settings()

    def set_active(self, provider_id: str) -> dict:
        return self.update({"active": provider_id})

    # ---------------------------------------------------------------- provider
    def _api_key(self) -> str:
        return env_api_key() or (self.settings()["gemini"].get("apiKey") or "").strip()

    def provider(self):
        settings = self.settings()
        active = settings["active"]
        key = (active, json.dumps(settings.get(active) or {}, sort_keys=True), self._api_key())
        with self._lock:
            if self._provider is not None and self._key == key:
                return self._provider
            if active == "gemini":
                self._provider = GeminiProvider(settings["gemini"], api_key=self._api_key())
            else:
                self._provider = LocalProvider(settings["local"])
            self._key = key
            log.info("active provider: %s", active)
            return self._provider

    def invalidate(self) -> None:
        with self._lock:
            self._provider = None
            self._key = None

    # ----------------------------------------------------------------- routing
    def load(self) -> None:
        try:
            self.provider().load()
        except Exception as exc:  # noqa: BLE001 - boot must survive a bad provider
            self._last_error = f"{type(exc).__name__}: {exc}"
            log.warning("provider load failed: %s", self._last_error)

    def open_live(self, ctx: dict | None = None):
        """A streaming session for the take about to be recorded, or None.

        None is the normal answer for the local provider and for Gemini with Live
        disabled: the batch instruments then answer exactly as before. A session
        that fails mid-take is simply dropped by the caller, so this never has to
        raise into the capture path.
        """
        if time.monotonic() < self._live_hold_until:
            return None
        try:
            provider = self.provider()
        except Exception as exc:  # noqa: BLE001 - capture must not fail here
            self._last_error = f"{type(exc).__name__}: {exc}"
            self.live_error = self._last_error
            return None
        opener = getattr(provider, "stream", None)
        if opener is None:
            self.live_error = None
            return None
        try:
            session = opener(ctx)
            self.live_error = None
            self._live_hold_until = 0.0
            return session
        except Exception as exc:  # noqa: BLE001
            self.live_error = f"{type(exc).__name__}: {exc}"[:200]
            log.warning("live session unavailable: %s", exc)
            if any(token in self.live_error.lower()
                   for token in ("429", "quota", "resource_exhausted", "rate limit")):
                # The key is rate-limited for the window (often the rest of the
                # day for Live). Keep the scripted interviewer and stop dialling.
                self._live_hold_until = time.monotonic() + 600.0
            return None

    def predict(self, audio, ctx: dict | None = None):
        return self.provider().affect().predict(audio, ctx)

    def transcribe(self, audio, ctx: dict | None = None):
        return self.provider().asr().transcribe(audio, ctx)

    def statuses(self) -> list[dict]:
        try:
            return self.provider().statuses()
        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
            return [
                {"id": "unavailable", "kind": "affect-regression", "license": "—", "ready": False,
                 "device": "n/a", "loadMs": 0.0, "lastLatencyMs": 0.0, "error": message},
                {"id": "unavailable", "kind": "asr", "license": "—", "ready": False,
                 "device": "n/a", "loadMs": 0.0, "lastLatencyMs": 0.0, "error": message},
            ]

    def describe(self) -> dict:
        try:
            data = self.provider().describe()
        except Exception as exc:  # noqa: BLE001
            data = {"active": self.settings()["active"], "label": "unavailable", "model": "",
                    "ready": False, "detail": "", "error": f"{type(exc).__name__}: {exc}", "cloud": False}
        if self._last_error and not data.get("error"):
            data["error"] = self._last_error
        return data

    def test(self, provider_id: str | None = None) -> dict:
        """Probe a provider without changing which one is active."""
        target = provider_id or self.settings()["active"]
        if target not in PROVIDERS:
            raise ProviderError(f"unknown provider '{target}'")
        if target == self.settings()["active"]:
            provider = self.provider()
        elif target == "gemini":
            provider = GeminiProvider(self.settings()["gemini"], api_key=self._api_key())
        else:
            provider = LocalProvider(self.settings()["local"])
        result = provider.test_connection()
        return {"provider": target, **result}

    def models(self) -> list[dict]:
        provider = self.provider()
        if isinstance(provider, GeminiProvider):
            return provider.list_models()
        raise ProviderError("the local provider has no model list; model ids are configured directly")


ROUTER = Router()
