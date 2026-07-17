"""Structured errors that can safely cross Durable Functions boundaries."""

from __future__ import annotations

from dataclasses import asdict, dataclass


class ErrorClass:
    AUTHENTICATION = "AUTHENTICATION"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    ILLEGAL_TRANSITION = "ILLEGAL_TRANSITION"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    PROMPT_LOCK = "PROMPT_LOCK"
    TOOL_DEGRADED = "TOOL_DEGRADED"
    VALIDATION = "VALIDATION"
    UNHANDLED = "UNHANDLED"


@dataclass(slots=True)
class AgentError(Exception):
    errorClass: str
    runId: str
    stepId: str
    hint: str

    def __post_init__(self) -> None:
        # Explicit base call avoids the zero-argument super()/slots interaction in
        # dataclass-generated exception initializers on supported Python versions.
        Exception.__init__(self, self.hint)

    def to_dict(self) -> dict[str, str]:
        return asdict(self)
