"""Cosmos persistence adapter and documented day-one document shapes.

Run documents live in `runs` and look like `{id, runId, type="run", storyId,
state, stateHistory[], gate0{}, tokens{used,cap}, lastHeartbeat, ...}`. Step
documents use `{id="{runId}:{stepId}", runId, type="step", ...}`; gate decision
documents share the run partition. Idempotency documents live in their own
container with `{id, type="idempotency", source, deliveryId, ttl, createdAt}`.
"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timezone
from typing import Any

from azure.core.exceptions import ResourceExistsError
from azure.cosmos import CosmosClient
from azure.identity import DefaultAzureCredential


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CosmosStores:
    def __init__(self, endpoint: str, database_name: str = "sdlc") -> None:
        credential = DefaultAzureCredential()
        client = CosmosClient(endpoint, credential=credential)
        database = client.get_database_client(database_name)
        self.runs = database.get_container_client("runs")
        self.idempotency = database.get_container_client("idempotency")

    def create_once(self, document: dict[str, object]) -> bool:
        try:
            self.idempotency.create_item(document)
            return True
        except ResourceExistsError:
            return False

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        try:
            return self.runs.read_item(item=run_id, partition_key=run_id)
        except Exception as exc:  # Cosmos uses several 404 subclasses across SDK versions.
            if getattr(exc, "status_code", None) == 404:
                return None
            raise

    def upsert_run(self, document: dict[str, Any]) -> dict[str, Any]:
        document.setdefault("type", "run")
        document.setdefault("runId", document["id"])
        return self.runs.upsert_item(document)

    def upsert_step(self, document: dict[str, Any]) -> dict[str, Any]:
        document.setdefault("type", "step")
        return self.runs.upsert_item(document)

    def query_stale_runs(self, cutoff: str) -> list[dict[str, Any]]:
        query = "SELECT * FROM c WHERE c.type = 'run' AND c.state = 'RUNNING' AND c.lastHeartbeat < @cutoff"
        return list(self.runs.query_items(query=query, parameters=[{"name": "@cutoff", "value": cutoff}], enable_cross_partition_query=True))


_stores: CosmosStores | None = None
_lock = threading.Lock()


def get_stores() -> CosmosStores:
    global _stores
    if _stores is None:
        endpoint = os.getenv("COSMOS_ENDPOINT", "")
        if not endpoint:
            raise RuntimeError("COSMOS_ENDPOINT is not configured")
        with _lock:
            if _stores is None:
                _stores = CosmosStores(endpoint, os.getenv("COSMOS_DATABASE", "sdlc"))
    return _stores
