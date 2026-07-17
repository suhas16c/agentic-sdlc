"""Thin I/O activities. Orchestrators contain no direct external I/O."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import azure.durable_functions as df

from shared import agent_invoker, bronze, config, hashing, jira_mirror, states
from shared.cosmos_store import get_stores


bp = df.Blueprint()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@bp.activity_trigger(input_name="payload")
def gate0_lock(payload: dict[str, Any]) -> dict[str, Any]:
    run_id = payload["runId"]
    prompt_dir = config.prompts_dir()
    try:
        l1 = (prompt_dir / "L1_system.md").read_bytes()
        l2s = {name: (prompt_dir / name).read_bytes() for name in ("L2_coder.md", "L2_qe.md", "L2_devops.md")}
        lock = hashing.gate0_hash(l1, l2s, payload.get("models", ["gpt-5-mini", "gpt-5"]))
        store = get_stores()
        current = store.get_run(run_id)
        if current and current.get("gate0", {}).get("sha256") not in {None, lock["sha256"]}:
            return {"locked": False, "reason": "Existing Gate 0 hash differs", "gate0": lock}
        document = current or {
            "id": run_id,
            "runId": run_id,
            "storyId": payload["storyKey"],
            "type": "run",
            "stateHistory": [],
            "tokens": {"used": 0, "cap": config.integer("RUN_TOKEN_CAP", 200000)},
        }
        document.update({"gate0": {**lock, "lockedAt": _now()}, "lastHeartbeat": _now()})
        store.upsert_run(document)
        return {"locked": True, "gate0": lock}
    except Exception as exc:
        return {"locked": False, "reason": f"{type(exc).__name__}: {exc}"}


@bp.activity_trigger(input_name="payload")
def read_back(payload: dict[str, Any]) -> dict[str, Any]:
    # Phase-4 seam: re-read Jira/Confluence/GitHub through a platform service and
    # compare authoritative facts to the webhook hint before any effect.
    return {"verified": True, "mode": "day-one-stub", "storyKey": payload.get("storyKey"), "event": payload.get("event")}


@bp.activity_trigger(input_name="payload")
def invoke_agent(payload: dict[str, Any]) -> dict[str, Any]:
    result = agent_invoker.invoke(payload)
    run_id = payload["runId"]
    step_id = payload["stepId"]
    store = get_stores()
    run = store.get_run(run_id) or {"id": run_id, "runId": run_id, "storyId": payload["storyKey"], "stateHistory": []}
    used = int(run.get("tokens", {}).get("used", 0)) + int(result.get("tokensUsed", 0))
    run["tokens"] = {"used": used, "cap": config.integer("RUN_TOKEN_CAP", 200000)}
    run["lastHeartbeat"] = result.get("heartbeat", _now())
    store.upsert_run(run)
    store.upsert_step(
        {
            "id": f"{run_id}:{step_id}",
            "runId": run_id,
            "storyId": payload["storyKey"],
            "stepId": step_id,
            "role": payload.get("role"),
            "phase": payload.get("phase"),
            "status": result.get("status"),
            "result": result,
            "updatedAt": _now(),
        }
    )
    return {**result, "tokensTotal": used}


@bp.activity_trigger(input_name="payload")
def persist_state(payload: dict[str, Any]) -> dict[str, Any]:
    store = get_stores()
    run_id = payload["runId"]
    current = store.get_run(run_id) or {
        "id": run_id,
        "runId": run_id,
        "storyId": payload["storyKey"],
        "type": "run",
        "stateHistory": [],
        "tokens": {"used": 0, "cap": config.integer("RUN_TOKEN_CAP", 200000)},
    }
    previous = current.get("state")
    history = current.setdefault("stateHistory", [])
    if history and history[-1].get("to") == payload["state"] and history[-1].get("stepId") == payload["stepId"]:
        return history[-1]
    states.assert_transition(previous, payload["state"], run_id, payload["stepId"])
    transition = {"from": previous, "to": payload["state"], "stepId": payload["stepId"], "at": _now(), "detail": payload.get("detail", {})}
    current["state"] = payload["state"]
    history.append(transition)
    current["lastHeartbeat"] = transition["at"]
    store.upsert_run(current)
    return transition


@bp.activity_trigger(input_name="payload")
def bronze_log(payload: dict[str, Any]) -> dict[str, Any]:
    written = bronze.write_event(payload["runId"], payload.get("eventType", "state_transition"), payload)
    return {"written": written}


@bp.activity_trigger(input_name="payload")
def mirror_to_jira(payload: dict[str, Any]) -> dict[str, Any]:
    message = payload.get("message") or f"Agentic SDLC run transitioned to {payload.get('state')}"
    return jira_mirror.post_comment(payload["storyKey"], message, payload["runId"], payload["stepId"])


@bp.activity_trigger(input_name="payload")
def escalate(payload: dict[str, Any]) -> dict[str, Any]:
    message = f"{payload['gate']} has awaited human action for {payload['hours']} hours. The gate remains open; it will never auto-approve or auto-fail."
    return jira_mirror.post_comment(payload["storyKey"], message, payload["runId"], payload["stepId"])


@bp.activity_trigger(input_name="payload")
def compensate(payload: dict[str, Any]) -> dict[str, Any]:
    # Day one has no destructive external effects to reverse. Record explicit
    # reversal intents so phase-4 adapters can implement compensating actions.
    bronze.write_event(payload["runId"], "compensation_intent", {"stepId": payload["stepId"], "error": payload.get("error"), "intents": ["cancel_pending_workflow", "close_unsubmitted_draft"]})
    return {"status": "recorded"}
