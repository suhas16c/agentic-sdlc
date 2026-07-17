"""Terminate stale RUNNING instances and write the full failure evidence triple."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import azure.durable_functions as df
import azure.functions as func

from shared import bronze, config, jira_mirror, states
from shared.cosmos_store import get_stores


bp = df.Blueprint()


@bp.timer_trigger(schedule="0 */5 * * * *", arg_name="timer", run_on_startup=False, use_monitor=True)
@bp.durable_client_input(client_name="client")
async def stale_run_watchdog(timer: func.TimerRequest, client: df.DurableOrchestrationClient) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=config.integer("HEARTBEAT_STALE_MINUTES", 5))
    store = get_stores()
    for run in store.query_stale_runs(cutoff.isoformat()):
        run_id = run["runId"]
        story_key = run["storyId"]
        await client.terminate(story_key, "Heartbeat stale watchdog")
        previous = run.get("state")
        states.assert_transition(previous, states.FAILED_STALE, run_id, "watchdog")
        transition = {"from": previous, "to": states.FAILED_STALE, "stepId": "watchdog", "at": datetime.now(timezone.utc).isoformat(), "detail": {"cutoff": cutoff.isoformat()}}
        run["state"] = states.FAILED_STALE
        run.setdefault("stateHistory", []).append(transition)
        run["lastHeartbeat"] = transition["at"]
        store.upsert_run(run)
        bronze.write_event(run_id, "state_transition", {"runId": run_id, "storyKey": story_key, "state": states.FAILED_STALE, "stepId": "watchdog", "transition": transition})
        jira_mirror.post_comment(story_key, "Agentic SDLC run failed because its heartbeat became stale.", run_id, "watchdog")
