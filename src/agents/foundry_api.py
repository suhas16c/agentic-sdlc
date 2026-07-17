"""The only azure-ai-projects contact point.

The Foundry SDK is preview and its 1.x/2.x agent and MCP shapes differ. The
factory uses the current versioned prompt-agent API first and retains a 1.x
fallback. Project-connection IDs or per-server authentication headers attach to
the MCP tool construction in `_tools_v2` / `_tools_v1` during phase 4.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class UpsertResult:
    name: str
    identifier: str
    action: str


def _tools_v2(tool_specs: list[dict[str, Any]]) -> list[Any]:
    from azure.ai.projects.models import MCPTool

    return [
        MCPTool(
            server_label=spec["server_label"],
            server_url=spec["server_url"],
            allowed_tools=spec["allowed_tools"],
            require_approval="always",
        )
        for spec in tool_specs
    ]


def upsert_agent(endpoint: str, payload: dict[str, Any]) -> UpsertResult:
    """Create a versioned agent (2.x) or update/create a classic agent (1.x)."""
    v2_error: Exception | None = None
    try:
        from azure.ai.projects import AIProjectClient
        from azure.ai.projects.models import PromptAgentDefinition
        from azure.identity import DefaultAzureCredential

        with AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential()) as project:
            existing = {getattr(item, "name", "") for item in project.agents.list()}
            created = project.agents.create_version(
                agent_name=payload["name"],
                definition=PromptAgentDefinition(
                    model=payload["model"],
                    instructions=payload["instructions"],
                    tools=_tools_v2(payload["tools"]),
                ),
            )
            return UpsertResult(payload["name"], str(getattr(created, "id", getattr(created, "version", "unknown"))), "updated" if payload["name"] in existing else "created")
    except (ImportError, AttributeError, TypeError) as exc:
        v2_error = exc

    try:
        from azure.ai.agents.models import McpTool, ToolSet
        from azure.ai.projects import AIProjectClient
        from azure.identity import DefaultAzureCredential

        project = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())
        with project:
            client = project.agents
            agents = list(client.list_agents())
            existing = next((agent for agent in agents if getattr(agent, "name", None) == payload["name"]), None)
            toolset = ToolSet()
            for spec in payload["tools"]:
                toolset.add(McpTool(server_label=spec["server_label"], server_url=spec["server_url"], allowed_tools=spec["allowed_tools"]))
            kwargs = {"model": payload["model"], "name": payload["name"], "instructions": payload["instructions"], "toolset": toolset}
            if existing and hasattr(client, "update_agent"):
                result = client.update_agent(agent_id=existing.id, **kwargs)
                action = "updated"
            else:
                result = client.create_agent(**kwargs)
                action = "created-version" if existing else "created"
            return UpsertResult(payload["name"], str(result.id), action)
    except (ImportError, AttributeError, TypeError) as v1_error:
        raise RuntimeError(
            "No compatible azure-ai-projects agent API was found. "
            f"2.x error: {v2_error!r}; 1.x error: {v1_error!r}. "
            "Install src/agents/requirements.txt and review foundry_api.py for SDK drift."
        ) from v1_error
