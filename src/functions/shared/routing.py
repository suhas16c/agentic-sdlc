"""Pure webhook-to-saga routing decisions."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

GATE_1_DECISION = "Gate1Decision"
GATE_2_DECISION = "Gate2Decision"
GATE_3_DECISION = "Gate3Decision"
CHECKS_COMPLETED = "ChecksCompleted"
HUMAN_DIRECTIVE = "HumanDirective"
SPEC_CHANGED = "SpecChanged"

_STORY_KEY = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")


@dataclass(frozen=True, slots=True)
class Route:
    action: str
    story_key: str | None = None
    event_name: str | None = None
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_story_key(*values: str | None) -> str | None:
    for value in values:
        if value and (match := _STORY_KEY.search(value.upper())):
            return match.group(1)
    return None


def _decision(payload: dict[str, Any], approved: bool) -> dict[str, Any]:
    sender = payload.get("sender") or payload.get("actor") or {}
    return {
        "approved": approved,
        "actor": sender.get("login") or sender.get("displayName") or "unknown",
        "comments": payload.get("review", {}).get("body") or payload.get("comment", {}).get("body") or "",
    }


def classify_github(event: str, payload: dict[str, Any]) -> Route:
    pull = payload.get("pull_request") or {}
    story_key = extract_story_key(
        pull.get("head", {}).get("ref"),
        pull.get("title"),
        payload.get("workflow_run", {}).get("head_branch"),
        payload.get("check_suite", {}).get("head_branch"),
    )
    action = payload.get("action", "")
    if event == "ping":
        return Route("IGNORE")
    if event == "pull_request" and action == "closed" and pull.get("merged") is True and story_key:
        return Route("RAISE", story_key, GATE_1_DECISION, _decision(payload, True))
    if event == "pull_request_review" and action == "submitted" and payload.get("review", {}).get("state", "").lower() == "changes_requested" and story_key:
        return Route("RAISE", story_key, GATE_1_DECISION, _decision(payload, False))
    if event in {"check_suite", "workflow_run"} and action == "completed" and story_key:
        conclusion = payload.get(event, {}).get("conclusion")
        return Route("RAISE", story_key, CHECKS_COMPLETED, {"conclusion": conclusion})
    return Route("IGNORE", story_key)


def classify_atlassian(payload: dict[str, Any], settings: dict[str, str]) -> Route:
    event = payload.get("webhookEvent") or payload.get("eventType") or ""
    issue = payload.get("issue") or {}
    story_key = issue.get("key") or payload.get("storyKey")
    status = issue.get("fields", {}).get("status", {}).get("name") or payload.get("status")
    actor = (payload.get("user") or {}).get("displayName", "unknown")
    if event in {"jira:issue_updated", "jira:issue_created"} and status == settings.get("READY_STATUS", "Ready for Agent"):
        return Route("START", story_key, data={"source": "jira", "payload": payload})
    if event.startswith("jira:") and status == settings.get("GATE2_STATUS", "Gate 2 Approved"):
        return Route("RAISE", story_key, GATE_2_DECISION, {"approved": True, "actor": actor})
    if event.startswith("jira:") and status == settings.get("GATE3_STATUS", "Gate 3 Approved"):
        return Route("RAISE", story_key, GATE_3_DECISION, {"approved": True, "actor": actor})
    comment = (payload.get("comment") or {}).get("body", "")
    if event == "comment_created" and comment.strip().lower().startswith("/agent"):
        return Route("RAISE", story_key, HUMAN_DIRECTIVE, {"actor": actor, "directive": comment})
    if event in {"page_updated", "confluence:page_updated"} and payload.get("space", {}).get("key") == settings.get("CONFLUENCE_SPACE"):
        return Route("RAISE", story_key, SPEC_CHANGED, {"pageId": payload.get("page", {}).get("id"), "actor": actor})
    return Route("IGNORE", story_key)
