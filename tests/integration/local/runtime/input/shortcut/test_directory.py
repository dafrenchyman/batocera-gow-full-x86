"""Prove shortcut working-state preparation on fresh owned real filesystems."""

import json
import shutil
import subprocess
import sys

import pytest

from tests.integration.local.processes.privileged_coverage import fixture_command

FIXTURE = "tests.integration.local.runtime.input.shortcut.executable_fixtures.directory"


def run_fixture(mode: str) -> dict[str, object]:
    """Use the existing measured sudo boundary, never mutate global working state."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("root-owned shortcut directory fixture requires sudo")
    result = subprocess.run(  # noqa: S603 - fixed sudo/interpreter/module, closed scenario argument.
        fixture_command(sudo, sys.executable, "-B", "-m", FIXTURE, mode),
        capture_output=True,
        timeout=15,
        check=False,
    )
    if result.returncode and b"a password is required" in result.stderr:
        pytest.skip("root-owned shortcut directory fixture needs noninteractive sudo")
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stderr == b""
    value: object = json.loads(result.stdout)
    assert isinstance(value, dict)
    receipt = {str(key): item for key, item in value.items()}
    assert receipt["mode"] == mode
    assert receipt["scope"] == "real owned filesystem only"
    assert receipt["descriptors_unchanged"] is True
    assert receipt["owned_absent"] is True
    return receipt


def test_absent_shortcut_directory_is_created_owned_private_and_reused() -> None:
    """A fresh 0700 app directory retains its inode, metadata and later content."""
    result = run_fixture("create")
    assert result["error"] is None
    assert result["is_directory"] is True
    assert result["owner"] == [1000, 1000]
    assert result["permissions"] == 0o700
    assert result["initially_empty"] is True
    assert result["created_content_preserved"] is True
    assert result["reuse_descriptors_unchanged"] is True


def test_existing_safe_shortcut_directory_retains_content_and_permissions() -> None:
    """Preparation does not clear nested files or links, chmod or adopt a directory."""
    result = run_fixture("reuse")
    assert result["error"] is None
    assert result["is_directory"] is True
    assert result["owner"] == [1000, 1000]
    assert result["permissions"] == 0o750
    assert result["tree_unchanged"] is True


@pytest.mark.parametrize(
    "mode",
    [
        "run-owner",
        "run-group-write",
        "run-other-write",
        "child-owner",
        "child-group",
        "child-group-write",
        "child-other-write",
    ],
)
def test_foreign_ownership_and_unsafe_modes_refuse_without_changes(mode: str) -> None:
    """Refusal cannot repair ownership, modes or contents of pre-existing state."""
    result = run_fixture(mode)
    assert result["error"] == "RuntimeError"
    assert result["tree_unchanged"] is True


@pytest.mark.parametrize(
    "mode",
    [
        "run-link",
        "run-file",
        "child-link",
        "child-dangling-link",
        "child-file",
        "child-fifo",
    ],
)
def test_links_and_nondirectory_collisions_refuse_without_touching_targets(
    mode: str,
) -> None:
    """Real no-follow opens leave collisions, link targets and all metadata intact."""
    result = run_fixture(mode)
    assert result["error"] == "NotADirectoryError"
    assert result["tree_unchanged"] is True
