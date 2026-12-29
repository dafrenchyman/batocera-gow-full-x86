"""Exercise public lifecycle requests around modeled process/kernel boundaries.

Files, FD identities and independent receipt publication are real. Only the
external stock process table, input device and netlink operations are modeled;
these tests do not qualify a native route or execute a privileged notification.
"""

import errno
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.selection import ImageSelection

V44 = ImageSelection("44", "v3", "stock-labwc")


@pytest.mark.parametrize(
    "scenario",
    [
        "complete",
        "replaced-directory",
        "symlink-directory",
        "wrong-owner",
        "writable-directory",
        "occupied-file",
        "symlink-file",
    ],
)
def test_root_callback_receipt_survives_runtime_without_replacing_other_files(
    scenario: str,
) -> None:
    """Actual root-owned publication survives exit and refuses path substitution."""
    helper = (
        Path(__file__).parents[3]
        / "native/observations/executable_fixtures"
        / "stock_game_receipt.py"
    )
    sudo = shutil.which("sudo")
    assert sudo is not None
    completed = subprocess.run(  # noqa: S603 - resolved sudo executes only the maintained fixture and closed scenario.
        [sudo, "-n", sys.executable, str(helper), scenario],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert result["refused"] is (scenario != "complete")
    if scenario == "complete":
        assert result["receipt"] == {
            "status": "passed",
            "event": "gameStop",
            "caller": {"pid": 42},
        }
        assert (result["uid"], result["mode"], result["nlink"]) == (0, 0o600, 1)
        assert result["repeat_refused"] is True
        assert result["original_retained"] is True
    elif scenario == "occupied-file":
        assert result["other_retained"] is True
    elif scenario == "symlink-file":
        assert result["outside_retained"] is True


@pytest.mark.parametrize(
    "scenario", ["collect-complete", "collect-missing", "collect-wrong-owner"]
)
@pytest.mark.parametrize(
    ("case", "canonical_id"),
    [
        ("mrboom-mrboom", "mrboom/wayland"),
        ("mrboom-mrboom", "mrboom/wayland/refusal/launcher-error"),
        ("xbox-xemu", "xemu/stock"),
    ],
)
@pytest.mark.parametrize("display_backend", ["stock-labwc", "xwayland-openbox"])
def test_independent_root_collection_outlives_container_without_app_authority(
    scenario: str,
    case: str,
    canonical_id: str,
    display_backend: str,
) -> None:
    """A vanished runtime needs root evidence, never an application receipt copy."""
    helper = (
        Path(__file__).parents[3]
        / "native/observations/executable_fixtures"
        / "stock_game_receipt.py"
    )
    sudo = shutil.which("sudo")
    assert sudo is not None
    completed = subprocess.run(  # noqa: S603 - resolved sudo executes only the maintained fixture and closed scenario.
        [
            sudo,
            "-n",
            sys.executable,
            str(helper),
            scenario,
            case,
            display_backend,
            canonical_id,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert "emulator-probe.json" in result["files"]
    if display_backend == "xwayland-openbox" or (
        canonical_id.endswith("/launcher-error") and scenario == "collect-missing"
    ):
        assert "stock_game_stop_receipt" not in result
        assert "stock_game_stop_receipt_failure" not in result
    elif scenario == "collect-complete":
        assert result["stock_game_stop_receipt"] == {
            "status": "passed",
            "event": "gameStop",
            "caller": {"pid": 42},
        }
        assert "stock_game_stop_receipt_failure" not in result
    else:
        error = result["stock_game_stop_receipt_failure"]
        assert error["operation"] == "read-stock-game-stop-receipt"
        assert (error["class"], error["errno"]) == (
            ("FileNotFoundError", errno.ENOENT)
            if scenario == "collect-missing"
            else ("NativeError", None)
        )
        assert "stock_game_stop_receipt" not in result


@pytest.mark.parametrize(
    ("scenario", "case", "canonical_id", "received", "failure"),
    [
        (
            "collect-missing",
            "psx-duckstation",
            "duckstation/opengl/refusal/pre-chord-death",
            False,
            None,
        ),
        (
            "collect-complete",
            "psx-duckstation",
            "duckstation/opengl/refusal/pre-chord-death",
            True,
            None,
        ),
        (
            "collect-malformed",
            "psx-duckstation",
            "duckstation/opengl/refusal/pre-chord-death",
            False,
            "JSONDecodeError",
        ),
        (
            "collect-terminal-missing",
            "psx-duckstation",
            "duckstation/opengl",
            False,
            "FileNotFoundError",
        ),
        (
            "collect-complete",
            "xbox360-xenia-canary",
            "xenia/canary/refusal/pre-chord-death",
            True,
            None,
        ),
        (
            "collect-complete",
            "xbox360-xenia-canary",
            "xenia/canary",
            True,
            "FileNotFoundError",
        ),
    ],
    ids=[
        "refused-before-chord",
        "unexpected-receipt",
        "malformed-receipt",
        "normal-exit-then-failed",
        "refused-canary-partial-receipt",
        "passed-canary-missing-cold",
    ],
)
def test_root_game_stop_collection_requires_only_reached_terminal_receipts(
    scenario: str,
    case: str,
    canonical_id: str,
    *,
    received: bool,
    failure: str | None,
) -> None:
    """Real root evidence survives or fails independently of the final probe."""
    helper = (
        Path(__file__).parents[3]
        / "native/observations/executable_fixtures"
        / "stock_game_receipt.py"
    )
    sudo = shutil.which("sudo")
    assert sudo is not None
    completed = subprocess.run(  # noqa: S603 - resolved sudo runs the maintained fixture with closed inputs.
        [
            sudo,
            "-n",
            sys.executable,
            str(helper),
            scenario,
            case,
            "stock-labwc",
            canonical_id,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert "emulator-probe.json" in result["files"]
    receipt = result.get("stock_game_stop_receipt")
    if received:
        expected = {"status": "passed", "event": "gameStop", "caller": {"pid": 42}}
        assert receipt == (
            {"fresh": expected} if case == "xbox360-xenia-canary" else expected
        )
    else:
        assert receipt is None
    if failure is None:
        assert "stock_game_stop_receipt_failure" not in result
    else:
        assert result["stock_game_stop_receipt_failure"]["class"] == failure
