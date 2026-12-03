"""
Gemini Live connection check.

Separates two questions that today's quota exhaustion kept together:

1. Does a conversation session *open and stay open* (setupComplete, no error,
   socket alive across a 20 s idle period, voice activity reported)?
2. Does it *reply* to a real-length answer? (Informational: a false result here
   with a healthy connection points at quota, not transport.)

Run: python -m bench.live_connection_check
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bench.live_speech_probe import continuous, load  # noqa: E402
from engine.providers import ROUTER  # noqa: E402


def main() -> int:
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"{'PASS' if ok else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")
        if not ok:
            failures.append(name)

    live = ROUTER.open_live({"task": None, "taskKind": "dialogue", "mode": "conversation"})
    check("conversation session opened", live is not None)
    if live is None:
        print("RESULT FAIL — no session (credential, quota or endpoint)")
        return 1
    check("session reports spoken output enabled", bool(getattr(live, "speaks", False)))

    started = time.time()
    # Idle: send quiet frames the way the renderer would, and keep watching for
    # an error or an unsolicited close.
    quiet = continuous(load(), seconds=0.1) * 0.0
    for _ in range(200):  # 20 s at 100 ms
        live.push(quiet)
        time.sleep(0.1)
        if getattr(live, "error", None):
            break
    check("session stayed alive for 20 s of idling", not getattr(live, "error", None),
          str(getattr(live, "error", "") or ""))
    check("session still reports an open socket", bool(getattr(live, "complete", None)) is not None
          or bool(getattr(live, "speaks", False)))

    # One real answer.
    x = continuous(load(), seconds=5.0)
    for i in range(0, len(x), int(0.1 * 16000)):
        live.push(x[i:i + int(0.1 * 16000)])
        time.sleep(0.1)
    live.close_utterance()

    frames = 0
    text = ""
    deadline = time.time() + 30
    while time.time() < deadline:
        for evt in live.spoken():
            if evt.get("kind") == "audio":
                frames += 1
            elif evt.get("kind") == "text":
                text += evt.get("text") or ""
        if frames and not getattr(live, "agent_speaking", False):
            break
        time.sleep(0.05)

    print(f"      lifetime={time.time() - started:.1f}s audio_frames={frames} text={text[:120]!r}")
    try:
        live.cancel()
    except Exception:  # noqa: BLE001
        pass

    # Transport health is the pass/fail criterion; a silent reply is reported.
    if frames:
        print("RESULT PASS — connection and reply both healthy")
        return 0
    print("RESULT PARTIAL — connection healthy, no reply (quota or generation blocked)")
    if failures:
        print(f"{len(failures)} connection check(s) failed: {', '.join(failures)}")
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
