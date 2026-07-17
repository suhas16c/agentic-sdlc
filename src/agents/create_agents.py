"""Validate and idempotently create/update the three Foundry agents."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import yaml


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        config = yaml.safe_load(stream)
    if not isinstance(config, dict):
        raise ValueError("Allow-list configuration must be a mapping")
    return config


def validate_config(config: dict[str, Any], prompts_dir: Path) -> list[str]:
    errors: list[str] = []
    servers = config.get("servers", {})
    agents = config.get("agents", {})
    forbidden = [value.lower() for value in config.get("forbidden_substrings", ["merge"])]
    if set(servers) != {"github", "atlassian"}:
        errors.append("servers must be exactly github and atlassian")
    for agent_name, agent in agents.items():
        if agent.get("model") not in {"gpt-5-mini", "gpt-5"}:
            errors.append(f"{agent_name}: unsupported model {agent.get('model')}")
        for prompt in agent.get("prompts", []):
            if not (prompts_dir / prompt).is_file():
                errors.append(f"{agent_name}: missing prompt {prompt}")
        for server_name, tools in agent.get("allow", {}).items():
            if server_name not in servers:
                errors.append(f"{agent_name}: unknown server {server_name}")
            for tool in tools:
                if any(term in tool.lower() for term in forbidden):
                    errors.append(f"{agent_name}: forbidden tool {tool}")
        if agent_name in {"qe", "devops"}:
            authoring = {"create_branch", "commit", "open_pr", "update_pr"}
            for tool in agent.get("allow", {}).get("github", []):
                if any(value in tool.lower() for value in authoring):
                    errors.append(f"{agent_name}: code-authoring tool is not permitted: {tool}")
    if set(agents) != {"coder", "qe", "devops"}:
        errors.append("agents must be exactly coder, qe, and devops")
    return errors


def build_payloads(config: dict[str, Any], prompts_dir: Path) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for role, agent in config["agents"].items():
        prompt_bytes = [(prompts_dir / name).read_bytes() for name in agent["prompts"]]
        instructions = b"\n\n---\n\n".join(prompt_bytes).decode("utf-8")
        tools = [
            {"server_label": server_name, "server_url": config["servers"][server_name]["url"], "allowed_tools": allowed}
            for server_name, allowed in agent["allow"].items()
        ]
        payloads.append({"role": role, "name": agent["name"], "model": agent["model"], "instructions": instructions, "tools": tools})
    return payloads


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=HERE / "mcp_allowlists.yaml")
    parser.add_argument("--prompts-dir", type=Path, default=REPO_ROOT / "prompts")
    parser.add_argument("--endpoint", default=os.getenv("PROJECT_ENDPOINT", ""))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verify-tools", action="store_true")
    args = parser.parse_args()

    config = load_config(args.config)
    errors = validate_config(config, args.prompts_dir)
    if errors:
        print("Invalid agent configuration:\n- " + "\n- ".join(errors))
        return 2

    if args.verify_tools:
        from mcp_verify import verify_all

        results, offenders = verify_all(config)
        for result in results:
            if result.reachable:
                print(f"OK   {result.server}: {len(result.tools)} tools")
            else:
                print(f"WARN {result.server}: unreachable ({result.warning})")
        if offenders:
            print("Unknown allow-list entries:\n- " + "\n- ".join(offenders))
            return 3

    payloads = build_payloads(config, args.prompts_dir)
    if args.dry_run:
        for payload in payloads:
            printable = {**payload, "instructions": f"<{len(payload['instructions'].encode('utf-8'))} bytes>"}
            print(json.dumps(printable, indent=2))
        return 0
    if not args.endpoint:
        parser.error("--endpoint or PROJECT_ENDPOINT is required unless --dry-run is used")

    from foundry_api import upsert_agent

    print("ACTION          NAME                 ID")
    for payload in payloads:
        result = upsert_agent(args.endpoint, payload)
        print(f"{result.action:<15} {result.name:<20} {result.identifier}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
