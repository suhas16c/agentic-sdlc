from __future__ import annotations

import pytest

from shared import routing


SETTINGS = {
    "READY_STATUS": "Ready for Agent",
    "GATE2_STATUS": "Gate 2 Approved",
    "GATE3_STATUS": "Gate 3 Approved",
    "CONFLUENCE_SPACE": "ENG",
}


def test_event_names_are_exact() -> None:
    assert (
        routing.GATE_1_DECISION,
        routing.GATE_2_DECISION,
        routing.GATE_3_DECISION,
        routing.CHECKS_COMPLETED,
        routing.HUMAN_DIRECTIVE,
        routing.SPEC_CHANGED,
    ) == ("Gate1Decision", "Gate2Decision", "Gate3Decision", "ChecksCompleted", "HumanDirective", "SpecChanged")


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (("feature/ASDLC-42-starter",), "ASDLC-42"),
        ((None, "Fix PAY9-7 now"), "PAY9-7"),
        (("no-ticket",), None),
    ],
)
def test_story_key_extraction(values, expected) -> None:
    assert routing.extract_story_key(*values) == expected


def test_github_merge_is_gate1_approval(github_pr) -> None:
    route = routing.classify_github("pull_request", github_pr)
    assert (route.action, route.story_key, route.event_name, route.data["approved"]) == ("RAISE", "ASDLC-42", "Gate1Decision", True)


def test_github_changes_requested_is_gate1_rejection() -> None:
    payload = {
        "action": "submitted",
        "pull_request": {"title": "ASDLC-42 change", "head": {"ref": "feature/ASDLC-42-change"}},
        "review": {"state": "changes_requested", "body": "Add a test"},
        "sender": {"login": "reviewer"},
    }
    route = routing.classify_github("pull_request_review", payload)
    assert route.event_name == routing.GATE_1_DECISION
    assert route.data == {"approved": False, "actor": "reviewer", "comments": "Add a test"}


@pytest.mark.parametrize("event", ["check_suite", "workflow_run"])
def test_completed_checks_raise_event(event: str) -> None:
    payload = {"action": "completed", event: {"conclusion": "success", "head_branch": "feature/ASDLC-42-x"}}
    route = routing.classify_github(event, payload)
    assert route.event_name == routing.CHECKS_COMPLETED
    assert route.data == {"conclusion": "success"}


def test_ping_and_unknown_are_ignored() -> None:
    assert routing.classify_github("ping", {}).action == "IGNORE"
    assert routing.classify_github("unknown", {}).action == "IGNORE"


def test_jira_ready_starts(jira_ready) -> None:
    route = routing.classify_atlassian(jira_ready, SETTINGS)
    assert (route.action, route.story_key) == ("START", "ASDLC-42")


@pytest.mark.parametrize(
    ("status", "event_name"),
    [("Gate 2 Approved", routing.GATE_2_DECISION), ("Gate 3 Approved", routing.GATE_3_DECISION)],
)
def test_jira_gate_statuses_raise(status: str, event_name: str) -> None:
    payload = {"webhookEvent": "jira:issue_updated", "issue": {"key": "ASDLC-42", "fields": {"status": {"name": status}}}, "user": {"displayName": "Approver"}}
    route = routing.classify_atlassian(payload, SETTINGS)
    assert route.event_name == event_name
    assert route.data == {"approved": True, "actor": "Approver"}


def test_agent_comment_and_spec_change_raise() -> None:
    comment = {"webhookEvent": "comment_created", "issue": {"key": "ASDLC-42"}, "comment": {"body": "/agent resume with option A"}}
    assert routing.classify_atlassian(comment, SETTINGS).event_name == routing.HUMAN_DIRECTIVE
    spec = {"eventType": "page_updated", "storyKey": "ASDLC-42", "space": {"key": "ENG"}, "page": {"id": "99"}}
    assert routing.classify_atlassian(spec, SETTINGS).event_name == routing.SPEC_CHANGED
