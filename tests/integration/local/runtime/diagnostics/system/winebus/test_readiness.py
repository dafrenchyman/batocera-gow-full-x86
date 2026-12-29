"""Guard evidence regressions use process fixtures, never installed-Wine proof."""

import base64
import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system.winebus.commands import checked_readiness
from batocera_gow.runtime.diagnostics.system.winebus.validation import (
    validate_observation,
)
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.input.process_pins import process_stat
from tests.integration.local.runtime.emulators.xenia.executable_fixtures.wine64 import (
    initialize,
)
from tests.integration.local.runtime.emulators.xenia.fixtures import (
    environment as environment,  # noqa: PLC0414 - expose the existing pytest fixture by its declared name.
)
from tests.integration.local.runtime.emulators.xenia.fixtures import history
from tests.integration.local.runtime.emulators.xenia.fixtures import (
    wine as wine,  # noqa: PLC0414 - expose the existing pytest fixture by its declared name.
)


@pytest.fixture
def exited_children(
    monkeypatch: pytest.MonkeyPatch,
) -> dict[int, tuple[int, int]]:
    """Schedule procfs reads after real child exit without consuming wait status."""
    read_text = Path.read_text
    identities: dict[int, tuple[int, int]] = {}

    def after_exit(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path.parent.parent == Path("/proc") and path.name == "stat":
            pid = int(path.parent.name)
            if pid in identities:
                return read_text(path, encoding=encoding, errors=errors)
            status = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT)
            assert status is not None
            assert status.si_pid == pid
            value = read_text(path, encoding=encoding, errors=errors)
            fields = value[value.rindex(")") + 2 :].split()
            assert fields[0] == "Z"
            identities[pid] = int(fields[1]), int(fields[19])
            with pytest.raises(ProcessLookupError):
                process_stat(pid)
            return value
        return read_text(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", after_exit)
    return identities


@pytest.mark.parametrize("failed", [False, True])
def test_exited_original_commands_retain_identity_streams_and_readiness(
    *,
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    exited_children: dict[int, tuple[int, int]],
    failed: bool,
) -> None:
    """Zombie receipt acquisition must not replace a real query result or refusal."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    prefix = tmp_path / "prefix"
    environment["XENIA_FIXTURE_STDERR"] = "PRIVATE-COMMAND-STDERR\n"
    if failed:
        initialize(prefix, "")
        environment["XENIA_FIXTURE_FAULT"] = "failed-query"
        with pytest.raises(ReadinessError, match="Stock Wine could not complete"):
            checked_readiness(
                prefix=prefix,
                wine=wine,
                environment=environment,
                directory=directory,
                label="fast",
            )
    else:
        assert (
            checked_readiness(
                prefix=prefix,
                wine=wine,
                environment=environment,
                directory=directory,
                label="fast",
            )
            == "initialized"
        )
    receipt = json.loads((directory / "winebus-fast-private.json").read_bytes())
    settled = [row for row in receipt["commands"] if row["event"] == "settled"]
    assert len(settled) == (1 if failed else 5)
    assert len(exited_children) == len(settled)
    for command in settled:
        pid = command["pid"]
        parent, start = exited_children[pid]
        assert parent == os.getpid()
        assert command["start"] == start
        assert command["parent"] == parent
        assert command["exit"] == (25 if failed else 0)
        assert command["stdout"]["eof"] is True
        assert command["stderr"]["eof"] is True
        assert command["stdout"]["read_failed"] is False
        assert command["stderr"]["read_failed"] is False
        assert base64.b64decode(command["stderr"]["bytes_base64"]) == (
            b"PRIVATE-COMMAND-STDERR\n"
            + (b"PRIVATE-QUERY-FAILURE\n" if failed else b"")
        )
        assert not Path(f"/proc/{pid}").exists()
        with pytest.raises(ChildProcessError):
            os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG)
    if failed:
        assert "result" not in receipt
        assert receipt["original_failure"]["message"].startswith(
            "Stock Wine could not complete"
        )
        assert base64.b64decode(settled[0]["stdout"]["bytes_base64"]) == (
            b"PRIVATE-PARTIAL-QUERY\n"
        )
    else:
        validate_observation("fresh", receipt)
        assert settled[1]["argv"] == [str(wine.with_name("wineserver")), "-w"]
        assert settled[1]["stdout"]["bytes_base64"] == ""
        assert any(
            b"winebus" in base64.b64decode(row["stdout"]["bytes_base64"])
            for row in settled
        )


@pytest.mark.parametrize("failed", [False, True])
def test_unreadable_original_identity_keeps_drained_command_and_cause(  # noqa: PLR0913 - five independent fixture resources and the child outcome.
    *,
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    exited_children: dict[int, tuple[int, int]],
    monkeypatch: pytest.MonkeyPatch,
    failed: bool,
) -> None:
    """A genuine procfs refusal fails diagnostics without discarding original bytes."""
    read_text = Path.read_text

    def unreadable(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        value = read_text(path, encoding=encoding, errors=errors)
        if path.parent.parent == Path("/proc") and path.name == "stat":
            raise PermissionError(13, "owned child stat denied", str(path))
        return value

    monkeypatch.setattr(Path, "read_text", unreadable)
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    prefix = tmp_path / "prefix"
    initialize(prefix, "")
    environment["XENIA_FIXTURE_STDERR"] = "PRIVATE-COMMAND-STDERR\n"
    if failed:
        environment["XENIA_FIXTURE_FAULT"] = "failed-query"
    with pytest.raises(ReadinessError) as refused:
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="identity",
        )
    receipt = json.loads((directory / "winebus-identity-private.json").read_bytes())
    command = receipt["commands"][-1]
    assert len(exited_children) == 1
    assert command["pid"] in exited_children
    assert command["exit"] == (25 if failed else 0)
    assert command["stdout"]["eof"] is True
    assert command["stderr"]["eof"] is True
    assert base64.b64decode(command["stdout"]["bytes_base64"]).startswith(
        b"PRIVATE-PARTIAL-QUERY\n" if failed else b"HKEY_LOCAL_MACHINE"
    )
    assert base64.b64decode(command["stderr"]["bytes_base64"]).startswith(
        b"PRIVATE-COMMAND-STDERR\n"
    )
    assert command["identity_failure"]["class"] == "PermissionError"
    assert command["identity_failure"]["errno"] == 13
    assert "result" not in receipt
    if failed:
        assert str(refused.value).startswith("Stock Wine could not complete")
    else:
        assert isinstance(refused.value.__cause__, PermissionError)
        assert receipt["original_failure"]["cause"]["errno"] == 13


def test_command_refusal_survives_private_publication_failure(
    tmp_path: Path, wine: Path, environment: dict[str, str]
) -> None:
    """A diagnostic collision cannot replace the original failed child outcome."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    (directory / "winebus-failure-00-private.json").write_bytes(b"occupied")
    prefix = tmp_path / "prefix"
    initialize(prefix, "")
    environment["XENIA_FIXTURE_FAULT"] = "failed-query"
    with pytest.raises(ReadinessError, match="Stock Wine could not complete"):
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="failure",
        )
    receipt = json.loads((directory / "winebus-failure-private.json").read_bytes())
    assert receipt["original_failure"]["message"].startswith(
        "Stock Wine could not complete"
    )
    assert any(
        "FileExistsError" in note for note in receipt["original_failure"]["notes"]
    )
    assert "result" not in receipt


