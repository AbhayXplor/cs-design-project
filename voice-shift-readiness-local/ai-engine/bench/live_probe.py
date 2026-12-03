"""
Empirical probe of the Gemini Live API for this pipeline.

Questions this answers against the real API (docs disagree with themselves):

  1. Does `inputAudioTranscription.wordTimestamp` exist / get accepted?
  2. Do final transcription messages carry startOffset / endOffset?
  3. Is the granularity per-word or per-utterance?
  4. Can a conversational live model return a structured affect payload via a
     function call (Live does not support responseSchema)?
  5. What is the wall clock cost of streaming a 10 s recording, fast vs paced?

Run:  .venv/Scripts/python bench/live_probe.py [--paced]
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "bench" / "fixtures" / "passage.wav"
WS_BASE = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
REST = "https://generativelanguage.googleapis.com/v1beta"


def key() -> str:
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if os.environ.get(name):
            return os.environ[name].strip()
    raise SystemExit("no GEMINI_API_KEY in the environment")


def load_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        width = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise SystemExit(f"expected 16-bit PCM, got {width * 8}-bit")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        from math import gcd

        from scipy.signal import resample_poly

        g = gcd(int(sr), 16000)
        x = resample_poly(x, 16000 // g, int(sr) // g).astype(np.float32)
    return x


def pcm16(audio: np.ndarray) -> bytes:
    return (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def models(api_key: str) -> list[dict]:
    import requests

    res = requests.get(
        f"{REST}/models?pageSize=200",
        headers={"x-goog-api-key": api_key},
        timeout=(10, 40),
    )
    res.raise_for_status()
    out = []
    for m in res.json().get("models") or []:
        name = str(m.get("name") or "").split("/")[-1]
        methods = m.get("supportedGenerationMethods") or []
        if name and "bidiGenerateContent" in methods:
            out.append({"name": name, "display": m.get("displayName") or name})
    return sorted(out, key=lambda m: m["name"])


def dur(value) -> float | None:
    """protobuf Duration as JSON is '1.234s' (string) or {seconds,nanos}."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return float(value.rstrip("s"))
        except ValueError:
            return None
    if isinstance(value, dict):
        try:
            return float(value.get("seconds") or 0) + float(value.get("nanos") or 0) / 1e9
        except (TypeError, ValueError):
            return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def session(
    api_key: str,
    model: str,
    setup_extra: dict,
    audio: np.ndarray,
    paced: bool,
    wait_s: float = 20.0,
    label: str = "",
) -> dict:
    from websockets.sync.client import connect

    url = f"{WS_BASE}?key={api_key}"
    events: list[dict] = []
    t0 = time.perf_counter()
    setup_sent = None
    setup_done = None
    stream_done = None
    tool_calls: list[dict] = []

    with connect(url, open_timeout=20, close_timeout=5, max_size=32 * 1024 * 1024) as ws:
        setup = {"model": f"models/{model}", **setup_extra}
        ws.send(json.dumps({"setup": setup}))
        setup_sent = time.perf_counter()

        # Wait for setupComplete before streaming.
        while setup_done is None:
            raw = ws.recv(timeout=25)
            msg = json.loads(raw)
            if "setupComplete" in msg:
                setup_done = time.perf_counter()
            elif msg.get("error") or msg.get("goAway"):
                return {"label": label, "model": model, "fatal": msg}

        chunk = 1600  # 100 ms @ 16 kHz
        for i in range(0, audio.size, chunk):
            piece = audio[i : i + chunk]
            ws.send(
                json.dumps(
                    {
                        "realtimeInput": {
                            "audio": {
                                "data": base64.b64encode(pcm16(piece)).decode("ascii"),
                                "mimeType": "audio/pcm;rate=16000",
                            }
                        }
                    }
                )
            )
            if paced:
                time.sleep(len(piece) / 16000.0)
        ws.send(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
        stream_done = time.perf_counter()

        deadline = time.perf_counter() + wait_s
        quiet_after = None
        while time.perf_counter() < deadline:
            try:
                raw = ws.recv(timeout=2.0)
            except TimeoutError:
                if quiet_after and time.perf_counter() - quiet_after > 3.0:
                    break
                continue
            if raw is None:
                break
            msg = json.loads(raw)
            if msg.get("toolCall"):
                tool_calls.append(msg["toolCall"])
                ws.send(
                    json.dumps(
                        {
                            "toolResponse": {
                                "functionResponses": [
                                    {"id": fc.get("id"), "name": fc.get("name"), "response": {"ok": True}}
                                    for fc in (msg["toolCall"].get("functionCalls") or [])
                                ]
                            }
                        }
                    )
                )
                quiet_after = time.perf_counter()
                continue
            sc = msg.get("serverContent")
            if not sc:
                if msg.get("goAway"):
                    events.append({"goAway": msg["goAway"]})
                continue
            for field in ("interimInputTranscription", "inputTranscription", "outputTranscription"):
                tr = sc.get(field)
                if tr:
                    events.append(
                        {
                            "field": field,
                            "text": tr.get("text"),
                            "start": dur(tr.get("startOffset")),
                            "end": dur(tr.get("endOffset")),
                            "raw_keys": sorted(tr.keys()),
                            "t": round(time.perf_counter() - t0, 3),
                        }
                    )
                    quiet_after = time.perf_counter()
            for part in ((sc.get("modelTurn") or {}).get("parts") or []):
                if part.get("text"):
                    events.append({"field": "modelText", "text": part["text"], "t": round(time.perf_counter() - t0, 3)})
            if sc.get("turnComplete"):
                events.append({"field": "turnComplete", "t": round(time.perf_counter() - t0, 3)})
                if not tool_calls:
                    break

    return {
        "label": label,
        "model": model,
        "audioSec": round(audio.size / 16000.0, 2),
        "setupMs": round((setup_done - setup_sent) * 1000, 1) if setup_done else None,
        "streamMs": round((stream_done - setup_done) * 1000, 1) if setup_done else None,
        "totalMs": round((time.perf_counter() - t0) * 1000, 1),
        "events": events,
        "toolCalls": tool_calls,
    }


def report(result: dict) -> None:
    print("\n" + "=" * 78)
    print(f"[{result.get('label')}] model={result.get('model')}")
    if result.get("fatal"):
        print("  FATAL:", json.dumps(result["fatal"])[:1200])
        return
    print(
        f"  audio {result['audioSec']}s | setup {result['setupMs']}ms | "
        f"stream {result['streamMs']}ms | total {result['totalMs']}ms"
    )
    marks = [e["t"] for e in result["events"] if e["field"] in ("inputTranscription", "turnComplete")]
    marks += [result["totalMs"] / 1000.0] if result["toolCalls"] else []
    if marks:
        tail = max(marks) - (result["streamMs"] or 0) / 1000.0
        print(f"  tail after last audio: {round(tail * 1000, 1)}ms")
    finals = [e for e in result["events"] if e["field"] == "inputTranscription"]
    interims = [e for e in result["events"] if e["field"] == "interimInputTranscription"]
    print(f"  interim msgs: {len(interims)} | final msgs: {len(finals)}")
    if finals:
        print("  first final keys:", finals[0]["raw_keys"])
        print("  first 4 finals:")
        for e in finals[:4]:
            print(f"    start={e['start']} end={e['end']} text={e['text']!r}")
        offs = [e for e in finals if e["start"] is not None]
        print(f"  finals carrying offsets: {len(offs)}/{len(finals)}")
    print("  all final text joined:", repr(" ".join((e['text'] or '') for e in finals).strip()[:400]))
    tc = result["toolCalls"]
    if tc:
        print(f"  tool calls: {len(tc)}")
        for call in tc:
            for fc in (call.get("functionCalls") or []):
                print("   ", fc.get("name"), json.dumps(fc.get("args"))[:600])
    texts = [e for e in result["events"] if e["field"] == "modelText"]
    if texts:
        print("  model text:", repr("".join(e["text"] for e in texts)[:600]))


def main() -> None:
    paced = "--paced" in sys.argv
    api_key = key()
    audio = load_16k(FIXTURE)
    print(f"fixture {FIXTURE.name}: {audio.size / 16000.0:.2f}s @16k mono")

    live = models(api_key)
    print(f"\nlive-capable models ({len(live)}):")
    for m in live:
        print("  -", m["name"])

    names = {m["name"] for m in live}
    transcribe = next((n for n in sorted(names) if "transcribe" in n and "live" in n), None)
    conversational = next(
        (n for n in sorted(names, reverse=True) if "transcribe" not in n and "live" in n and "translation" not in n),
        None,
    )

    affect_tool = {
        "functionDeclarations": [
            {
                "name": "reportAffect",
                "description": (
                    "Report the prosodic affect of the speaker for the segment that just ended. "
                    "Call this once per spoken segment."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "arousal": {"type": "NUMBER", "description": "-1 flat .. +1 activated"},
                        "dominance": {"type": "NUMBER", "description": "-1 hesitant .. +1 assured"},
                        "valence": {"type": "NUMBER", "description": "-1 strained .. +1 relaxed"},
                        "confidence": {"type": "NUMBER", "description": "0..1 confidence in the ratings"},
                    },
                    "required": ["arousal", "dominance", "valence"],
                },
            }
        ]
    }
    system = {
        "parts": [
            {
                "text": (
                    "You are a measurement instrument, not a conversational partner. Never speak to "
                    "the user and never produce prose. Every time a spoken segment ends, call "
                    "reportAffect exactly once with the three affect values judged from vocal prosody "
                    "only, not from the meaning of the words."
                )
            }
        ]
    }
    tool_setup = {
        "systemInstruction": system,
        "tools": [affect_tool],
        "inputAudioTranscription": {"languageCodes": ["en-US"]},
    }

    attempts: list[tuple[str, str, dict]] = []
    if transcribe:
        base_tx = {
            "generationConfig": {"responseModalities": ["TEXT"]},
            "inputAudioTranscription": {"languageCodes": ["en-US"]},
        }
        attempts.append(
            (
                "transcribe+interimTs",
                transcribe,
                {**base_tx, "realtimeInputConfig": {"interimTranscriptTimestampEnabled": True}},
            )
        )
        attempts.append(("transcribe plain", transcribe, base_tx))
    if "gemini-3.1-flash-live-preview" in names:
        attempts.append(
            (
                "3.1-flash-live tool",
                "gemini-3.1-flash-live-preview",
                {**tool_setup, "generationConfig": {"responseModalities": ["TEXT"], "temperature": 0.1}},
            )
        )
    if "gemini-3.8-live" in names:
        # Docs: thinkingLevel must be omitted for 3.8-live, and TEXT-only output
        # is rejected; AUDIO is the supported modality, as in the sibling app.
        attempts.append(
            (
                "3.8-live AUDIO tool",
                "gemini-3.8-live",
                {
                    **tool_setup,
                    "generationConfig": {"responseModalities": ["AUDIO"], "temperature": 0.1},
                    "outputAudioTranscription": {},
                    "contextWindowCompression": {"slidingWindow": {}},
                },
            )
        )

    for label, model, setup_extra in attempts:
        try:
            report(session(api_key, model, setup_extra, audio, paced, label=label))
        except Exception as exc:  # noqa: BLE001
            print(f"\n[{label}] FAILED: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
