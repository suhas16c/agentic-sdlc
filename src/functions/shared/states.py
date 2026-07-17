"""Run-state vocabulary and transition guard from ADD Appendix B."""

from __future__ import annotations

import re

from shared.errors import AgentError, ErrorClass

RUNNING = "RUNNING"
AWAITING_GATE_1 = "AWAITING_GATE_1"
AWAITING_GATE_2 = "AWAITING_GATE_2"
AWAITING_GATE_3 = "AWAITING_GATE_3"
PAUSED_BUDGET = "PAUSED_BUDGET"
PARKED_NEEDS_HUMAN = "PARKED_NEEDS_HUMAN"
PARKED_RAI_REVIEW = "PARKED_RAI_REVIEW"
PARKED_SPEC_DRIFT = "PARKED_SPEC_DRIFT"
PARKED_GATE_TIMEOUT = "PARKED_GATE_TIMEOUT"
PARKED_TOOL_DEGRADED = "PARKED_TOOL_DEGRADED"
PARKED_MODEL_UNAVAILABLE = "PARKED_MODEL_UNAVAILABLE"
COMPLETED = "COMPLETED"
FAILED_STALE = "FAILED_STALE"
FAILED_PROMPT_LOCK = "FAILED_PROMPT_LOCK"
ABANDONED_BY_HUMAN = "ABANDONED_BY_HUMAN"

FIXED_STATES = frozenset(
    {
        RUNNING,
        AWAITING_GATE_1,
        AWAITING_GATE_2,
        AWAITING_GATE_3,
        PAUSED_BUDGET,
        PARKED_NEEDS_HUMAN,
        PARKED_RAI_REVIEW,
        PARKED_SPEC_DRIFT,
        PARKED_GATE_TIMEOUT,
        PARKED_TOOL_DEGRADED,
        PARKED_MODEL_UNAVAILABLE,
        COMPLETED,
        FAILED_STALE,
        FAILED_PROMPT_LOCK,
        ABANDONED_BY_HUMAN,
    }
)

_FAILED_PATTERN = re.compile(r"^FAILED_[A-Z][A-Z0-9_]*$")
_WAITING = {AWAITING_GATE_1, AWAITING_GATE_2, AWAITING_GATE_3}
_PARKED = {
    PARKED_NEEDS_HUMAN,
    PARKED_RAI_REVIEW,
    PARKED_SPEC_DRIFT,
    PARKED_GATE_TIMEOUT,
    PARKED_TOOL_DEGRADED,
    PARKED_MODEL_UNAVAILABLE,
}
_NON_TERMINAL = {RUNNING, *_WAITING, PAUSED_BUDGET, *_PARKED}

# The step document carries the phase; this map prevents gate-to-gate skipping while
# allowing RUNNING to enter the gate appropriate to that phase.
LEGAL_TRANSITIONS: dict[str, frozenset[str]] = {
    RUNNING: frozenset({RUNNING, *_WAITING, PAUSED_BUDGET, *_PARKED, COMPLETED}),
    **{state: frozenset({state, RUNNING, *_PARKED}) for state in _WAITING},
    PAUSED_BUDGET: frozenset({PAUSED_BUDGET, RUNNING, *_PARKED}),
    **{state: frozenset({state, RUNNING, PAUSED_BUDGET, *_PARKED}) for state in _PARKED},
}


def failed(reason: str) -> str:
    normalized = reason.strip().upper().replace("-", "_").replace(" ", "_")
    candidate = f"FAILED_{normalized}"
    if not normalized or not _FAILED_PATTERN.fullmatch(candidate):
        raise ValueError(f"Invalid failure reason: {reason!r}")
    return candidate


def is_terminal(state: str) -> bool:
    return state in {COMPLETED, ABANDONED_BY_HUMAN} or bool(_FAILED_PATTERN.fullmatch(state))


def is_parked(state: str) -> bool:
    return state in _PARKED


def is_valid(state: str) -> bool:
    return state in FIXED_STATES or bool(_FAILED_PATTERN.fullmatch(state))


def assert_transition(previous: str | None, target: str, run_id: str = "", step_id: str = "") -> None:
    if not is_valid(target):
        raise AgentError(ErrorClass.ILLEGAL_TRANSITION, run_id, step_id, f"Unknown state {target}")
    if previous is None:
        if target != RUNNING and not is_terminal(target):
            raise AgentError(ErrorClass.ILLEGAL_TRANSITION, run_id, step_id, f"A run must start in {RUNNING}")
        return
    if is_terminal(previous):
        raise AgentError(ErrorClass.ILLEGAL_TRANSITION, run_id, step_id, f"Terminal state {previous} is immutable")
    if is_terminal(target):
        return
    if previous not in _NON_TERMINAL or target not in LEGAL_TRANSITIONS[previous]:
        raise AgentError(ErrorClass.ILLEGAL_TRANSITION, run_id, step_id, f"Illegal transition {previous} -> {target}")
