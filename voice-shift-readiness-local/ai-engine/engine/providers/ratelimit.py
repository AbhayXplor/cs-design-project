"""
Provider call budget.

The Gemini key this runs on enforces a small requests-per-minute quota, and the
first version of the Live integration treated every model attempt as free. That
is what made check-ins fail: a ten-task protocol opened several sessions and the
batch fallback added more calls, so the fourth minute-boundary request came back
`429` and the take silently lost its transcript.

This limiter is the single gate every cloud call passes through — live session
attempts and batch requests alike — so the engine never exceeds the configured
budget no matter how many tasks, retries or fallbacks are in flight. Waiting is
preferable to failing: a check-in that runs 20 s slower is useful, one that loses
its evidence is not.

Only cloud calls are limited. Local DSP and the local models are unmetered.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class RateLimiter:
    """At most `limit` calls in any rolling `window` seconds.

    `acquire()` blocks until a slot is free and returns how long it waited, so
    callers can report the cost. The queue is fair: waiters are served in arrival
    order because they contend on the same condition variable.
    """

    def __init__(self, limit: int = 3, window: float = 60.0) -> None:
        self.limit = max(1, int(limit))
        self.window = max(1.0, float(window))
        self._lock = threading.Condition()
        self._calls: deque[float] = deque()
        self._waited = 0
        self._granted = 0
        self._last_wait = 0.0

    # ------------------------------------------------------------------ config
    def configure(self, limit: int | None = None, window: float | None = None) -> None:
        with self._lock:
            if limit is not None:
                self.limit = max(1, int(limit))
            if window is not None:
                self.window = max(1.0, float(window))

    def _purge(self, now: float) -> None:
        cutoff = now - self.window
        while self._calls and self._calls[0] <= cutoff:
            self._calls.popleft()

    # ------------------------------------------------------------------ budget
    def acquire(self, timeout: float | None = None) -> float | None:
        """Block until a call is allowed.

        Returns the seconds spent waiting, or None when `timeout` expired before
        a slot freed up — in which case **no** slot was taken and the caller must
        not make the call. Returning as though granted would spend the budget on
        a call that never happened and let the real count drift over the limit.
        """
        started = time.monotonic()
        deadline = started + timeout if timeout else None
        with self._lock:
            while True:
                now = time.monotonic()
                self._purge(now)
                if len(self._calls) < self.limit:
                    self._calls.append(now)
                    self._granted += 1
                    waited = now - started
                    self._last_wait = waited
                    self._waited += waited
                    # Everyone blocked on the condition gets a fresh look now
                    # that a slot is gone; they re-check and wait again.
                    self._lock.notify_all()
                    return waited
                # Wake up when the oldest call leaves the window.
                sleep_for = self._calls[0] + self.window - now
                if deadline is not None and now + sleep_for > deadline:
                    return None
                self._lock.wait(timeout=max(0.02, min(sleep_for, 5.0)))

    def try_acquire(self) -> bool:
        with self._lock:
            now = time.monotonic()
            self._purge(now)
            if len(self._calls) < self.limit:
                self._calls.append(now)
                self._granted += 1
                return True
            return False

    # ------------------------------------------------------------------- state
    def state(self) -> dict:
        with self._lock:
            now = time.monotonic()
            self._purge(now)
            used = len(self._calls)
            reset = round(self._calls[0] + self.window - now, 1) if self._calls else 0.0
            return {
                "limit": self.limit,
                "windowSec": self.window,
                "used": used,
                "remaining": max(0, self.limit - used),
                "resetInSec": max(0.0, reset),
                "granted": self._granted,
                "waitedSec": round(self._waited, 1),
                "lastWaitSec": round(self._last_wait, 2),
                "windowSec": self.window,
            }
