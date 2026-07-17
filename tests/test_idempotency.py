from __future__ import annotations

from datetime import datetime

from shared.idempotency import DEFAULT_TTL_SECONDS, build_record, first_seen


def test_first_seen_then_duplicate(idempotency_store) -> None:
    assert first_seen(idempotency_store, "github", "delivery-1")
    assert not first_seen(idempotency_store, "github", "delivery-1")


def test_sources_have_independent_keys(idempotency_store) -> None:
    assert first_seen(idempotency_store, "github", "same")
    assert first_seen(idempotency_store, "atlassian", "same")


def test_document_shape() -> None:
    document = build_record("github", "delivery-2")
    assert len(document["id"]) == 64
    assert document["type"] == "idempotency"
    assert document["source"] == "github"
    assert document["deliveryId"] == "delivery-2"
    assert document["ttl"] == DEFAULT_TTL_SECONDS == 172800
    datetime.fromisoformat(str(document["createdAt"]))
