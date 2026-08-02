import os
import textwrap
from pathlib import Path

import pytest

from theguardian.policy import PolicyEngine

POLICY_YAML = textwrap.dedent(
    """
    agents:
      research-agent:
        allowed_servers:
          - name: "web-search"
            allowed_tools: ["search", "fetch"]
            max_calls_per_minute: 3
          - name: "filesystem"
            allowed_tools: ["read_file"]
            allowed_paths: ["/data/public/**"]
            deny_tools: ["write_file", "delete_file"]
    default_policy: deny
    """
)


@pytest.fixture
def engine(tmp_path: Path) -> PolicyEngine:
    policy_file = tmp_path / "policy.yaml"
    policy_file.write_text(POLICY_YAML)
    return PolicyEngine(policy_file)


def test_allowed_tool_on_allowed_server(engine: PolicyEngine) -> None:
    decision = engine.is_allowed("research-agent", "web-search", "search")
    assert decision.allowed is True


def test_tool_not_in_allow_list_is_denied(engine: PolicyEngine) -> None:
    decision = engine.is_allowed("research-agent", "web-search", "delete_index")
    assert decision.allowed is False
    assert "not in allow-list" in decision.reason


def test_explicit_deny_tools_wins(engine: PolicyEngine) -> None:
    decision = engine.is_allowed(
        "research-agent", "filesystem", "write_file", {"path": "/data/public/x.txt"}
    )
    assert decision.allowed is False
    assert "explicitly denied" in decision.reason


def test_unknown_agent_denied_by_default(engine: PolicyEngine) -> None:
    decision = engine.is_allowed("rogue-agent", "filesystem", "read_file")
    assert decision.allowed is False


def test_unknown_server_denied(engine: PolicyEngine) -> None:
    decision = engine.is_allowed("research-agent", "not-a-server", "search")
    assert decision.allowed is False
    assert "not allowed" in decision.reason


@pytest.mark.parametrize(
    ("path", "expected_allowed"),
    [
        ("/data/public/report.txt", True),
        ("/data/public/sub/dir/report.txt", True),
        ("/data/private/secret.txt", False),
        ("/etc/passwd", False),
    ],
)
def test_wildcard_path_matching(
    engine: PolicyEngine, path: str, expected_allowed: bool
) -> None:
    decision = engine.is_allowed("research-agent", "filesystem", "read_file", {"path": path})
    assert decision.allowed is expected_allowed


def test_allowed_paths_does_not_block_a_call_with_no_path_param(engine: PolicyEngine) -> None:
    """allowed_paths narrows path-taking tools; a call with no 'path' argument at
    all (e.g. a tool like fetch_document that takes a document_id instead) isn't
    a path violation — it's simply not something allowed_paths has an opinion on.
    Still governed by allowed_tools/deny_tools, just not by the path check."""
    decision = engine.is_allowed("research-agent", "filesystem", "read_file", {})
    assert decision.allowed is True


def test_rate_limit_enforced(engine: PolicyEngine) -> None:
    # policy.yaml above caps web-search at 3 calls/minute
    for _ in range(3):
        decision = engine.is_allowed("research-agent", "web-search", "search")
        assert decision.allowed is True

    decision = engine.is_allowed("research-agent", "web-search", "search")
    assert decision.allowed is False
    assert "rate limit" in decision.reason


def test_rate_limit_is_scoped_per_agent_and_server(engine: PolicyEngine) -> None:
    for _ in range(3):
        engine.is_allowed("research-agent", "web-search", "search")

    # fetch shares the same server's limit
    decision = engine.is_allowed("research-agent", "web-search", "fetch")
    assert decision.allowed is False

    # filesystem has no configured rate limit, so it is unaffected
    decision = engine.is_allowed(
        "research-agent", "filesystem", "read_file", {"path": "/data/public/a.txt"}
    )
    assert decision.allowed is True


def test_reload_picks_up_policy_changes(engine: PolicyEngine, tmp_path: Path) -> None:
    policy_file = tmp_path / "policy.yaml"
    decision = engine.is_allowed("new-agent", "web-search", "search")
    assert decision.allowed is False

    policy_file.write_text(
        textwrap.dedent(
            """
            agents:
              new-agent:
                allowed_servers:
                  - name: "web-search"
                    allowed_tools: ["search"]
            default_policy: deny
            """
        )
    )
    engine.reload()

    decision = engine.is_allowed("new-agent", "web-search", "search")
    assert decision.allowed is True


def test_is_allowed_auto_reloads_when_the_file_changes_on_disk(
    engine: PolicyEngine, tmp_path: Path
) -> None:
    """The dashboard (Phase 3) edits policy.yaml from a separate process — the
    gateway must pick that up without anyone calling reload() explicitly."""
    policy_file = tmp_path / "policy.yaml"
    assert engine.is_allowed("another-agent", "web-search", "search").allowed is False

    new_mtime = policy_file.stat().st_mtime + 5
    policy_file.write_text(
        textwrap.dedent(
            """
            agents:
              another-agent:
                allowed_servers:
                  - name: "web-search"
                    allowed_tools: ["search"]
            default_policy: deny
            """
        )
    )
    os.utime(policy_file, (new_mtime, new_mtime))

    assert engine.is_allowed("another-agent", "web-search", "search").allowed is True
