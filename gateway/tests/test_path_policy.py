"""allowed_paths is a security boundary, so it gets its own adversarial tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from theguardian.policy import PolicyEngine, normalize_path

_POLICY = """
agents:
  a:
    allowed_servers:
      - name: fs
        allowed_paths: ["/data/public/**"]
default_policy: deny
"""


@pytest.fixture
def engine(tmp_path: Path) -> PolicyEngine:
    path = tmp_path / "policy.yaml"
    path.write_text(_POLICY)
    return PolicyEngine(path)


@pytest.mark.parametrize(
    "path",
    [
        "/data/public/../private/customers.csv",
        "/data/public/a/../../private/customers.csv",
        "/data/public/..\\private\\customers.csv",
        "/data/public/../../../../../etc/passwd",
        "/data/public/ok.txt\x00/../../private/x",
        "/data/public/%2e%2e/private/customers.csv",
        "/data/public/..%2fprivate/customers.csv",
        "/data/public/%252e%252e%252fprivate/customers.csv",
        "/data/public/..%5cprivate",
        "/data/public/a%00/../../private/x",
        "/data/public/%25252525252e%25252525252e/private",
        "/data/publicity/x.txt",
        "data/public/report.txt",
    ],
)
def test_escapes_are_denied(engine: PolicyEngine, path: str) -> None:
    assert not engine.is_allowed("a", "fs", "read_file", {"path": path}).allowed


@pytest.mark.parametrize(
    "path",
    [
        "/data/public",
        "/data/public/",
        "/data/public/r.txt",
        "/data/public/./r.txt",
        "//data/public/x/../r.txt",
        "/data/public/my%20report.txt",
        "/data/public/100%.txt",
    ],
)
def test_paths_inside_the_folder_still_work(engine: PolicyEngine, path: str) -> None:
    assert engine.is_allowed("a", "fs", "read_file", {"path": path}).allowed


@pytest.mark.parametrize(
    "params",
    [
        {"source": "/data/private/x", "destination": "/data/public/x"},
        {"source": "/data/public/x", "destination": "/etc/cron.d/x"},
        {"paths": ["/data/public/a", "/data/private/b"]},
        {"file_path": "/data/private/x"},
    ],
)
def test_every_path_argument_is_checked(
    engine: PolicyEngine, params: dict[str, object]
) -> None:
    assert not engine.is_allowed("a", "fs", "move_file", params).allowed


def test_normalize_path_refuses_to_climb_above_root() -> None:
    assert normalize_path("/../etc/passwd") is None
    assert normalize_path("/a/b/../c") == "/a/c"
