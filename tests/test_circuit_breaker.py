"""Tests for pipeline._circuit_breaker + the two integration sites
(LLM provider dispatch + Pexels search)."""
from __future__ import annotations

import urllib.request
from unittest.mock import patch, MagicMock

import pytest

from pipeline._circuit_breaker import (
    CLOSED,
    HALF_OPEN,
    OPEN,
    CircuitBreaker,
    CircuitOpenError,
    get_breaker,
    reset_all,
)


# ── Core state machine ────────────────────────────────────────────────────────

class _Clock:
    """Tiny injectable clock for deterministic tests."""
    def __init__(self) -> None:
        self.t = 0.0
    def __call__(self) -> float:
        return self.t
    def advance(self, seconds: float) -> None:
        self.t += seconds


def _flaky_factory(succeed_after: int):
    """A function that fails N times then succeeds, tracking call count."""
    state = {"calls": 0}

    def fn(*args, **kwargs):
        state["calls"] += 1
        if state["calls"] <= succeed_after:
            raise ConnectionError(f"upstream down ({state['calls']})")
        return "ok"

    fn.calls = state  # type: ignore[attr-defined]
    return fn


def test_closed_circuit_passes_calls_through():
    cb = CircuitBreaker(name="t", failure_threshold=3)
    fn = lambda x: x + 1  # noqa: E731
    assert cb.call(fn, 1) == 2
    assert cb.state == CLOSED


def test_failures_below_threshold_stay_closed():
    clock = _Clock()
    cb = CircuitBreaker(name="t", failure_threshold=3, clock=clock)
    boom = _flaky_factory(succeed_after=99)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            cb.call(boom)
    assert cb.state == CLOSED


def test_threshold_failures_open_circuit():
    clock = _Clock()
    cb = CircuitBreaker(name="t", failure_threshold=3, clock=clock)
    boom = _flaky_factory(succeed_after=99)
    for _ in range(3):
        with pytest.raises(ConnectionError):
            cb.call(boom)
    assert cb.state == OPEN


def test_open_circuit_short_circuits_without_calling_fn():
    clock = _Clock()
    cb = CircuitBreaker(name="t", failure_threshold=2, reset_timeout=10, clock=clock)
    boom = _flaky_factory(succeed_after=99)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            cb.call(boom)
    assert cb.state == OPEN
    calls_before = boom.calls["calls"]  # type: ignore[attr-defined]

    with pytest.raises(CircuitOpenError) as exc:
        cb.call(boom)
    # Underlying fn was NOT invoked
    assert boom.calls["calls"] == calls_before  # type: ignore[attr-defined]
    # Error reports remaining cooldown
    assert exc.value.retry_in <= 10.0
    assert exc.value.name == "t"


def test_reset_timeout_transitions_to_half_open_then_closed_on_success():
    clock = _Clock()
    cb = CircuitBreaker(name="t", failure_threshold=2, reset_timeout=5, clock=clock)
    boom = _flaky_factory(succeed_after=2)  # 2 fails then succeeds

    for _ in range(2):
        with pytest.raises(ConnectionError):
            cb.call(boom)
    assert cb.state == OPEN

    # Half the cooldown — still OPEN, fast-fails.
    clock.advance(2.0)
    with pytest.raises(CircuitOpenError):
        cb.call(boom)

    # Cooldown elapsed — first call moves to HALF_OPEN and probes the fn.
    clock.advance(4.0)
    assert cb.call(boom) == "ok"
    assert cb.state == CLOSED


def test_half_open_failure_re_opens_circuit():
    clock = _Clock()
    cb = CircuitBreaker(name="t", failure_threshold=2, reset_timeout=5, clock=clock)
    boom = _flaky_factory(succeed_after=99)  # always fails

    for _ in range(2):
        with pytest.raises(ConnectionError):
            cb.call(boom)
    opened_at_first = cb._opened_at  # type: ignore[attr-defined]

    clock.advance(6.0)  # past cooldown
    # Probe call also fails → re-open with a fresh cooldown anchor
    with pytest.raises(ConnectionError):
        cb.call(boom)
    assert cb.state == OPEN
    assert cb._opened_at > opened_at_first  # type: ignore[attr-defined]


def test_excluded_exceptions_do_not_count_toward_threshold():
    """Config / auth errors must NOT trip the breaker — hammering won't fix."""
    clock = _Clock()
    cb = CircuitBreaker(
        name="t",
        failure_threshold=2,
        excluded_exceptions=(ValueError,),
        clock=clock,
    )

    def bad_config(*a, **kw):
        raise ValueError("bad model name")

    for _ in range(10):
        with pytest.raises(ValueError):
            cb.call(bad_config)
    assert cb.state == CLOSED


def test_reset_returns_to_closed():
    clock = _Clock()
    cb = CircuitBreaker(name="t", failure_threshold=1, clock=clock)
    boom = _flaky_factory(succeed_after=99)
    with pytest.raises(ConnectionError):
        cb.call(boom)
    assert cb.state == OPEN
    cb.reset()
    assert cb.state == CLOSED


def test_snapshot_returns_observable_state():
    cb = CircuitBreaker(name="t", failure_threshold=3, reset_timeout=12)
    snap = cb.snapshot()
    assert snap == {
        "name": "t",
        "state": CLOSED,
        "consecutive_failures": 0,
        "opened_at": 0.0,
        "failure_threshold": 3,
        "reset_timeout": 12,
    }


