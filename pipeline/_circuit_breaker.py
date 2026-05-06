"""Tiny in-memory circuit breaker for third-party API calls.

Why this exists
---------------
Cliper calls third-party APIs (LLM providers, Pexels) on free/low-quota tiers.
When one of those is throttling or down, hammering it from queued dashboard
jobs:
  1. Wastes user-facing latency on doomed calls,
  2. Burns rate-limit headroom that delays recovery, and
  3. Risks the provider escalating us to a longer cooldown.

The breaker turns a stretch of consecutive failures into a fast-fail window.
After ``reset_timeout`` seconds the breaker probes once (HALF_OPEN); a passing
probe closes the circuit, a failing probe re-opens it.

Scope (deliberately narrow):
  - In-process, single-user. No Redis backing — cliper is local-first.
  - Sync only. The two use sites (LLM dispatch + Pexels search) are sync.
  - One breaker per *named* dependency so a Gemini outage doesn't trip
    OpenAI's circuit (anti-pattern: shared/global breaker).
  - Excludes "expected" exceptions (config errors, missing keys, schema
    validation) so user mistakes don't trip the wire (anti-pattern: 4xx
    tripping the breaker).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, TypeVar


T = TypeVar("T")

CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


class CircuitOpenError(RuntimeError):
    """Raised when a call is short-circuited because the breaker is OPEN."""

    def __init__(self, name: str, retry_in: float) -> None:
        super().__init__(
            f"circuit '{name}' is OPEN; retry in {retry_in:.1f}s"
        )
        self.name = name
        self.retry_in = retry_in


@dataclass
class CircuitBreaker:
    """A 3-state breaker keyed by ``name``.

    Defaults are conservative: 5 consecutive failures trips, 30s cooldown.
    Tune per use site — Pexels (200 req/hr) wants a tighter
    ``failure_threshold`` than Gemini (60 req/min) might.

    Pass ``excluded_exceptions`` to opt specific error classes out of the
    failure tally — config / auth / 4xx style errors should never trip the
    breaker because hammering won't fix them and the user can correct them.

    ``clock`` is injectable so tests don't need ``time.sleep``.
    """

    name: str
    failure_threshold: int = 5
    reset_timeout: float = 30.0
    excluded_exceptions: tuple[type[BaseException], ...] = ()
    clock: Callable[[], float] = field(default=time.monotonic)

    # Mutable state — guarded by ``_lock``.
    state: str = CLOSED
    _consecutive_failures: int = 0
    _opened_at: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def call(self, fn: Callable[..., T], /, *args: Any, **kwargs: Any) -> T:
        """Run ``fn(*args, **kwargs)`` through the breaker.

        Raises :class:`CircuitOpenError` immediately if the breaker is OPEN
        and the cooldown hasn't elapsed. Otherwise calls through; counts
        non-excluded exceptions as failures.
        """
        self._before_call()
        try:
            result = fn(*args, **kwargs)
        except self.excluded_exceptions:
            # User/config error — don't penalize the dependency.
            raise
        except BaseException:
            self._on_failure()
            raise
        else:
            self._on_success()
            return result

    # ── State accessors ────────────────────────────────────────────────────

    def reset(self) -> None:
        """Force back to CLOSED. Useful for tests + admin endpoints."""
        with self._lock:
            self.state = CLOSED
            self._consecutive_failures = 0
            self._opened_at = 0.0

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-friendly dict for logging or a status endpoint."""
        with self._lock:
            return {
                "name": self.name,
                "state": self.state,
                "consecutive_failures": self._consecutive_failures,
                "opened_at": self._opened_at,
                "failure_threshold": self.failure_threshold,
                "reset_timeout": self.reset_timeout,
            }

    # ── Internals ──────────────────────────────────────────────────────────

    def _before_call(self) -> None:
        with self._lock:
            if self.state == OPEN:
                elapsed = self.clock() - self._opened_at
                if elapsed < self.reset_timeout:
                    raise CircuitOpenError(
                        self.name, retry_in=self.reset_timeout - elapsed
                    )
                # Cooldown elapsed → allow ONE probe through.
                self.state = HALF_OPEN

    def _on_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self.state = CLOSED

    def _on_failure(self) -> None:
        with self._lock:
            if self.state == HALF_OPEN:
                # Probe failed — back to OPEN immediately, restart cooldown.
                self._opened_at = self.clock()
                self.state = OPEN
                return
            self._consecutive_failures += 1
            if self._consecutive_failures >= self.failure_threshold:
                self._opened_at = self.clock()
                self.state = OPEN


# ── Per-name registry ─────────────────────────────────────────────────────────

_REGISTRY: dict[str, CircuitBreaker] = {}
_REGISTRY_LOCK = threading.Lock()


def get_breaker(
    name: str,
    *,
    failure_threshold: int = 5,
    reset_timeout: float = 30.0,
    excluded_exceptions: Iterable[type[BaseException]] = (),
) -> CircuitBreaker:
    """Get or create a singleton breaker for ``name``.

    The first caller's parameters win — subsequent gets ignore the kwargs
    and return the existing instance. This matches how breakers are usually
    declared at module scope per dependency.
    """
    with _REGISTRY_LOCK:
        existing = _REGISTRY.get(name)
        if existing is not None:
            return existing
        cb = CircuitBreaker(
            name=name,
            failure_threshold=failure_threshold,
            reset_timeout=reset_timeout,
            excluded_exceptions=tuple(excluded_exceptions),
        )
        _REGISTRY[name] = cb
        return cb


def reset_all() -> None:
    """Clear the registry — for tests only."""
    with _REGISTRY_LOCK:
        for cb in _REGISTRY.values():
            cb.reset()
        _REGISTRY.clear()
