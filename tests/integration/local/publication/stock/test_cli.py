"""Stock publication CLI admission, dry-run and nonpublic completion refusal."""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.policy import (
    STOCK_BASE_REPOSITORY,
    validate_base_receipt,
)
from batocera_gow.host.remote_payload.json_data import decode, record

from .fixtures import PUBLICATION_PROCESS_FIXTURE


def test_installed_base_dry_run_cannot_authenticate_or_touch_registry(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """The real CLI admits selected local records before any auth or remote effects."""
    paths, selected, state = base_input
    fixture = PUBLICATION_PROCESS_FIXTURE
    before = state.read_bytes()
    completed = subprocess.run(  # noqa: S603
        args=[
            sys.executable,
            "-m",
            "batocera_gow.host.publication.cli",
            "--project-root",
            str(paths.root),
            "--stock-base-record",
            str(selected),
            "--github-auth",
            "--dry-run",
        ],
        env={
            **os.environ,
            "PATH": "",
            "DOCKER": shlex.join([sys.executable, str(fixture), str(state)]),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 0, completed.stderr
    plan = record(decode(completed.stdout))
    assert str(plan["immutable_reference"]).startswith(
        STOCK_BASE_REPOSITORY + ":batocera-v"
    )
    assert plan["registry"] == "not-contacted"
    assert plan["upload_timeout_seconds"] == 600
    assert state.read_bytes() == before
    assert not (paths.root / "output/tmp").exists()


@pytest.mark.parametrize(
    ("selector", "error"),
    [
        ("--resumable-43", "only admits the pinned 43.1 stock base"),
        ("--resumable-44", "only admits the pinned 44/v3 stock base"),
    ],
)
def test_installed_resumable_refuses_other_build_before_credentials(
    base_input: tuple[ProjectPaths, Path, Path], selector: str, error: str
) -> None:
    """An opt-in dry run still rejects a different image before auth or allocation."""
    paths, selected, state = base_input
    before = state.read_bytes()
    completed = subprocess.run(  # noqa: S603
        args=[
            sys.executable,
            "-m",
            "batocera_gow.host.publication.cli",
            "--project-root",
            str(paths.root),
            "--stock-base-record",
            str(selected),
            "--github-auth",
            "--dry-run",
            selector,
        ],
        env={**os.environ, "PATH": "", "DOCKER": "must-not-execute"},
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 1
    assert error in completed.stderr
    assert state.read_bytes() == before
    assert not (paths.root / "output/tmp").exists()


def test_installed_base_upload_remains_nonpassing_without_public_verification(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """Uploading an immutable version alone must not report public completion."""
    paths, selected, state = base_input
    fixture = PUBLICATION_PROCESS_FIXTURE
    completed = subprocess.run(  # noqa: S603
        args=[
            sys.executable,
            "-m",
            "batocera_gow.host.publication.cli",
            "--project-root",
            str(paths.root),
            "--stock-base-record",
            str(selected),
            "--no-github-auth",
        ],
        env={
            **os.environ,
            "PATH": "",
            "DOCKER": shlex.join([sys.executable, str(fixture), str(state)]),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 1, completed.stderr
    assert "awaiting-public-verification" in completed.stdout
    receipt = record(
        decode(
            (selected.parent / "base-publication-manifest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    assert receipt["status"] == "awaiting-public-verification"
    with pytest.raises(ValueError, match="complete public"):
        validate_base_receipt(receipt)