# ── Registry ──────────────────────────────────────────────────────────────────

def test_get_breaker_is_singleton_per_name():
    reset_all()
    a = get_breaker("svc.a", failure_threshold=2)
    b = get_breaker("svc.a", failure_threshold=99)  # ignored on re-get
    c = get_breaker("svc.b")
    assert a is b
    assert a is not c
    assert a.failure_threshold == 2  # first call wins
    reset_all()


def test_reset_all_clears_registry_and_state():
    reset_all()
    cb = get_breaker("flaky", failure_threshold=1)
    boom = _flaky_factory(succeed_after=99)
    with pytest.raises(ConnectionError):
        cb.call(boom)
    assert cb.state == OPEN
    reset_all()
    fresh = get_breaker("flaky")
    assert fresh.state == CLOSED


# ── LLM provider dispatch integration ─────────────────────────────────────────

def test_llm_provider_get_returns_breaker_wrapped_callable(monkeypatch):
    """A flaky provider should trip its breaker after threshold consecutive
    failures; subsequent calls fast-fail without invoking the underlying fn."""
    reset_all()
    from pipeline import llm_providers

    calls = {"n": 0}

    def fake_call(prompt, model=None):
        calls["n"] += 1
        raise ConnectionError("upstream is down")

    monkeypatch.setitem(llm_providers._FACTORIES, "fakeprov", lambda: fake_call)

    fn = llm_providers.get_provider("fakeprov")

    # 5 connection errors trip the breaker
    for _ in range(5):
        with pytest.raises(ConnectionError):
            fn("hello")
    assert calls["n"] == 5

    # 6th call → CircuitOpenError, fn NOT invoked
    with pytest.raises(CircuitOpenError) as exc:
        fn("hello")
    assert calls["n"] == 5
    assert exc.value.name == "llm:fakeprov"

    reset_all()


def test_llm_provider_breakers_are_isolated_per_provider(monkeypatch):
    """A Gemini outage must NOT trip OpenAI's circuit (anti-pattern)."""
    reset_all()
    from pipeline import llm_providers

    def boom(prompt, model=None):
        raise ConnectionError("gemini down")

    def ok(prompt, model=None):
        return "[]"

    monkeypatch.setitem(llm_providers._FACTORIES, "fakegemini", lambda: boom)
    monkeypatch.setitem(llm_providers._FACTORIES, "fakeopenai", lambda: ok)

    bad = llm_providers.get_provider("fakegemini")
    good = llm_providers.get_provider("fakeopenai")

    for _ in range(5):
        with pytest.raises(ConnectionError):
            bad("x")
    # Gemini circuit OPEN, OpenAI circuit still CLOSED + working
    with pytest.raises(CircuitOpenError):
        bad("x")
    assert good("x") == "[]"

    reset_all()


def test_llm_provider_breaker_excludes_value_error(monkeypatch):
    """Bad model name = ValueError = config error. Don't trip the wire."""
    reset_all()
    from pipeline import llm_providers

    def bad_model(prompt, model=None):
        raise ValueError("unknown model 'nonexistent-9000'")

    monkeypatch.setitem(llm_providers._FACTORIES, "valerr", lambda: bad_model)
    fn = llm_providers.get_provider("valerr")

    for _ in range(20):
        with pytest.raises(ValueError):
            fn("x")
    # Even after 20 ValueErrors, breaker still closed.
    from pipeline._circuit_breaker import _REGISTRY
    assert _REGISTRY["llm:valerr"].state == CLOSED

    reset_all()


# ── Pexels integration ───────────────────────────────────────────────────────

def test_pexels_breaker_opens_after_threshold(monkeypatch):
    """Three consecutive Pexels HTTP failures → fast-fail + don't hit network."""
    reset_all()
    monkeypatch.setenv("PEXELS_API_KEY", "fake")
    from pipeline.broll_search import search_pexels_videos

    calls = {"n": 0}

    def boom(req, timeout=None):
        calls["n"] += 1
        raise ConnectionError("pexels down")

    with patch.object(urllib.request, "urlopen", side_effect=boom):
        for _ in range(3):
            with pytest.raises(ConnectionError):
                search_pexels_videos("ocean")
        assert calls["n"] == 3

        # 4th call → fast-fail, urlopen NOT invoked again
        with pytest.raises(CircuitOpenError) as exc:
            search_pexels_videos("ocean")
        assert calls["n"] == 3
        assert exc.value.name == "api:pexels"

    reset_all()


def test_pexels_breaker_does_not_trip_on_missing_api_key(monkeypatch):
    """Missing PEXELS_API_KEY raises before reaching the breaker — should
    NOT count as a failure (it's a user-fixable config error)."""
    reset_all()
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    from pipeline.broll_search import search_pexels_videos

    for _ in range(20):
        with pytest.raises(RuntimeError, match="PEXELS_API_KEY"):
            search_pexels_videos("x")

    # Breaker for api:pexels was never even constructed
    from pipeline._circuit_breaker import _REGISTRY
    assert "api:pexels" not in _REGISTRY or _REGISTRY["api:pexels"].state == CLOSED

    reset_all()