def test_real_guard_commands_keep_original_output_and_pending_lifecycle(
    tmp_path: Path, wine: Path, environment: dict[str, str]
) -> None:
    """Actual child commands and receipts survive the public readiness boundary."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    prefix = tmp_path / "prefix"
    assert (
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="fresh",
        )
        == "initialized"
    )
    receipt = json.loads((directory / "winebus-fresh-private.json").read_bytes())
    assert receipt["result"] == "initialized"
    assert receipt["pending_after"] is False
    validate_observation("fresh", receipt)
    settled = [row for row in receipt["commands"] if row["event"] == "settled"]
    assert len(settled) == 5
    assert settled[0]["pending"] is True
    assert settled[-1]["pending"] is True
    assert all(row["exit"] == 0 for row in settled)
    assert all(row["stdout"]["eof"] and row["stderr"]["eof"] for row in settled)
    assert any(
        b"winebus" in base64.b64decode(row["stdout"]["bytes_base64"]) for row in settled
    )
    assert (
        sum(row["argv"] == ["wineboot.exe", "--update"] for row in history(environment))
        == 1
    )


def test_guard_refusal_preserves_raw_stderr_and_exact_exception_before_cleanup(
    tmp_path: Path, wine: Path, environment: dict[str, str]
) -> None:
    """A failed real child is not converted into a typed successful control."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    prefix = tmp_path / "prefix"
    initialize(prefix, "missing-service")
    with pytest.raises(ReadinessError, match="Stock Wine could not complete"):
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="failure",
        )
    receipt = json.loads((directory / "winebus-failure-private.json").read_bytes())
    assert receipt["original_failure"]["class"] == "ReadinessError"
    assert receipt["stages"][-1] == "service"
    before = receipt["commands"][0]
    assert before["event"] == "before-cleanup"
    assert before["original_failure"]["class"] == "ReadinessError"
    final = receipt["commands"][-1]
    assert final["exit"] == 1
    assert base64.b64decode(final["stderr"]["bytes_base64"]) == (
        b"ERROR: The system was unable to find the specified registry key\n"
    )
    assert not (prefix / ".gow-winebus-initializing").exists()


