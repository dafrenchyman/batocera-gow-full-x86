"""Admit the real output and preserve native application stdin ownership."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.session import native_client as runtime

from .executables import EXECUTABLE_FIXTURES


def test_native_client_synchronizes_before_timing_and_stock_exec(
    native_client: dict[str, str], tmp_path: Path
) -> None:
    """A real child sees producer pixels and nominal120, not inherited requests."""
    selection = profile_selection("batocera-v44-v3")
    command = [sys.executable, str(EXECUTABLE_FIXTURES / "native_output_consumer.py")]
    # Exercise the native startup boundary without entering the privileged launcher.
    status = runtime.run_native_client(
        command=command, env=native_client, selection=selection
    )
    assert status == 0
    observed = json.loads((tmp_path / "consumer.json").read_text(encoding="utf-8"))
    current = observed["outputs"][0]["modes"][0]
    assert (current["width"], current["height"], current["refresh"]) == (1920, 1080, 0)
    assert "global.retroarch.video_refresh_rate=120" in observed["timing"]


@pytest.mark.parametrize(("stdin_state", "status"), [("closed", 0), ("cloexec", 23)])
def test_native_client_supplies_eof_without_changing_parent_stdin(
    native_client: dict[str, str], tmp_path: Path, stdin_state: str, status: int
) -> None:
    """Both exec generations get /dev/null; an owned CLOEXEC dirfd stays usable."""
    result = subprocess.run(  # noqa: S603 - fixed isolated driver, no shell.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "native_stdin_driver.py"),
            stdin_state,
            str(tmp_path),
            str(status),
        ],
        env=native_client,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == status, result.stderr.decode()
    for role in ("application", "descendant"):
        observed = json.loads((tmp_path / f"{role}.json").read_text(encoding="utf-8"))
        assert "stat_errno" not in observed, observed
        assert observed["stat"][0] & 0o170000 == 0o020000, observed
        assert observed["stat"][-1] == observed["null_rdev"], observed
        assert observed["flags"] == 0, observed
        assert observed["read"] == "", observed
        if role == "application":
            assert observed["descendant_status"] == 0
    driver = json.loads((tmp_path / "driver.json").read_text(encoding="utf-8"))
    assert driver["status"] == status
    if stdin_state == "closed":
        assert driver["before"] == driver["after"] == {"errno": 9}
    else:
        assert driver["after"].pop("usable_directory") is True
        assert driver["before"] == driver["after"]
        assert driver["before"]["flags"] == 1


def test_default_process_factory_still_inherits_stdin(
    tmp_path: Path,
) -> None:
    """The unchanged supervisor composition passes an inherited pipe sentinel."""
    result = subprocess.run(  # noqa: S603 - fixed isolated driver, no shell.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "native_stdin_driver.py"),
            "inherited",
            str(tmp_path),
            "0",
        ],
        input=b"legacy stdin sentinel",
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode()
    application = json.loads(
        (tmp_path / "application.json").read_text(encoding="utf-8")
    )
    assert application["read"] == b"legacy stdin sentinel".hex()
    assert application["stat"][0] & 0o170000 == 0o010000
    assert application["descendant_status"] == 0
    descendant = json.loads((tmp_path / "descendant.json").read_text(encoding="utf-8"))
    assert descendant["stat"][0] & 0o170000 == 0o010000
    assert descendant["read"] == ""


@pytest.mark.parametrize(
    "failure",
    [
        "malformed-initial",
        "ambiguous-output",
        "ambiguous-current",
        "unsupported-refresh",
        "unsupported-scale",
        "unsupported-transform",
        "unsupported-adaptive-sync",
        "unsupported-position",
        "invalid-dimensions",
        "failed-apply",
        "failed-initial-query",
        "failed-readback",
        "malformed-readback",
        "wrong-readback",
        "changed-metadata",
    ],
)
def test_native_client_refuses_bad_output_before_timing_or_child(
    native_client: dict[str, str], tmp_path: Path, failure: str
) -> None:
    """A zero apply status alone never admits a consumer or timing mutation."""
    state_path = tmp_path / "state.json"
    next_path = tmp_path / "next-state.json"
    initial = json.loads(state_path.read_text(encoding="utf-8"))
    after = json.loads(next_path.read_text(encoding="utf-8"))
    config = tmp_path / "home/userdata/system/batocera.conf"
    before_config = config.read_bytes()
    if failure == "malformed-initial":
        state_path.write_text("not-json", encoding="utf-8")
    elif failure == "ambiguous-output":
        state_path.write_text(json.dumps(initial * 2), encoding="utf-8")
    elif failure == "ambiguous-current":
        initial[0]["modes"] *= 2
        state_path.write_text(json.dumps(initial), encoding="utf-8")
    elif failure == "invalid-dimensions":
        initial[0]["modes"][0]["width"] = True
        state_path.write_text(json.dumps(initial), encoding="utf-8")
    elif failure.startswith("unsupported-"):
        key = failure.removeprefix("unsupported-").replace("-", "_")
        if key == "refresh":
            initial[0]["modes"][0]["refresh"] = 60
        else:
            initial[0][key] = {
                "scale": 2,
                "transform": "90",
                "adaptive_sync": False,
                "position": {"x": "0", "y": 0},
            }[key]
        state_path.write_text(json.dumps(initial), encoding="utf-8")
    elif failure.startswith("failed-"):
        key = {
            "failed-apply": "TEST_APPLY_EXIT",
            "failed-initial-query": "TEST_QUERY_EXIT",
            "failed-readback": "TEST_AFTER_QUERY_EXIT",
        }[failure]
        native_client[key] = "73"
    elif failure == "malformed-readback":
        next_path.write_text("{broken", encoding="utf-8")
    elif failure == "wrong-readback":
        after[0]["modes"][0]["height"] = 720
        next_path.write_text(json.dumps(after), encoding="utf-8")
    else:
        after[0]["position"]["x"] = 9
        next_path.write_text(json.dumps(after), encoding="utf-8")
    with pytest.raises(RuntimeError):
        runtime.run_native_client(
            command=[
                sys.executable,
                str(EXECUTABLE_FIXTURES / "native_output_consumer.py"),
            ],
            env=native_client,
            selection=profile_selection("batocera-v44-v3"),
        )
    assert not (tmp_path / "consumer.json").exists()
    assert config.read_bytes() == before_config
    outcomes = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (tmp_path / "receipts").glob("*.json")
    ]
    assert len(outcomes) == 1
    assert outcomes[0]["verified"] is False
    commands = [
        json.loads(line)
        for line in (tmp_path / "commands.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    applies = [args for args in commands if args != ["--json"]]
    assert len(applies) == (
        1
        if failure
        in {
            "failed-apply",
            "failed-readback",
            "malformed-readback",
            "wrong-readback",
            "changed-metadata",
        }
        else 0
    )


@pytest.mark.parametrize(
    "failure",
    [
        "missing-inner",
        "outer-socket",
        "missing-mode",
        "bad-mode",
        "legacy",
    ],
)
def test_native_client_admission_failure_never_queries_or_launches(
    native_client: dict[str, str],
    tmp_path: Path,
    failure: str,
) -> None:
    """Existing connection, immutable mode and backend prerequisite gates remain."""
    selection = profile_selection("batocera-v44-v3")
    if failure == "missing-inner":
        native_client.pop("WAYLAND_DISPLAY")
    elif failure == "outer-socket":
        native_client["WAYLAND_SOCKET"] = "3"
    elif failure == "missing-mode":
        native_client.pop("GOW_SESSION_MODE_FILE")
    elif failure == "bad-mode":
        (tmp_path / "producer.json").write_text("{}", encoding="utf-8")
    else:
        selection = profile_selection("batocera-v43.1-generic")
    config = tmp_path / "home/userdata/system/batocera.conf"
    before = config.read_bytes()
    with pytest.raises((RuntimeError, ValueError)):
        runtime.run_native_client(
            command=[
                sys.executable,
                str(EXECUTABLE_FIXTURES / "native_output_consumer.py"),
            ],
            env=native_client,
            selection=selection,
        )
    assert not (tmp_path / "consumer.json").exists()
    assert not (tmp_path / "commands.jsonl").exists()
    assert config.read_bytes() == before
