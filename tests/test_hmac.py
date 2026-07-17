from __future__ import annotations

import hashlib
import hmac

from shared import hmac_verify


def signature(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_github_signature_is_accepted() -> None:
    body = b'{"ok":true}'
    assert hmac_verify.verify_github(body, signature(body, "secret"), "secret")


def test_wrong_secret_and_tampered_body_are_rejected() -> None:
    body = b'{"ok":true}'
    signed = signature(body, "secret")
    assert not hmac_verify.verify_github(body, signed, "wrong")
    assert not hmac_verify.verify_github(body + b" ", signed, "secret")


def test_missing_or_malformed_signature_is_rejected_without_exception() -> None:
    assert not hmac_verify.verify_github(b"body", None, "secret")
    assert not hmac_verify.verify_github(b"body", "md5=abc", "secret")
    assert not hmac_verify.verify_github(b"body", "sha256=short", "secret")


def test_compare_digest_is_the_comparator(monkeypatch) -> None:
    calls: list[tuple[str, str]] = []
    original = hmac.compare_digest

    def spy(left: str, right: str) -> bool:
        calls.append((left, right))
        return original(left, right)

    monkeypatch.setattr(hmac_verify.hmac, "compare_digest", spy)
    body = b"safe"
    assert hmac_verify.verify_github(body, signature(body, "secret"), "secret")
    assert len(calls) == 1


def test_atlassian_secret_uses_constant_time_comparison(monkeypatch) -> None:
    called = False
    original = hmac.compare_digest

    def spy(left: str, right: str) -> bool:
        nonlocal called
        called = True
        return original(left, right)

    monkeypatch.setattr(hmac_verify.hmac, "compare_digest", spy)
    assert hmac_verify.verify_shared_secret("same", "same")
    assert called
