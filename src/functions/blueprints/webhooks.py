"""Authenticated webhook receivers. Payloads are hints; the saga reads back."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

import azure.durable_functions as df
import azure.functions as func

from shared import bronze, config, hmac_verify, idempotency, routing
from shared.cosmos_store import get_stores
from shared.errors import ErrorClass


bp = df.Blueprint()


def _response(body: dict[str, Any], status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(json.dumps(body, default=str), status_code=status, mimetype="application/json")


def _error(error_class: str, hint: str, status: int, run_id: str = "", step_id: str = "webhook") -> func.HttpResponse:
    return _response({"errorClass": error_class, "runId": run_id, "stepId": step_id, "hint": hint}, status)


def _runtime_active(status: Any) -> bool:
    if status is None:
        return False
    value = str(getattr(status, "runtime_status", "")).lower()
    return any(active in value for active in ("running", "pending", "continued_as_new"))


async def _act(route: routing.Route, client: df.DurableOrchestrationClient, source: str) -> func.HttpResponse:
    if route.action == "IGNORE":
        return _response({"status": "ignored"}, 202)
    if not route.story_key:
        return _error(ErrorClass.VALIDATION, "No story key was found in the event", 202)
    current = await client.get_status(route.story_key)
    if route.action == "START":
        if config.boolean("KILL_SWITCH"):
            bronze.best_effort("", "intake_halted", {"storyKey": route.story_key, "source": source})
            return _response({"status": "intake_halted", "storyKey": route.story_key}, 202)
        if _runtime_active(current):
            return _response({"status": "already_active", "storyKey": route.story_key}, 202)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        run_id = f"{route.story_key}-{timestamp}"
        await client.start_new(
            "story_saga",
            instance_id=route.story_key,
            client_input={
                "runId": run_id,
                "storyKey": route.story_key,
                "source": source,
                "hint": route.data or {},
                "settings": {
                    "gateEscalateHours": config.integer("GATE_ESCALATE_HOURS", 24),
                    "gateParkHours": config.integer("GATE_PARK_HOURS", 72),
                    "remediationCeiling": config.integer("REMEDIATION_CEILING", 3),
                },
            },
        )
        return _response({"status": "started", "runId": run_id, "storyKey": route.story_key}, 202)
    if route.action == "RAISE":
        if not _runtime_active(current):
            bronze.best_effort("", "event_without_active_run", {"storyKey": route.story_key, "event": route.event_name, "source": source})
            return _response({"status": "no_active_run", "storyKey": route.story_key, "event": route.event_name}, 202)
        await client.raise_event(route.story_key, route.event_name, route.data or {})
        return _response({"status": "event_raised", "storyKey": route.story_key, "event": route.event_name}, 202)
    return _error(ErrorClass.VALIDATION, f"Unsupported route action {route.action}", 400)


@bp.route(route="webhooks/github", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
@bp.durable_client_input(client_name="client")
async def github_webhook(req: func.HttpRequest, client: df.DurableOrchestrationClient) -> func.HttpResponse:
    body = req.get_body()
    if not hmac_verify.verify_github(body, req.headers.get("X-Hub-Signature-256"), config.text("GITHUB_WEBHOOK_SECRET")):
        bronze.best_effort("", "webhook_rejected", {"source": "github", "reason": "signature"})
        return _error(ErrorClass.AUTHENTICATION, "Missing or invalid GitHub signature", 401)
    delivery_id = req.headers.get("X-GitHub-Delivery", "")
    if not delivery_id:
        return _error(ErrorClass.VALIDATION, "X-GitHub-Delivery is required", 400)
    if not idempotency.first_seen(get_stores(), "github", delivery_id):
        return _response({"status": "duplicate", "deliveryId": delivery_id}, 202)
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _error(ErrorClass.VALIDATION, "Request body is not valid JSON", 400)
    route = routing.classify_github(req.headers.get("X-GitHub-Event", ""), payload)
    return await _act(route, client, "github")


@bp.route(route="webhooks/atlassian", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
@bp.durable_client_input(client_name="client")
async def atlassian_webhook(req: func.HttpRequest, client: df.DurableOrchestrationClient) -> func.HttpResponse:
    body = req.get_body()
    if not hmac_verify.verify_shared_secret(req.headers.get("X-Webhook-Secret"), config.text("JIRA_WEBHOOK_SECRET")):
        bronze.best_effort("", "webhook_rejected", {"source": "atlassian", "reason": "shared_secret"})
        return _error(ErrorClass.AUTHENTICATION, "Missing or invalid Atlassian webhook secret", 401)
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _error(ErrorClass.VALIDATION, "Request body is not valid JSON", 400)
    issue_key = (payload.get("issue") or {}).get("key", "")
    event = payload.get("webhookEvent") or payload.get("eventType") or "unknown"
    timestamp = str(payload.get("timestamp", ""))
    delivery_id = req.headers.get("X-Atlassian-Webhook-Identifier") or req.headers.get("X-Request-Id")
    if not delivery_id:
        # Atlassian products do not expose one universal delivery header. This is a
        # documented approximation until the tenant's exact webhook contract is fixed.
        delivery_id = hashlib.sha256(f"{event}:{issue_key}:{timestamp}".encode("utf-8")).hexdigest()
    if not idempotency.first_seen(get_stores(), "atlassian", delivery_id):
        return _response({"status": "duplicate", "deliveryId": delivery_id}, 202)
    route = routing.classify_atlassian(payload, config.routing_settings())
    return await _act(route, client, "atlassian")
