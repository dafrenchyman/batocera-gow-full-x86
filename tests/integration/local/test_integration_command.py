"""Public command, private filesystem and producer-to-reducer regressions."""

import errno
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from batocera_gow.host.execution_context import qualify_host_context
from batocera_gow.host.integration_results import (
    RunContext,
    aggregate_status,
    reduce_case,
)
from batocera_gow.host.native_artifacts import (
    ArtifactLimits,
    Artifacts,
    read_private_artifact,
)
from batocera_gow.host.native_remote import (
    NativeError,
    record,
    sequence,
)
from batocera_gow.host.native_request import RecoveryDeadline, RequestError, exchange
from batocera_gow.runtime.emulator_lifecycle import PrivateOutput
from batocera_gow.runtime.integration_cases import (
    admit_manifest_case,
    get_case,
    manifest_record,
    native_session_command,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection

V44 = ImageSelection("44", "v3", "stock-labwc")
V43 = ImageSelection("43.1", "generic", "xwayland-openbox")


def test_cli_group_union_and_unsupported_refusal_are_read_only(tmp_path: Path) -> None:
    """Actual installed host invocation lists all defined variants without settings."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native_integration",
            "list",
            "duckstation",
            "mrboom",
            "duckstation/opengl",
            "--image-profile",
            "batocera-v44-v3",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    identifiers = [case["id"] for case in report["cases"]]
    assert len(identifiers) == len(set(identifiers))
    assert "duckstation/opengl/refusal/wrong-window" in identifiers
    assert "duckstation/vulkan" in identifiers
    assert "mrboom/wayland@720p120" in identifiers
    assert "mrboom/x11/refusal/launcher-error" in identifiers
    refused = subprocess.run(
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native_integration",
            "run",
            "duckstation/opengl/refusal/launcher-error",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert refused.returncode == 2
    assert b"Unknown integration selector" in refused.stderr
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("invocation", "value", "error"),
    [
        *(
            (["cleanup", "--from-run", "origin"], value, "finite seconds")
            for value in ("0", "-1", "120.001", "inf", "nan")
        ),
        (["run", "all"], "1", "only for SSH cleanup --from-run"),
        (["collect", "--from-run", "origin"], "1", "only for SSH cleanup --from-run"),
        (
            ["cleanup", "--target", "local", "--from-run", "origin"],
            "1",
            "only for SSH cleanup --from-run",
        ),
        (["cleanup"], "1", "require exactly one --from-run"),
    ],
)
def test_cli_rejects_invalid_recovery_timeout_before_settings(
    tmp_path: Path,
    invocation: list[str],
    value: str,
    error: str,
) -> None:
    """An invalid override cannot use settings, create evidence or start a target."""
    refused = subprocess.run(  # noqa: S603 - fixed checked CLI and isolated paths.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native_integration",
            *invocation,
            f"--recovery-timeout-seconds={value}",
            "--env-file",
            "must-not-be-read",
            "--output",
            "must-not-be-created",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert refused.returncode == 2
    assert error.encode() in refused.stderr
    assert not list(tmp_path.iterdir())


def test_explicit_recovery_does_not_extend_deadline_for_process_settlement() -> None:
    """Actual success-looking stdout does not extend a spent recovery budget."""
    fixture = (
        Path(__file__).parent / "native_executable_fixtures/native_request_child.py"
    )
    deadline = RecoveryDeadline(time.monotonic() + 2.45)
    with pytest.raises(RequestError) as caught:
        exchange(
            command=[sys.executable, str(fixture), "payload-before-slow-settlement"],
            payload=b"request\n",
            timeout=15,
            recovery_deadline=deadline,
        )
    elapsed_after_deadline = time.monotonic() - deadline.expires_at
    retained = caught.value.exchange
    assert json.loads(retained.stdout)["ok"] is True
    assert retained.facts["timed_out"] is True
    assert retained.facts["exit_observed"] is False
    assert retained.facts["settled"] is True
    assert retained.facts["settlement_deadline"] == deadline.expires_at
    assert elapsed_after_deadline < 0


def test_cli_inapplicable_release_refuses_before_preparation(tmp_path: Path) -> None:
    """A known case on the wrong release is distinct from a bad invocation."""
    refused = subprocess.run(  # noqa: S603 - fixed command and owned output path.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native_integration",
            "run",
            "mrboom/wayland",
            "--image-profile",
            "batocera-v43.1-generic",
            "--output",
            str(tmp_path / "evidence"),
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert refused.returncode == 2
    assert b"No applicable integration cases for the selected image" in refused.stderr
    assert not list(tmp_path.iterdir())


def test_exact_leaf_excludes_refusals_and_legacy_wayland_is_inapplicable() -> None:
    """Leaf identity, group membership and selected-release support stay distinct."""
    assert [case.id for case in resolve_selectors(("mrboom/x11",))] == ["mrboom/x11"]
    rows = resolve_selectors(("mrboom", "mrboom/x11", "all"))
    assert len({case.id for case in rows}) == len(rows)
    (transport,) = resolve_selectors(("transport",))
    assert transport in rows
    assert transport == get_case("transport/lifecycle")
    assert transport.adapter == "session"
    assert any(case.adapter == "device-free-system" for case in rows)
    assert not get_case("mrboom/wayland").applicable(V43)
    assert get_case("frontend/full@720p120").applicable(V43)


@pytest.fixture
def dispatcher_bus_environment(tmp_path: Path) -> dict[str, str]:
    """Use host D-Bus binaries but keep the installed dispatcher argv fixed."""
    tools: dict[str, str] = {}
    for command in ("dbus-run-session", "dbus-daemon", "dbus-send"):
        binary = shutil.which(command)
        if binary is None:
            pytest.skip(f"Local session-bus fixture requires {command}")
        tools["FIXTURE_" + command.upper().replace("-", "_")] = binary
    helper = (
        Path(__file__).with_name("emulator_probe_helpers")
        / "duckstation_session_bus.py"
    )
    for script in ("integration.py", "emulator_probe.py", "runtime.py"):
        shutil.copyfile(helper, tmp_path / script)
    original = "unix:path=" + str(tmp_path / "no-inherited-session-bus")
    return {
        **tools,
        "PATH": str(tmp_path),
        "DBUS_SESSION_BUS_ADDRESS": original,
        "FIXTURE_ORIGINAL_SESSION_ADDRESS": original,
        "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=" + str(tmp_path / "system-bus"),
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
    }


def _run_bus_case(
    directory: Path, case: str, environment: dict[str, str]
) -> subprocess.CompletedProcess[bytes]:
    command = native_session_command(case)
    command[:2] = [sys.executable, str(directory / "integration.py")]
    with subprocess.Popen(  # noqa: S603 - fixed dispatcher and staged fixture paths.
        command,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            raise
    return subprocess.CompletedProcess(
        args=command, returncode=process.returncode, stdout=stdout, stderr=stderr
    )


@pytest.mark.parametrize(
    ("profile", "case", "debug", "private_bus"),
    [
        ("batocera-v44-v3", "duckstation/opengl", "0", True),
        ("batocera-v44-v3", "duckstation/vulkan", "1", True),
        ("batocera-v44-v3", "duckstation/opengl/refusal/wrong-window", "0", True),
        ("batocera-v43.1-generic", "duckstation/opengl", "1", False),
        ("batocera-v44-v3", "nes/fceumm", "1", False),
        ("batocera-v44-v3", "frontend/full", "0", False),
    ],
)
def test_only_v44_duckstation_shares_a_private_session_bus_with_its_stock_child(  # noqa: PLR0913 - separate observed case inputs and outcomes.
    tmp_path: Path,
    dispatcher_bus_environment: dict[str, str],
    *,
    profile: str,
    case: str,
    debug: str,
    private_bus: bool,
) -> None:
    """Keep a live bus outside stock reaping and preserve the child's exit and EOF."""
    environment = {
        **dispatcher_bus_environment,
        "FIXTURE_IMAGE_PROFILE": profile,
        "GOW_DEBUG": debug,
    }
    if not private_bus:
        environment["FIXTURE_DBUS_RUN_SESSION"] = str(tmp_path / "absent")
    result = _run_bus_case(directory=tmp_path, case=case, environment=environment)
    assert result.returncode == 23, result.stderr
    reply = record(cast("object", json.loads(result.stdout)))
    if case == "frontend/full":
        assert (reply["script"], reply["arguments"]) == ("runtime.py", ["frontend"])
    else:
        assert (reply["script"], reply["arguments"]) == ("emulator_probe.py", [])
    assert reply["case"] == case
    assert (reply["settlement"], reply["kernel_empty"], reply["report_eof"]) == (
        "natural",
        True,
        True,
    )
    probe = record(reply["probe"])
    assert probe == reply["stock"]
    assert probe["system_address"] == environment["DBUS_SYSTEM_BUS_ADDRESS"]
    assert probe["debug"] == debug
    assert (probe["uid"], probe["gid"], probe["groups"]) == (
        os.geteuid(),
        os.getegid(),
        os.getgroups(),
    )
    assert probe["stdin_eof"] is True
    if private_bus:
        assert probe["address"] != environment["DBUS_SESSION_BUS_ADDRESS"]
        assert isinstance(probe["bus_id"], str)
        assert probe["bus_id"]
    else:
        assert probe["address"] == environment["DBUS_SESSION_BUS_ADDRESS"]
        assert probe["bus_id"] is None


@pytest.mark.parametrize(
    ("missing", "status", "diagnostic"),
    [
        ("FIXTURE_DBUS_RUN_SESSION", 1, b"integration: [Errno 2]"),
        ("FIXTURE_DBUS_DAEMON", 127, b"failed to execute message bus daemon"),
    ],
)
def test_v44_duckstation_refuses_failed_session_bus_startup_before_the_probe(
    tmp_path: Path,
    dispatcher_bus_environment: dict[str, str],
    missing: str,
    status: int,
    diagnostic: bytes,
) -> None:
    """Do not fall back to a probe without a bus, even after admitting its recipe."""
    environment = {
        **dispatcher_bus_environment,
        "FIXTURE_IMAGE_PROFILE": "batocera-v44-v3",
        missing: str(tmp_path / "absent"),
    }
    result = _run_bus_case(
        directory=tmp_path, case="duckstation/opengl", environment=environment
    )
    assert result.returncode == status, result.stderr
    assert diagnostic in result.stderr
    assert not result.stdout
    assert (tmp_path / "integration-manifest.json").stat().st_mode & 0o777 == 0o600


def test_stream_quota_stops_generation_and_preserves_original_private_bytes(
    tmp_path: Path,
) -> None:
    """A streaming writer cannot fill storage before a later reader checks size."""
    limits = ArtifactLimits(artifact=8, case=16, run=32, history=64)
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex, limits=limits) as artifacts:
        original = b"\xff\x00raw\n"
        artifacts.put("original.log", original)
        assert read_private_artifact(artifacts.path / "original.log") == original
        generated = []

        def chunks() -> Iterator[bytes]:
            for index in range(100):
                generated.append(index)
                yield b"1234"

        with pytest.raises(NativeError, match="artifact evidence quota"):
            artifacts.put_stream("too-large.log", chunks())
        assert generated == [0, 1, 2]
        assert not (artifacts.path / "too-large.log").exists()
        assert artifacts.path.stat().st_mode & 0o777 == 0o700
        assert (artifacts.path / "original.log").stat().st_mode & 0o777 == 0o600
        with pytest.raises(FileExistsError):
            artifacts.put("original.log", b"new")
        assert read_private_artifact(artifacts.path / "original.log") == original


