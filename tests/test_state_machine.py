from __future__ import annotations

import pytest

from shared.errors import AgentError
from shared import states


EXPECTED_FIXED = {
    "RUNNING",
    "AWAITING_GATE_1",
    "AWAITING_GATE_2",
    "AWAITING_GATE_3",
    "PAUSED_BUDGET",
    "PARKED_NEEDS_HUMAN",
    "PARKED_RAI_REVIEW",
    "PARKED_SPEC_DRIFT",
    "PARKED_GATE_TIMEOUT",
    "PARKED_TOOL_DEGRADED",
    "PARKED_MODEL_UNAVAILABLE",
    "COMPLETED",
    "FAILED_STALE",
    "FAILED_PROMPT_LOCK",
    "ABANDONED_BY_HUMAN",
}


def test_appendix_b_fixed_names_are_pinned() -> None:
    assert states.FIXED_STATES == EXPECTED_FIXED
    assert states.failed("reason") == "FAILED_REASON"


@pytest.mark.parametrize(
    ("previous", "target"),
    [
        (None, states.RUNNING),
        (states.RUNNING, states.AWAITING_GATE_1),
        (states.AWAITING_GATE_1, states.RUNNING),
        (states.RUNNING, states.PAUSED_BUDGET),
        (states.PAUSED_BUDGET, states.RUNNING),
        (states.PARKED_GATE_TIMEOUT, states.RUNNING),
        (states.RUNNING, states.COMPLETED),
        (states.RUNNING, states.failed("unhandled")),
    ],
)
def test_legal_transitions(previous: str | None, target: str) -> None:
    states.assert_transition(previous, target, "run", "step")


@pytest.mark.parametrize(
    ("previous", "target"),
    [
        (None, states.AWAITING_GATE_1),
        (states.AWAITING_GATE_1, states.AWAITING_GATE_2),
        (states.COMPLETED, states.RUNNING),
        (states.FAILED_STALE, states.RUNNING),
    ],
)
def test_illegal_transitions(previous: str | None, target: str) -> None:
    with pytest.raises(AgentError):
        states.assert_transition(previous, target, "run", "step")


@pytest.mark.parametrize("reason", ["", "bad!", "two/parts"])
def test_failed_reason_validator(reason: str) -> None:
    with pytest.raises(ValueError):
        states.failed(reason)


def test_terminal_and_parked_tables() -> None:
    assert states.is_terminal(states.COMPLETED)
    assert states.is_terminal(states.ABANDONED_BY_HUMAN)
    assert states.is_terminal(states.failed("model_crash"))
    assert not states.is_terminal(states.PARKED_NEEDS_HUMAN)
    assert states.is_parked(states.PARKED_NEEDS_HUMAN)
    assert states.is_parked(states.PARKED_SPEC_DRIFT)
    assert not states.is_parked(states.PAUSED_BUDGET)
