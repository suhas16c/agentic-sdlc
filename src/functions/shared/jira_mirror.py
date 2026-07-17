"""Jira state mirror formatting; HTTP delivery remains a day-one stub."""

from __future__ import annotations

import os
from typing import Any


def format_comment(message: str, run_id: str, step_id: str) -> str:
    return f"{message.rstrip()}\n\n---\n{run_id}:{step_id}"


def post_comment(story_key: str, message: str, run_id: str, step_id: str) -> dict[str, Any]:
    comment = format_comment(message, run_id, step_id)
    if not os.getenv("JIRA_BASE_URL"):
        return {"status": "stubbed", "storyKey": story_key, "comment": comment}
    # Platform plumbing may use Jira REST with a managed secret in phase 4. Agents
    # themselves remain MCP-only; no SaaS client is embedded in an agent.
    return {"status": "not_implemented", "storyKey": story_key, "comment": comment}
