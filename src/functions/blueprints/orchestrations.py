"""Deterministic story saga with three human gates and bounded remediation.

Determinism rules: use `context.current_utc_datetime` (never wall-clock time),
never generate UUIDs/random values, never read environment variables, and put
all I/O in activities. Receivers mint run IDs before starting the orchestration.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Generator

import azure.durable_functions as df

from shared import states


bp = df.Blueprint()
RETRY = df.RetryOptions(first_retry_interval_in_milliseconds=5000, max_number_of_attempts=3)


def _activity(context: df.DurableOrchestrationContext, name: str, payload: dict[str, Any]) -> Any:
    return context.call_activity_with_retry(name, RETRY, payload)


def transition(context: df.DurableOrchestrationContext, run: dict[str, Any], state: str, step_id: str, detail: dict[str, Any] | None = None) -> Generator[Any, Any, None]:
    payload = {"runId": run["runId"], "storyKey": run["storyKey"], "state": state, "stepId": step_id, "detail": detail or {}}
    persisted = yield _activity(context, "persist_state", payload)
    yield _activity(context, "bronze_log", {**payload, "eventType": "state_transition", "transition": persisted})
    yield _activity(context, "mirror_to_jira", payload)


def _park_for_directive(context: df.DurableOrchestrationContext, run: dict[str, Any], state: str, step_id: str, detail: dict[str, Any]) -> Generator[Any, Any, bool]:
    yield from transition(context, run, state, step_id, detail)
    directive = yield context.wait_for_external_event("HumanDirective")
    if str((directive or {}).get("action", "")).lower() in {"abandon", "cancel", "stop"}:
        yield from transition(context, run, states.ABANDONED_BY_HUMAN, step_id, {"directive": directive})
        return False
    yield from transition(context, run, states.RUNNING, step_id, {"resumedBy": directive})
    return True


def run_step(context: df.DurableOrchestrationContext, run: dict[str, Any], role: str, phase: str, step_id: str, extra: dict[str, Any] | None = None) -> Generator[Any, Any, dict[str, Any] | None]:
    status_to_state = {
        "paused_budget": states.PAUSED_BUDGET,
        "parked_needs_human": states.PARKED_NEEDS_HUMAN,
        "tool_degraded": states.PARKED_TOOL_DEGRADED,
        "model_unavailable": states.PARKED_MODEL_UNAVAILABLE,
        "rai_review": states.PARKED_RAI_REVIEW,
    }
    while True:
        result = yield _activity(
            context,
            "invoke_agent",
            {"runId": run["runId"], "storyKey": run["storyKey"], "stepId": step_id, "role": role, "phase": phase, "tokensUsed": run.get("tokensUsed", 0), "context": extra or {}},
        )
        run["tokensUsed"] = result.get("tokensTotal", run.get("tokensUsed", 0))
        status = result.get("status", "parked_needs_human")
        if status == "success":
            return result
        parked_state = status_to_state.get(status, states.PARKED_NEEDS_HUMAN)
        resumed = yield from _park_for_directive(context, run, parked_state, step_id, {"agentResult": result})
        if not resumed:
            return None


def wait_gate(context: df.DurableOrchestrationContext, run: dict[str, Any], gate: int, step_id: str) -> Generator[Any, Any, dict[str, Any]]:
    gate_event = f"Gate{gate}Decision"
    gate_task = context.wait_for_external_event(gate_event)
    escalate_hours = int(run.get("gateEscalateHours", 24))
    park_hours = int(run.get("gateParkHours", 72))
    while True:
        spec_task = context.wait_for_external_event("SpecChanged")
        first_timer = context.create_timer(context.current_utc_datetime + timedelta(hours=escalate_hours))
        winner = yield context.task_any([gate_task, spec_task, first_timer])
        if winner == gate_task:
            first_timer.cancel()
            return gate_task.result
        if winner == spec_task:
            first_timer.cancel()
            resumed = yield from _park_for_directive(context, run, states.PARKED_SPEC_DRIFT, step_id, {"specChanged": spec_task.result})
            if not resumed:
                return {"abandoned": True}
            continue

        yield _activity(context, "escalate", {"runId": run["runId"], "storyKey": run["storyKey"], "stepId": step_id, "gate": gate_event, "hours": escalate_hours})
        second_timer = context.create_timer(context.current_utc_datetime + timedelta(hours=max(park_hours - escalate_hours, 0)))
        winner = yield context.task_any([gate_task, spec_task, second_timer])
        if winner == gate_task:
            second_timer.cancel()
            return gate_task.result
        if winner == spec_task:
            second_timer.cancel()
            resumed = yield from _park_for_directive(context, run, states.PARKED_SPEC_DRIFT, step_id, {"specChanged": spec_task.result})
            if not resumed:
                return {"abandoned": True}
            continue
        yield from transition(context, run, states.PARKED_GATE_TIMEOUT, step_id, {"gate": gate_event, "hours": park_hours})
        # Parking does not terminate the run and never decides the gate. The original
        # gate task remains live; a later human decision resumes this exact saga.
        decision = yield gate_task
        return decision


def gated_phase(context: df.DurableOrchestrationContext, run: dict[str, Any], gate: int, role: str, phase: str, step_id: str) -> Generator[Any, Any, bool]:
    waiting_state = getattr(states, f"AWAITING_GATE_{gate}")
    yield from transition(context, run, waiting_state, step_id)
    decision = yield from wait_gate(context, run, gate, step_id)
    remediation = 0
    ceiling = int(run.get("remediationCeiling", 3))
    while not decision.get("approved", False):
        if decision.get("abandoned"):
            return False
        if remediation >= ceiling:
            resumed = yield from _park_for_directive(context, run, states.PARKED_NEEDS_HUMAN, step_id, {"reason": "remediation ceiling reached", "decision": decision})
            if not resumed:
                return False
            remediation = 0
        else:
            yield from transition(context, run, states.RUNNING, step_id, {"gateRejected": gate, "decision": decision})
        result = yield from run_step(context, run, role, f"{phase}_remediation", f"{step_id}-r{remediation + 1}", {"reviewerDecision": decision})
        if result is None:
            return False
        remediation += 1
        yield from transition(context, run, waiting_state, step_id, {"remediation": remediation})
        decision = yield from wait_gate(context, run, gate, step_id)
    yield _activity(context, "read_back", {"runId": run["runId"], "storyKey": run["storyKey"], "event": f"Gate{gate}Decision", "decision": decision})
    yield from transition(context, run, states.RUNNING, step_id, {"gateApproved": gate, "decision": decision})
    return True


@bp.orchestration_trigger(context_name="context")
def story_saga(context: df.DurableOrchestrationContext) -> Generator[Any, Any, dict[str, Any]]:
    incoming = context.get_input() or {}
    settings = incoming.get("settings", {})
    run = {
        "runId": incoming["runId"],
        "storyKey": incoming["storyKey"],
        "tokensUsed": 0,
        "gateEscalateHours": settings.get("gateEscalateHours", 24),
        "gateParkHours": settings.get("gateParkHours", 72),
        "remediationCeiling": settings.get("remediationCeiling", 3),
    }
    try:
        lock = yield _activity(context, "gate0_lock", {**run, "models": ["gpt-5-mini", "gpt-5"]})
        if not lock.get("locked"):
            yield from transition(context, run, states.FAILED_PROMPT_LOCK, "gate0", {"reason": lock.get("reason")})
            return {"runId": run["runId"], "state": states.FAILED_PROMPT_LOCK}

        yield from transition(context, run, states.RUNNING, "start", {"gate0": lock.get("gate0")})
        yield _activity(context, "read_back", {**run, "event": "start", "hint": incoming.get("hint", {})})

        if (yield from run_step(context, run, "coder", "implementation", "coder")) is None:
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}
        if not (yield from gated_phase(context, run, 1, "coder", "implementation", "gate1")):
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}

        if (yield from run_step(context, run, "qe", "validation", "qe")) is None:
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}
        if not (yield from gated_phase(context, run, 2, "qe", "validation", "gate2")):
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}

        if (yield from run_step(context, run, "devops", "preprod", "devops-preprod")) is None:
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}
        if not (yield from gated_phase(context, run, 3, "devops", "preprod", "gate3")):
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}

        # `deploy_prod` is unlocked only after the verified Gate 3 decision. Day one
        # uses the stub invoker and records release evidence without real deployment.
        if (yield from run_step(context, run, "devops", "release", "devops-release")) is None:
            return {"runId": run["runId"], "state": states.ABANDONED_BY_HUMAN}
        yield from transition(context, run, states.COMPLETED, "complete")
        return {"runId": run["runId"], "state": states.COMPLETED, "tokensUsed": run["tokensUsed"]}
    except Exception as exc:
        error = {"errorClass": "UNHANDLED", "runId": run["runId"], "stepId": "saga", "hint": f"{type(exc).__name__}: {exc}"}
        yield _activity(context, "compensate", {"runId": run["runId"], "storyKey": run["storyKey"], "stepId": "saga", "error": error})
        yield from transition(context, run, states.failed("UNHANDLED"), "saga", error)
        return {"runId": run["runId"], "state": states.failed("UNHANDLED"), "error": error}
