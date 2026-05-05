"""
Endpoint state container and scanner.

The scanner is intentionally simple:
    * sequential pings (sufficient for a handful of targets),
    * fixed-size deque per endpoint as the rolling history,
    * a `threading.Lock` so the renderer can read snapshots while a
      scan is running.

No persistence: history is RAM-only and resets on restart.
"""
from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Deque, Optional

from .probes import ping_host

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Endpoint:
    """A monitored target. Immutable on purpose."""
    name: str
    target: str


@dataclass
class EndpointState:
    """Mutable per-endpoint state owned by the Scanner."""
    endpoint: Endpoint
    history: Deque[bool] = field(default_factory=deque)
    last_checked: Optional[datetime] = None

    @property
    def last_result(self) -> Optional[bool]:
        return self.history[-1] if self.history else None


class Scanner:
    """
    Holds the live state for every endpoint and provides `scan_once()`
    to refresh it.

    Thread-safety: `scan_once()` writes under a lock; `snapshot()`
    returns deep-enough copies for the renderer to use without the
    lock held.
    """

    def __init__(
        self,
        endpoints: list[Endpoint],
        history_size: int = 3,
        ping_timeout_s: float = 1.0,
        probe: Callable[[str, float], bool] = ping_host,
    ) -> None:
        if history_size < 1:
            raise ValueError("history_size must be >= 1")

        self._history_size: int = history_size
        self._ping_timeout_s: float = ping_timeout_s
        self._probe: Callable[[str, float], bool] = probe
        self._lock: threading.Lock = threading.Lock()
        self._last_scan_at: Optional[datetime] = None

        self._states: dict[str, EndpointState] = {
            ep.name: EndpointState(
                endpoint=ep,
                history=deque(maxlen=history_size),
            )
            for ep in endpoints
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @property
    def history_size(self) -> int:
        return self._history_size

    @property
    def last_scan_at(self) -> Optional[datetime]:
        with self._lock:
            return self._last_scan_at

    def scan_once(self) -> None:
        """Run all probes sequentially and update internal state."""
        log.debug("scan_once: starting sweep over %d endpoints", len(self._states))
        results: list[tuple[str, bool, datetime]] = []
        for state in self._states.values():
            ok = self._probe(state.endpoint.target, self._ping_timeout_s)
            results.append((state.endpoint.name, ok, datetime.now()))
            log.info(
                "probe %s (%s) -> %s",
                state.endpoint.name, state.endpoint.target,
                "OK" if ok else "FAIL",
            )

        with self._lock:
            for name, ok, ts in results:
                st = self._states[name]
                st.history.append(ok)
                st.last_checked = ts
            self._last_scan_at = datetime.now()

    def snapshot(self) -> list[EndpointState]:
        """
        Return a list of EndpointState clones safe to read outside
        the lock. Order matches the construction order.
        """
        with self._lock:
            return [
                EndpointState(
                    endpoint=st.endpoint,
                    history=deque(st.history, maxlen=self._history_size),
                    last_checked=st.last_checked,
                )
                for st in self._states.values()
            ]