def test_nested_publishers_share_case_and_run_limits(tmp_path: Path) -> None:
    """Creating a child directory does not reset aggregate evidence allowance."""
    limits = ArtifactLimits(artifact=8, case=8, run=12, history=64)
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex, limits=limits) as parent:
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id="same-case"
        ) as first:
            first.put("first.log", b"123456")
        with (
            Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id="same-case"
            ) as second,
            pytest.raises(NativeError, match="case evidence quota"),
        ):
            second.put("second.log", b"789")
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id="another-case"
        ) as third:
            third.put("third.log", b"123456")
            with pytest.raises(NativeError, match="run evidence quota"):
                third.put("fourth.log", b"x")


def test_durable_context_preserves_primary_error_and_has_no_terminal_pass(
    tmp_path: Path,
) -> None:
    """Atomic current progress cannot erase an original failure with cleanup errors."""
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts, {"image": "exact-image", "selectors": ["nes/fceumm"]}
        )
        context.entered(
            "open-role",
            stage="startup",
            case_id="nes/fceumm",
            facts={"roles": {"emulator": {"pid": 11, "start": 22}}},
        )
        try:
            try:
                (tmp_path / "actual-missing-input").read_bytes()
            except OSError:
                message = "Implicit kernel boundary wrapper"
                # Deliberate implicit cause is asserted in the retained chain.
                raise NativeError(message)  # noqa: B904
        except NativeError as implicit:
            try:
                message = "Outer operation wrapper"
                # The explicit cause complements the implicit boundary.
                raise RuntimeError(message) from implicit  # noqa: TRY301
            except RuntimeError as original:
                context.failed("open-role", original)
        try:
            (tmp_path / "actual-missing-parent" / "cleanup").unlink()
        except OSError as secondary:
            context.failed("cleanup", secondary)
        retained = json.loads(
            read_private_artifact(artifacts.path / "run-context.json")
        )
        assert retained["status"] == "running"
        assert retained["original_failure"]["class"] == "RuntimeError"
        causes = retained["original_failure"]["causes"]
        assert [cause["class"] for cause in causes] == [
            "NativeError",
            "FileNotFoundError",
        ]
        assert causes[-1]["errno"] == errno.ENOENT
        assert str(tmp_path / "actual-missing-input") in causes[-1]["message"]
        assert causes[-1]["operands"]["filename"] == str(
            tmp_path / "actual-missing-input"
        )
        assert retained["original_failure"]["operation"] == "open-role"
        assert retained["secondary_failures"][0]["errno"] == errno.ENOENT
        assert retained["operations"][0]["roles"]["emulator"] == {
            "pid": 11,
            "start": 22,
        }
        with pytest.raises(NativeError, match="Only foreground"):
            artifacts.replace("original.log", b"not mutable")


