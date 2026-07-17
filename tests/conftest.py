from __future__ import annotations

from typing import Any

import pytest


class FakeIdempotencyStore:
    def __init__(self) -> None:
        self.documents: dict[str, dict[str, object]] = {}

    def create_once(self, document: dict[str, object]) -> bool:
        key = str(document["id"])
        if key in self.documents:
            return False
        self.documents[key] = document
        return True


@pytest.fixture
def idempotency_store() -> FakeIdempotencyStore:
    return FakeIdempotencyStore()


@pytest.fixture
def github_pr() -> dict[str, Any]:
    return {
        "action": "closed",
        "pull_request": {"merged": True, "title": "ASDLC-42 ship the starter", "head": {"ref": "feature/ASDLC-42-starter"}},
        "sender": {"login": "human-reviewer"},
    }

@pytest.fixture
def jira_ready() -> dict[str, Any]:
    return {
        "webhookEvent": "jira:issue_updated",
        "issue": {"key": "ASDLC-42", "fields": {"status": {"name": "Ready for Agent"}}},
        "user": {"displayName": "Product Owner"},
    }