@pytest.mark.parametrize("stamp", [None, b"1700000001\n", b"broken\n", b"9" * 100])
def test_update_refusal_retains_damaged_input_without_any_child(
    tmp_path: Path, wine: Path, environment: dict[str, str], stamp: bytes | None
) -> None:
    """Missing, stale, malformed and exact-bound timestamps refuse before queries."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    prefix = tmp_path / "prefix"
    initialize(prefix, "")
    marker = prefix / ".update-timestamp"
    if stamp is None:
        marker.unlink()
    else:
        marker.write_bytes(stamp)
    before = (prefix / "system.reg").read_bytes()
    with pytest.raises(ReadinessError, match="update"):
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="update",
        )
    receipt = json.loads((directory / "winebus-update-private.json").read_bytes())
    assert receipt["commands"] == []
    assert receipt["stages"][-1] == "update"
    assert history(environment) == []
    assert (prefix / "system.reg").read_bytes() == before
    assert (marker.read_bytes() if marker.exists() else None) == stamp


@pytest.mark.parametrize(
    "stamp", [b"1700000000\n", b"1700000000\r\n", b"0\n", b"0\r\n"]
)
def test_current_epoch_admits_both_line_endings(
    tmp_path: Path, wine: Path, environment: dict[str, str], stamp: bytes
) -> None:
    """Current timestamps admit live checks rather than being readiness receipts."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    prefix = tmp_path / "prefix"
    initialize(prefix, "")
    (prefix / ".update-timestamp").write_bytes(stamp)
    if stamp.startswith(b"0"):
        os.utime(wine.parent.parent / "share/wine/wine.inf", ns=(0, 0))
    assert (
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="current",
        )
        == "ready"
    )
    assert len(history(environment)) == 3


def test_retained_success_without_actual_commands_is_rejected() -> None:
    """A self-reported result cannot substitute for required command acquisition."""
    with pytest.raises(ValueError, match="command"):
        validate_observation("fresh", {"result": "initialized", "commands": []})


def test_missing_private_command_publication_cannot_pass_readiness(
    tmp_path: Path, wine: Path, environment: dict[str, str]
) -> None:
    """A real exclusive-publication failure cannot become a green guard receipt."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    (directory / "winebus-current-00-private.json").write_bytes(b"occupied")
    prefix = tmp_path / "prefix"
    initialize(prefix, "")
    with pytest.raises(ReadinessError, match="prefix or lock") as refused:
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=environment,
            directory=directory,
            label="current",
        )
    receipt = json.loads((directory / "winebus-current-private.json").read_bytes())
    assert "result" not in receipt
    assert receipt["original_failure"]["class"] == "ReadinessError"
    assert isinstance(refused.value.__cause__, FileExistsError)
    assert receipt["original_failure"]["cause"]["class"] == "FileExistsError"
    assert (directory / "winebus-current-00-private.json").read_bytes() == b"occupied"