def test_lost_reached_capture_and_unsettled_helper_cannot_pass(tmp_path: Path) -> None:
    """Saved success JSON is neither retained screenshot proof nor child settlement."""
    definition = get_case("nes/fceumm")
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        artifacts.put("selected.log", b"original startup\n")
        artifacts.put("emulator-probe.json", b'{"status":"passed"}\n')
        row = {
            "case_id": definition.id,
            "image": "sha256:" + "a" * 64,
            "build_id": "b" * 32,
            "selection": V44.record(),
            "debug": "1",
            "contract_version": definition.contract_version,
            "declaration": definition.record(V44),
            "behavior": "passed",
            "reached_stages": ["startup", "scenario", "rendered"],
            "cleanup": {"status": "passed"},
            "evidence": {
                "files": {
                    "selected.log": "selected.log",
                    "emulator-probe.json": "emulator-probe.json",
                }
            },
        }
        reduced = reduce_case(definition, row, selection=V44, directory=artifacts.path)
        assert reduced["behavior"] == "passed"
        assert reduced["status"] == "failed"
        failures = sequence(reduced["diagnostic_failures"])
        assert any(
            record(failure).get("evidence") == "emulator-before-exit.png"
            for failure in failures
        )
        assert any(
            record(failure)["operation"] == "admit-process-settlement"
            for failure in failures
        )
        early = {
            **row,
            "reached_stages": [],
            "behavior": "failed",
            "original_failure": {"class": "MediaError", "operation": "select"},
        }
        retained = reduce_case(
            definition, early, selection=V44, directory=artifacts.path
        )
        assert retained["original_failure"] == early["original_failure"]
        assert retained["diagnostic_failures"] == []
        helper = {
            **row,
            "reached_stages": [],
            "process_settlement": {
                "payload_received": True,
                "exit_observed": False,
                "stdout_eof": False,
                "stderr_eof": False,
                "settled": False,
            },
        }
        assert (
            reduce_case(definition, helper, selection=V44, directory=artifacts.path)[
                "status"
            ]
            == "failed"
        )
        forgotten = {**row, "reached_stages": [], "evidence": {"files": {}}}
        forgotten.pop("process_settlement", None)
        rejected = reduce_case(
            definition, forgotten, selection=V44, directory=artifacts.path
        )
        assert rejected["status"] == "failed"
        assert {
            record(failure)["operation"]
            for failure in sequence(rejected["diagnostic_failures"])
        } >= {
            "admit-case-stages",
            "admit-process-settlement",
        }
        unbound = {**forgotten, "image": None, "build_id": None}
        assert any(
            record(failure)["operation"] == "admit-case-contract"
            for failure in sequence(
                reduce_case(
                    definition, unbound, selection=V44, directory=artifacts.path
                )["diagnostic_failures"]
            )
        )
        assert (
            aggregate_status(
                [{"status": "blocked"}, {"status": "visual review pending"}]
            )
            == "incomplete"
        )


