"""Stub-first Foundry agent invocation seam."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from shared import config


def _result(status: str, tokens_used: int = 0, **extra: Any) -> dict[str, Any]:
    return {"status": status, "tokensUsed": tokens_used, "heartbeat": datetime.now(timezone.utc).isoformat(), **extra}


def invoke(payload: dict[str, Any]) -> dict[str, Any]:
    if config.boolean("KILL_SWITCH"):
        return _result("parked_needs_human", reason="Kill switch is active; parked at the next checkpoint")
    used = int(payload.get("tokensUsed", 0))
    cap = config.integer("RUN_TOKEN_CAP", 200000)
    if used >= cap:
        return _result("paused_budget", reason=f"Run token cap {cap} reached")
    if config.text("AGENT_MODE", "stub").lower() != "live":
        return _result(
            "success",
            tokens_used=0,
            summary=f"Day-one stub completed {payload.get('role')}:{payload.get('phase', 'work')}",
            artifacts=[],
        )
    return _invoke_live(payload, cap - used)


def _invoke_live(payload: dict[str, Any], remaining_tokens: int) -> dict[str, Any]:
    endpoint = config.text("PROJECT_ENDPOINT")
    if not endpoint:
        return _result("model_unavailable", reason="PROJECT_ENDPOINT is not configured")
    try:
        from azure.ai.projects import AIProjectClient
        from azure.identity import DefaultAzureCredential

        role = payload["role"]
        with AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential()) as project:
            with project.get_openai_client() as openai:
                response = openai.responses.create(
                    input=json.dumps(payload, separators=(",", ":"), default=str),
                    max_output_tokens=min(remaining_tokens, 16000),
                    max_tool_calls=config.integer("ITERATION_CEILING", 5),
                    extra_body={"agent_reference": {"name": f"asdlc-{role}", "type": "agent_reference"}},
                )
        usage = getattr(response, "usage", None)
        total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
        return _result("success", total_tokens, summary=getattr(response, "output_text", ""), responseId=getattr(response, "id", ""))
    except ImportError as exc:
        return _result("model_unavailable", reason=f"Live agent dependencies unavailable: {exc}")
    except Exception as exc:
        lowered = str(exc).lower()
        status = "tool_degraded" if "mcp" in lowered or "tool" in lowered else "model_unavailable"
        return _result(status, reason=f"{type(exc).__name__}: {exc}")
