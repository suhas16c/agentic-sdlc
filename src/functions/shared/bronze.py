"""Append-only JSONL Bronze event writer with a local no-op fallback."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any


def write_event(run_id: str, event_type: str, payload: dict[str, Any]) -> bool:
    account_url = os.getenv("BRONZE_ACCOUNT_URL", "")
    if not account_url:
        return False
    from azure.core.exceptions import ResourceExistsError
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import AppendBlobClient

    container = os.getenv("BRONZE_CONTAINER", "bronze")
    safe_run_id = run_id or "unassigned"
    blob = AppendBlobClient(account_url, container, f"runs/{safe_run_id}/events.jsonl", credential=DefaultAzureCredential())
    try:
        blob.create_append_blob()
    except ResourceExistsError:
        pass
    record = {"timestamp": datetime.now(timezone.utc).isoformat(), "runId": run_id, "eventType": event_type, "payload": payload}
    blob.append_block((json.dumps(record, separators=(",", ":"), default=str) + "\n").encode("utf-8"))
    return True


def best_effort(run_id: str, event_type: str, payload: dict[str, Any]) -> None:
    try:
        write_event(run_id, event_type, payload)
    except Exception:
        # Telemetry failure must not cause webhook retry storms. Activities do not use
        # this wrapper: their failures are retried and made visible by the saga.
        return