@pytest.mark.parametrize("scope", ["display", "full"])
def test_native_frontend_refuses_missing_review_captures(
    tmp_path: Path, scope: str
) -> None:
    """A startup screenshot alone cannot make the native frontend reviewable."""
    definition = get_case("frontend/" + scope)
    artifact_root = tmp_path / "evidence"
    with Artifacts(artifact_root, uuid.uuid4().hex) as artifacts:
        row = {
            "case_id": definition.id,
            "image": "sha256:" + "a" * 64,
            "build_id": "b" * 32,
            "selection": V44.record(),
            "debug": "1",
            "contract_version": definition.contract_version,
            "declaration": definition.record(V44),
            "behavior": "passed",
            "reached_stages": ["startup", "scenario", "rendered"],
            "cleanup": {"status": "passed"},
            "visual_acceptance": "not-required",
            "evidence": {"files": {}},
        }
        reduced = reduce_case(definition, row, selection=V44, directory=artifacts.path)
        assert reduced["visual_acceptance"] == "unreviewed"
        assert reduced["status"] == "failed"
        missing = {
            record(failure).get("evidence")
            for failure in sequence(reduced["diagnostic_failures"])
        }
        assert missing >= {
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
        }
        keyboard = {
            "frontend-keyboard-before.png",
            "frontend-keyboard-after-1.png",
            "frontend-keyboard-after-2.png",
        }
        assert missing & keyboard == (keyboard if scope == "full" else set())


