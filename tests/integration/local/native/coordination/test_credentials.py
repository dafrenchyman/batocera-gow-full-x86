"""Explicit native consent and selected SSH identity admission."""

import pytest

from batocera_gow.host.native.cli import main
from batocera_gow.host.ssh_config import SettingsError, SSHConfig


def test_missing_or_invalid_ssh_and_unapproved_run_fail_before_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configuration rejection needs no real target or credential file."""
    monkeypatch.delenv("BATOCERA_GOW_SSH_TARGET", raising=False)
    assert main(["run", "frontend/full"]) == 2
    assert main(["run", "frontend/full", "--authorize-native"]) == 2
    for target in (
        "",
        "-oProxyCommand=bad",
        "wolf;touch bad",
        "user@host extra",
        "user@@host",
    ):
        with pytest.raises(SettingsError):
            SSHConfig.from_environment({"BATOCERA_GOW_SSH_TARGET": target})
    assert main(["list", "frontend/full", "transport/lifecycle"]) == 0


def test_alias_agent_and_optional_identity_path_need_no_key_reads() -> None:
    """The override is a pathname and ordinary SSH aliases remain unchanged."""
    agent = SSHConfig.from_environment({"BATOCERA_GOW_SSH_TARGET": "wolf-test"})
    assert agent.identity_file is None
    identity_config = SSHConfig.from_environment(
        {
            "BATOCERA_GOW_SSH_TARGET": "tester@[2001:db8::1]",
            "BATOCERA_GOW_SSH_IDENTITY_FILE": "/nonexistent/key with spaces",
        }
    )
    assert identity_config.identity_file == "/nonexistent/key with spaces"
    assert identity_config.target == "tester@[2001:db8::1]"
