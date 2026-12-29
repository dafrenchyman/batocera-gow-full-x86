"""Installed module help and parser refusal stop before SSH."""

import io
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from batocera_gow.host.deployment.transport import payload_archive
from batocera_gow.host.remote_payload.deployment.beta_activation import (
    CURRENT_BETA_RUNNER,
)
from tests.integration.local.deployment.registration_fixtures import (
    NEW_BETA_RUNNER,
    NEW_BETA_TITLE,
)


def test_payload_zip_has_unique_members_and_installed_cli_help(tmp_path: Path) -> None:
    """Installed help and the stdlib payload have no duplicate package initializer."""
    with zipfile.ZipFile(io.BytesIO(payload_archive())) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert "batocera_gow/host/remote_payload/deployment/beta_activation.py" in names
    result = subprocess.run(
        [sys.executable, "-m", "batocera_gow.host.deployment.cli", "--help"],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--register-copy" in result.stdout
    assert "--template-runner" in result.stdout
    assert "--allow-session-interruption" in result.stdout


@pytest.mark.parametrize(
    "arguments",
    [
        ["--register-copy"],
        ["--register-copy", "--local"],
        ["--prepare", "--template-runner", CURRENT_BETA_RUNNER],
        ["--prepare", "--allow-session-interruption"],
        [
            "--register-copy",
            "--local",
            "--template-runner",
            CURRENT_BETA_RUNNER,
            "--runner-name",
            NEW_BETA_RUNNER,
            "--title",
            NEW_BETA_TITLE,
            "--allow-session-interruptio",
        ],
        ["--register", "--allow-session-interruption"],
        ["--inspect-session", "--allow-session-interruption"],
        ["--collect-logs", "--allow-session-interruption"],
    ],
)
def test_cli_refuses_incomplete_or_cross_action_copy_before_ssh(
    tmp_path: Path, arguments: list[str]
) -> None:
    """Public parser cannot expose an incomplete or accidentally generic copy route."""
    result = subprocess.run(  # noqa: S603  # Only declared parser-refusal arguments.
        [sys.executable, "-m", "batocera_gow.host.deployment.cli", *arguments],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert "--register-copy" in result.stderr
    assert list(tmp_path.iterdir()) == []
