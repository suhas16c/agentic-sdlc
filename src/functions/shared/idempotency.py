"""Provider-neutral webhook idempotency record construction."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Protocol


DEFAULT_TTL_SECONDS = 172800


class IdempotencyStore(Protocol):
    def create_once(self, document: dict[str, object]) -> bool: ...


def build_record(source: str, delivery_id: str, ttl: int = DEFAULT_TTL_SECONDS) -> dict[str, object]:
    key = f"{source}:{delivery_id}"
    return {
        "id": hashlib.sha256(key.encode("utf-8")).hexdigest(),
        "type": "idempotency",
        "source": source,
        "deliveryId": delivery_id,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "ttl": ttl,
    }


def first_seen(store: IdempotencyStore, source: str, delivery_id: str) -> bool:
    if not delivery_id:
        raise ValueError("delivery_id is required")
    return store.create_once(build_record(source, delivery_id))
