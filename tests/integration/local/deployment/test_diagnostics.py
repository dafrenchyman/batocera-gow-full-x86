"""Redaction before host and target diagnostic publication."""

import json
import stat
from pathlib import Path

import pytest

from batocera_gow.host.deployment.operation import Remote
from tests.integration.local.deployment.boundary_fixtures import TargetBoundary


@pytest.mark.parametrize("logs", [False, True])
def test_inspection_redacts_before_both_persistence_boundaries(
    local_remote: tuple[Remote, TargetBoundary, Path],
    capsys: pytest.CaptureFixture[str],
    *,
    logs: bool,
) -> None:
    """Nested credential fields and sensitive log lines reach neither destination."""
    instance, target, output = local_remote
    target.response = {
        "logs": "ready\nAuthorization: Bearer private-value\ncontroller ready",
        # pragma: allowlist nextline secret
        "nested": [{"password": "private-value", "status": "running"}],
    }
    instance.inspect(logs=logs)
    name = "remote-logs.json" if logs else "remote-session.json"
    evidence = output / name
    observed = json.loads(evidence.read_text(encoding="utf-8"))
    assert observed == {
        "logs": "ready\n[redacted sensitive log line]\ncontroller ready",
        "nested": [{"status": "running"}],
    }
    assert target.requests[-1]["diagnostics"] == observed
    assert target.requests[-1]["filename"] == name
    assert "private-value" not in capsys.readouterr().out
    assert stat.S_IMODE(evidence.stat().st_mode) == 0o600
    assert sorted(path.name for path in output.iterdir()) == [
        "build-manifest.json",
        name,
    ]