def test_undeleted_partial_bytes_keep_the_run_reservation(tmp_path: Path) -> None:
    """Actual unlink refusal cannot release bytes for another independent case."""
    limits = ArtifactLimits(artifact=8, case=8, run=6, history=64)
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex, limits=limits) as parent:
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id="first"
        ) as first:

            def source() -> Iterator[bytes]:
                yield b"1234"
                first.path.chmod(0o500)
                message = "Original source failure"
                raise RuntimeError(message)

            try:
                with pytest.raises(
                    RuntimeError, match="Original source failure"
                ) as caught:
                    first.put_stream("partial.log", source())
            finally:
                first.path.chmod(0o700)
            assert any("PermissionError" in note for note in caught.value.__notes__)
            residue = list(first.path.iterdir())
            assert len(residue) == 1
            assert residue[0].read_bytes() == b"1234"
        with (
            Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id="second"
            ) as second,
            pytest.raises(NativeError, match="run evidence quota"),
        ):
            second.put("another.log", b"567")


def test_selected_case_contract_admission_is_not_a_global_default_pin() -> None:
    """A selected version change refuses; an unrelated case revision does not."""
    definition = replace(get_case("nes/fceumm"), contract_version=7)
    captured = manifest_record(V44)
    cases = [
        definition.record(V44) if record(case)["id"] == definition.id else record(case)
        for case in sequence(captured["cases"])
    ]
    captured["cases"] = cases
    admit_manifest_case(captured, definition, V44)
    with pytest.raises(ValueError, match="case contract differs"):
        admit_manifest_case(captured, replace(definition, contract_version=8), V44)
    captured["cases"] = [
        {**case, "contract_version": 99} if case["id"] == "duckstation/opengl" else case
        for case in cases
    ]
    admit_manifest_case(captured, definition, V44)


