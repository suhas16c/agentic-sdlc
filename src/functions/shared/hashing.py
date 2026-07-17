"""Gate 0 prompt-lock hashing using exact file bytes and canonical JSON."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def gate0_hash(l1: bytes, l2s: Mapping[str, bytes], models: Sequence[str]) -> dict[str, object]:
    files = {"L1_system.md": _sha256(l1)}
    files.update({name: _sha256(content) for name, content in sorted(l2s.items())})
    payload = {"files": files, "models": sorted(models)}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {**payload, "sha256": _sha256(canonical), "algorithm": "sha256-canonical-json-v1"}
