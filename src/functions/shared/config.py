"""Typed environment configuration with local-safe defaults."""

from __future__ import annotations

import os
from pathlib import Path


def text(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def integer(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def boolean(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def prompts_dir() -> Path:
    configured = os.getenv("PROMPTS_DIR")
    candidates = [Path(configured)] if configured else []
    here = Path(__file__).resolve()
    candidates.extend([here.parents[1] / "prompts", here.parents[3] / "prompts"])
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


def routing_settings() -> dict[str, str]:
    return {
        "READY_STATUS": text("READY_STATUS", "Ready for Agent"),
        "GATE2_STATUS": text("GATE2_STATUS", "Gate 2 Approved"),
        "GATE3_STATUS": text("GATE3_STATUS", "Gate 3 Approved"),
        "CONFLUENCE_SPACE": text("CONFLUENCE_SPACE", "ENG"),
    }