@pytest.mark.parametrize(
    ("action", "eof"),
    [("closed-pipes-without-exit", True), ("payload-without-eof", False)],
)
def test_actual_payload_and_pipe_closure_do_not_supply_child_exit(
    action: str,
    *,
    eof: bool,
) -> None:
    """The public exchange observes real independent pipes, exit and cleanup."""
    fixture = (
        Path(__file__).parent / "native_executable_fixtures/native_request_child.py"
    )
    with pytest.raises(RequestError) as caught:
        exchange([sys.executable, str(fixture), action], b"request\n", timeout=0.25)
    retained = caught.value.exchange
    assert json.loads(retained.stdout)["ok"] is True
    assert retained.stderr == b"unclassified-private\x00\xff\n"
    assert retained.facts["stdout_eof"] is eof
    assert retained.facts["stderr_eof"] is eof
    assert retained.facts["exit_observed"] is False
    assert retained.facts["settled"] is True
    facts = caught.value.facts
    assert facts is not None
    assert record(facts["transport"])["control_lost"] is True


def test_actual_settled_exchange_retains_unclassified_original_stderr() -> None:
    """A real completed child retains bytes that no classifier recognized."""
    fixture = (
        Path(__file__).parent / "native_executable_fixtures/native_request_child.py"
    )
    retained = exchange(
        [sys.executable, str(fixture), "success"], b"request\n", timeout=2
    )
    assert json.loads(retained.stdout)["result"]["received"] == len(b"request\n")
    assert retained.stderr == b"unclassified-private\x00\xff\n"
    assert all(
        retained.facts[key] is True
        for key in (
            "exit_observed",
            "stdout_eof",
            "stderr_eof",
            "settled",
        )
    )


def test_actual_child_context_and_creation_policy_are_published(tmp_path: Path) -> None:
    """The actual qualified interpreter imports from the real child working dir."""
    observed = qualify_host_context(cwd=tmp_path, environment=os.environ)
    assert observed["cwd"] == str(tmp_path.resolve())
    assert observed["interpreter"] == str(Path(sys.executable).resolve())
    assert observed["invocation_interpreter"] == str(Path(sys.executable).absolute())
    assert observed["prefix"] == sys.prefix
    assert observed["umask"] == 0o022
    settlement = observed["process_settlement"]
    assert isinstance(settlement, dict)
    assert all(
        settlement[key] is True
        for key in (
            "payload_received",
            "exit_observed",
            "stdout_eof",
            "stderr_eof",
            "settled",
        )
    )
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(artifacts, {"host_execution_context": observed})
        context.settled("failed", cleanup_complete=True)
        retained = json.loads(
            read_private_artifact(artifacts.path / "run-context.json")
        )
        assert retained["host_execution_context"] == observed


def test_unfinished_private_pipe_retains_unclassified_original_bytes(
    tmp_path: Path,
) -> None:
    """An open writer prevents EOF without hiding the bytes already acquired."""
    descriptor, writer = os.pipe()
    output = PrivateOutput(os.fdopen(descriptor, "rb", buffering=0))
    original = bytes((255, 0)) + b"unclassified-without-newline"
    try:
        os.write(writer, original)
        deadline = time.monotonic() + 1
        while output.retained_bytes < len(original) and time.monotonic() < deadline:
            time.sleep(0.005)
        assert output.read_complete(timeout=0.01) is None
        payload, state = output.snapshot_original()
        assert payload == original
        assert state["eof"] is False
        assert state["original_total_unknown"] is True
        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            artifacts.put("unfinished-private.log", payload)
            assert (
                read_private_artifact(artifacts.path / "unfinished-private.log")
                == original
            )
    finally:
        os.close(writer)
        output.close()
