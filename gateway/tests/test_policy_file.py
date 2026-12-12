"""Reading, reloading and replacing policy.yaml without ever failing open."""

from __future__ import annotations

from pathlib import Path

import pytest

from theguardian.models import PolicyConfig
from theguardian.policy import PolicyEngine, PolicyError, read_policy, write_policy

GOOD = "agents:\n  a:\n    allowed_servers:\n      - name: fs\n        allowed_tools: [read]\n"


def test_broken_edit_keeps_the_last_good_policy(tmp_path: Path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text(GOOD)
    engine = PolicyEngine(path)

    path.write_text("agents: [this is: not valid")
    assert engine.is_allowed("a", "fs", "read").allowed
    assert not engine.is_allowed("a", "fs", "write").allowed
    assert engine.last_error is not None

    path.write_text(GOOD.replace("read", "write"))
    assert engine.is_allowed("a", "fs", "write").allowed
    assert engine.last_error is None


@pytest.mark.parametrize(
    "text",
    [
        GOOD.replace("allowed_tools", "allowed_tool"),
        GOOD + "default_policy: allow\n",
        GOOD + "        max_calls_per_minute: -1\n",
    ],
    ids=["misspelled key", "default allow", "negative limit"],
)
def test_mistakes_are_errors_not_silently_wider_access(tmp_path: Path, text: str) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text(text)
    with pytest.raises(PolicyError):
        read_policy(path)


def test_missing_file_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(PolicyError, match="can't read"):
        PolicyEngine(tmp_path / "nope.yaml")


def test_write_policy_round_trips_and_leaves_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text(GOOD)
    config = read_policy(path)
    write_policy(path, config)
    assert read_policy(path) == config
    assert [p.name for p in tmp_path.iterdir()] == ["policy.yaml"]
    assert isinstance(config, PolicyConfig)


def test_zero_calls_per_minute_means_none(tmp_path: Path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text(GOOD + "        max_calls_per_minute: 0\n")
    assert not PolicyEngine(path).is_allowed("a", "fs", "read").allowed
