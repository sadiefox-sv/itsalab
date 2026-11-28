"""
util.py - small helpers shared by several files.

The important one is `Cached`. A wall display must NEVER go blank just
because the internet blipped for a minute. So every data source is wrapped
in a Cached object that:
  * remembers the last answer for `ttl` seconds (so we don't hammer the
    MTA / weather servers every time the screen refreshes), and
  * if a refresh FAILS, keeps showing the last good answer but marks it
    `stale: True` so the screen can show a little "old data" hint.
"""

import logging
import threading
import time

log = logging.getLogger("foxdash")


class Cached:
    def __init__(self, name, fn, ttl):
        self.name = name          # used in log messages
        self.fn = fn              # function that fetches fresh data
        self.ttl = ttl            # seconds to reuse an answer
        self._lock = threading.Lock()  # one refresh at a time
        self._value = None        # last good data
        self._time = 0.0          # when we got it (time.time())
        self._error = None        # last error message, if any

    def get(self):
        """Return an envelope: {"ok", "stale", "error", "data"}."""
        with self._lock:
            age = time.time() - self._time
            if self._value is not None and age < self.ttl:
                return self._envelope(stale=False)
            try:
                self._value = self.fn()
                self._time = time.time()
                self._error = None
                return self._envelope(stale=False)
            except Exception as e:  # noqa: BLE001 - we really do want all errors
                self._error = f"{type(e).__name__}: {e}"
                log.warning("source %s failed: %s", self.name, self._error)
                # Wait a short time before retrying so a dead server
                # doesn't make every screen refresh slow.
                self._time = time.time() - self.ttl + 15
                if self._value is not None:
                    return self._envelope(stale=True)
                return {"ok": False, "stale": False,
                        "error": self._error, "data": None}

    def _envelope(self, stale):
        return {"ok": True, "stale": stale, "error": self._error,
                "data": self._value}
