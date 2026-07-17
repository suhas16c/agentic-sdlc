"""Constant-time webhook authentication helpers."""

from __future__ import annotations

import hashlib
import hmac


def verify_github(body: bytes, signature: str | None, secret: str) -> bool:
    if not signature or not signature.startswith("sha256=") or not secret:
        return False
    supplied = signature.removeprefix("sha256=")
    if len(supplied) != 64:
        return False
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)


def verify_shared_secret(supplied: str | None, expected: str) -> bool:
    if supplied is None or not expected:
        return False
    return hmac.compare_digest(supplied, expected)
