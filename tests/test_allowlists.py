from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from create_agents import load_config, validate_config


ROOT = Path(__file__).parents[1]
CONFIG_PATH = ROOT / "src" / "agents" / "mcp_allowlists.yaml"
PROMPTS = ROOT / "prompts"


def test_real_allowlists_validate() -> None:
    config = load_config(CONFIG_PATH)
    assert validate_config(config, PROMPTS) == []


def test_no_tool_contains_merge_and_servers_are_sanctioned() -> None:
    config = load_config(CONFIG_PATH)
    assert {name: value["url"] for name, value in config["servers"].items()} == {
        "github": "https://api.githubcopilot.com/mcp/",
        "atlassian": "https://mcp.atlassian.com/v1/mcp",
    }
    for agent in config["agents"].values():
        assert agent["model"] in {"gpt-5-mini", "gpt-5"}
        assert all((PROMPTS / prompt).is_file() for prompt in agent["prompts"])
        assert all("merge" not in tool.lower() for tools in agent["allow"].values() for tool in tools)


def test_qe_and_devops_have_no_code_authoring_tools() -> None:
    config = load_config(CONFIG_PATH)
    forbidden = {"create_branch", "commit", "open_pr", "update_pr"}
    for role in ("qe", "devops"):
        tools = config["agents"][role]["allow"]["github"]
        assert not any(term in tool for term in forbidden for tool in tools)


def test_validator_rejects_synthetic_merge_tool() -> None:
    config = deepcopy(load_config(CONFIG_PATH))
    config["agents"]["coder"]["allow"]["github"].append("github.merge_pull_request")
    errors = validate_config(config, PROMPTS)
    assert any("forbidden tool" in error for error in errors)
