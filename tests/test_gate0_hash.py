from __future__ import annotations

from pathlib import Path

from shared.hashing import gate0_hash


def test_deterministic_and_l2_order_independent() -> None:
    first = gate0_hash(b"l1", {"b.md": b"b", "a.md": b"a"}, ["gpt-5", "gpt-5-mini"])
    second = gate0_hash(b"l1", {"a.md": b"a", "b.md": b"b"}, ["gpt-5-mini", "gpt-5"])
    assert first == second


def test_sensitive_to_each_input() -> None:
    baseline = gate0_hash(b"l1", {"a.md": b"a", "b.md": b"b"}, ["gpt-5-mini"])
    assert gate0_hash(b"L1", {"a.md": b"a", "b.md": b"b"}, ["gpt-5-mini"])["sha256"] != baseline["sha256"]
    assert gate0_hash(b"l1", {"a.md": b"A", "b.md": b"b"}, ["gpt-5-mini"])["sha256"] != baseline["sha256"]
    assert gate0_hash(b"l1", {"a.md": b"a", "b.md": b"b"}, ["renamed"])["sha256"] != baseline["sha256"]


def test_per_file_hashes_are_independently_visible() -> None:
    lock = gate0_hash(b"l1", {"a.md": b"a"}, ["model"])
    assert set(lock["files"]) == {"L1_system.md", "a.md"}
    assert all(len(value) == 64 for value in lock["files"].values())


def test_real_prompt_set_hashes() -> None:
    prompt_dir = Path(__file__).parents[1] / "prompts"
    lock = gate0_hash(
        (prompt_dir / "L1_system.md").read_bytes(),
        {path.name: path.read_bytes() for path in prompt_dir.glob("L2_*.md")},
        ["gpt-5-mini", "gpt-5"],
    )
    assert len(lock["sha256"]) == 64
    assert len(lock["files"]) == 4
