"""Minimal Streamable HTTP MCP `initialize` + `tools/list` verification."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class Verification:
    server: str
    reachable: bool
    tools: set[str]
    warning: str = ""


def _headers(server_name: str, auth_env: str | None) -> dict[str, str]:
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    if auth_env and (token := os.getenv(auth_env)):
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _post(url: str, body: dict[str, Any], headers: dict[str, str], session_id: str | None = None) -> tuple[dict[str, Any], str | None]:
    request_headers = dict(headers)
    if session_id:
        request_headers["Mcp-Session-Id"] = session_id
    request = urllib.request.Request(url, json.dumps(body).encode("utf-8"), request_headers, method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        response_type = response.headers.get("Content-Type", "")
        raw = response.read().decode("utf-8")
        if "text/event-stream" in response_type:
            data_lines = [line.removeprefix("data: ") for line in raw.splitlines() if line.startswith("data:")]
            raw = data_lines[-1]
        return json.loads(raw), response.headers.get("Mcp-Session-Id") or session_id


def list_tools(server_name: str, server: dict[str, Any]) -> Verification:
    headers = _headers(server_name, server.get("auth_env"))
    try:
        initialized, session_id = _post(
            server["url"],
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "asdlc-tool-verifier", "version": "0.1.0"}},
            },
            headers,
        )
        if "error" in initialized:
            raise RuntimeError(str(initialized["error"]))
        listed, _ = _post(server["url"], {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, headers, session_id)
        tools = {item["name"] for item in listed.get("result", {}).get("tools", [])}
        return Verification(server_name, True, tools)
    except (OSError, ValueError, RuntimeError, urllib.error.HTTPError) as exc:
        return Verification(server_name, False, set(), f"{type(exc).__name__}: {exc}")


def verify_all(config: dict[str, Any]) -> tuple[list[Verification], list[str]]:
    results = [list_tools(name, server) for name, server in config["servers"].items()]
    available = {result.server: result.tools for result in results if result.reachable}
    offenders: list[str] = []
    for agent_name, agent in config["agents"].items():
        for server_name, allowed in agent["allow"].items():
            if server_name in available:
                offenders.extend(f"{agent_name}:{server_name}:{tool}" for tool in allowed if tool not in available[server_name])
    return results, offenders
