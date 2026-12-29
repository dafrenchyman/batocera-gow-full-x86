"""Observe ordinary Guide chords through the existing service's public socket."""

import json
import shutil
import subprocess
import sys

import pytest

from tests.integration.local.processes.privileged_coverage import fixture_command

FIXTURE = (
    "tests.integration.local.runtime.input.shortcut.executable_fixtures.ordinary_chord"
)


def request(mode: str) -> dict[str, object]:
    """Own a bounded root fixture which creates no kernel device or mount."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("numeric peer fixture requires noninteractive sudo")
    result = subprocess.run(  # noqa: S603 - fixed fixture module and closed test mode, no shell.
        fixture_command(sudo, sys.executable, "-m", FIXTURE, mode),
        capture_output=True,
        timeout=20,
        check=False,
    )
    if result.returncode and b"a password is required" in result.stderr:
        pytest.skip("numeric peer fixture requires noninteractive sudo")
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stderr == b""
    value: object = json.loads(result.stdout)
    assert isinstance(value, dict)
    return {str(key): item for key, item in value.items()}


@pytest.mark.parametrize(
    ("action", "button", "keys"), [("menu", 304, [42, 59]), ("exit", 315, [42, 1])]
)
def test_ordinary_request_writes_only_guide_chord_and_observes_ordered_final_keyboard(
    action: str, button: int, keys: list[int]
) -> None:
    """No shortcut API can replace the actual source and final event evidence."""
    result = request(action)
    assert result["ok"] is True
    assert result["status"] == "passed"
    assert result["shortcut_api_used"] is False
    assert result["source_edges"] == [
        [1, 316, 1],
        [1, button, 1],
        [1, button, 0],
        [1, 316, 0],
    ]
    assert result["events"] == [
        [1, keys[0], 1],
        [1, keys[1], 1],
        [1, keys[0], 0],
        [1, keys[1], 0],
    ]
    assert result["neutral"] is True
    assert result["held"] == 0
    assert result["admission"]
    if action == "menu":
        assert result["core_input_leaked"] is False


@pytest.mark.parametrize(
    "failure", ["duplicate", "missing-release", "not-neutral", "changed-fd"]
)
def test_ordinary_request_refuses_duplicate_missing_release_held_final_or_changed_fd(
    failure: str,
) -> None:
    """A completed request cannot conceal a wrong exact-once consumer sequence."""
    result = request(failure)
    assert result["ok"] is False
    assert "invariants" in str(result["error"])
    assert result["held"] == 0
    assert result["source_edges"] == [
        [1, 316, 1],
        [1, 304, 1],
        [1, 304, 0],
        [1, 316, 0],
    ]


@pytest.mark.parametrize("mode", ["menu-zero", "menu-configured", "menu-append"])
def test_menu_modifier_obeys_actual_selected_hotkey_frame_policy(mode: str) -> None:
    """Core input stays blocked for zero, explicit-first and appended frame policy."""
    result = request(mode)
    assert result["ok"] is True
    assert result["core_input_leaked"] is False
    assert result["neutral"] is True
    assert result["held"] == 0
    assert result["source_edges"] == [
        [1, 316, 1],
        [1, 304, 1],
        [1, 304, 0],
        [1, 316, 0],
    ]
    assert result["events"] == [[1, key, value] for value in (1, 0) for key in (42, 59)]


@pytest.mark.parametrize(
    "mode",
    [
        "hotkey-include",
        "hotkey-unreadable",
        "hotkey-nonnumeric",
        "hotkey-long",
        "changed-emulator",
    ],
)
def test_unestablished_or_unbounded_hotkey_policy_refuses_before_input(
    mode: str,
) -> None:
    """Unknown policy or changed pinned process refuses before sending any input."""
    result = request(mode)
    assert result["ok"] is False
    assert result["source_edges"] == []
    assert result["held"] == 0
