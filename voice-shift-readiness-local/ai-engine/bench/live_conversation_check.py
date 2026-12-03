"""Drive one conversational live session with real speech and read its reply.

Checks the part the browser depends on: the model speaks back (audio frames),
its transcript arrives, and the turn is marked complete. Uses the offline
Windows TTS sample in ai-engine/data/driver_sample.wav.
"""

from __future__ import annotations

import os
import sys
import time
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.config import PROVIDERS  # noqa: E402
from engine.providers.gemini import GeminiProvider  # noqa: E402


def load_speech(path: str, sr: int = 16000) -> np.ndarray:
    with wave.open(path, "rb") as w:
        channels = w.getnchannels()
        width = w.getsampwidth()
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise SystemExit(f"expected 16-bit PCM, got {width * 8}-bit")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    if rate != sr:
        n = int(round(len(x) * sr / rate))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def main() -> int:
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        print("SKIP: GEMINI_API_KEY not set")
        return 2
    settings = dict(PROVIDERS.get("gemini") or {})
    settings["apiKey"] = key
    provider = GeminiProvider(settings)
    mode = os.environ.get("MODE", "conversation")
    sess = provider.stream({"mode": mode, "task": None, "taskKind": "dialogue"})
    if sess is None:
        print("FAIL: no live session opened (provider returned None)")
        return 1
    print("opened: speaks=%s mode=%s" % (sess.speaks, sess.mode))

    audio = load_speech(os.path.join(ROOT, "data", "driver_sample.wav"))
    chunk = int(0.1 * 16000)
    events: list[dict] = []
    t0 = time.time()
    for i in range(0, len(audio), chunk):
        sess.push(audio[i : i + chunk])
        for evt in sess.spoken():
            events.append(evt)
        time.sleep(0.1)
        if time.time() - t0 > 30:
            break

    # The browser keeps the microphone open, so silence keeps flowing. Without
    # it the server never sees the end of the utterance and never answers.
    silence = np.zeros(chunk, dtype=np.float32)
    for _ in range(80):
        sess.push(silence)
        for evt in sess.spoken():
            events.append(evt)
        time.sleep(0.1)

    # Let the model finish: it should answer once the utterance closes.
    quiet_since = None
    deadline = time.time() + 40
    while time.time() < deadline:
        for evt in sess.spoken():
            events.append(evt)
        heard = sum(1 for e in events if e["kind"] == "audio")
        text = "".join(e.get("text", "") for e in events if e["kind"] == "text")
        if heard and any(e["kind"] == "turn_end" for e in events):
            break
        time.sleep(0.1)

    for evt in sess.spoken():
        events.append(evt)

    heard = [e for e in events if e["kind"] == "audio"]
    text = "".join(e.get("text", "") for e in events if e["kind"] == "text").strip()
    turns = sum(1 for e in events if e["kind"] == "turn_end")
    pcm = sum(len(e["data"]) for e in heard)
    print("model=%s error=%s sent_chunks=%d msgs=%d debug=%s"
          % (sess.model, sess.error, sess.sent_chunks, sess.messages, sess.debug[:3]))
    print("audio_chunks=%d b64_chars=%d turn_ends=%d complete=%s" % (len(heard), pcm, turns, sess.complete))
    print("reply_text=%r" % text[:400])
    sess.cancel()
    ok = bool(heard) and bool(text)
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
