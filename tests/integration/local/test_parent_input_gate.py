"""Observe mandatory parent-input gate outcomes through actual pytest children."""

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from batocera_gow.host import parent_input_remote, qualification_checks
from batocera_gow.host.integration_evidence import retained_artifact_path
from batocera_gow.host.native_artifacts import (
    Artifacts,
    read_private_artifact,
    retention_file_pin,
)
from batocera_gow.host.native_remote import NativeError, record
from batocera_gow.host.native_request import Exchange, RequestError, exchange, sample
from batocera_gow.host.parent_input_remote import (
    RESOURCE_GATE,
    admit_resources,
    await_resource_gate,
    collect_files,
    driver_docker,
    install_files,
)
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.integration_cases import manifest_record
from batocera_gow.runtime.selection import profile_selection

from .mrboom_host_fixtures import mrboom_probe
from .test_native_integration import config as native_config

FIXTURES = Path(__file__).with_name("qualification_executable_fixtures")
IMAGE = "sha256:" + "a" * 64
BUILD_ID = "f" * 32


@pytest.mark.parametrize("problem", [None, "missing", "conflicting"])
def test_bound_parent_root_uses_original_runner_and_launch(
    tmp_path: Path, problem: str | None
) -> None:
    """A cleaned parent's original root is usable only through bound evidence."""
    owner = "1" * 32
    name = "gow-parent-pytest-" + owner
    pin = {
        "schema": 1,
        "root": "/tmp/gp-original",  # noqa: S108 - original capability fixture.
        "device": 2050,
        "inode": 867,
        "uid": 0,
        "token": "2" * 64,
        "owner": owner,
        "image": IMAGE,
        "build_id": BUILD_ID,
        "required_cases": 1,
        "creator_pid": 231,
        "creator_start": "200",
        "boot_id": "a0000000-0000-0000-0000-000000000000",
    }
    driver = {"name": name, "image": IMAGE, "build_id": BUILD_ID, "absent": True}
    runner = {
        "runner": {**driver, "root_pin": pin},
        "cleanup_complete": True,
        "retained_remote_root": None,
    }
    original = runner
    if problem == "missing":
        original = {**runner, "runner": driver}
    if problem == "conflicting":
        original = {**runner, "runner": {**driver, "root_pin": {**pin, "inode": 999}}}
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        for filename, data in {
            "parent-input-launch.json": {
                "owner": owner,
                "runner_name": name,
                "image": IMAGE,
                "build_id": BUILD_ID,
                "remote_root_prefix": "/tmp/gp-",  # noqa: S108 - producer prefix fixture.
            },
            "remote-runner.json": runner,
            "parent-input-report.json": {
                "image": IMAGE,
                "build_id": BUILD_ID,
                "cleanup_complete": True,
                "cases": [{"name": "parent-fixture", "status": "passed"}],
                "raw_evidence": {"remote-runner.json": original},
            },
        }.items():
            artifacts.put(filename, json.dumps(data).encode())
        binding = artifacts.published_binding("parent-input-report.json")
        if problem is not None:
            with pytest.raises(NativeError, match="Original parent root"):
                qualification_checks.bound_parent_root(artifacts.path, binding)
        else:
            found = qualification_checks.bound_parent_root(artifacts.path, binding)
            assert found == pin


# Exact image/build and manifest inputs are independent fixture authorities.
def parent_gate_checks(  # noqa: PLR0913
    directory: Path,
    *,
    image: str = IMAGE,
    build_id: str = BUILD_ID,
    fault: str = "none",
    required_cases: tuple[str, ...] | None = None,
    manifest: dict[str, object] | None = None,
) -> qualification_checks.ParentInputChecks:
    """Execute maintained pytest fixtures around independent modeled image input."""
    root = directory / "checkout"
    suite = root / "tests/integration/runtime/test_parent_input.py"
    suite.parent.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "parent_cases.py", suite)
    (root / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\naddopts=[]\n", encoding="utf-8"
    )
    executable = suite.parent / "executable_fixtures"
    executable.mkdir()
    probe, receipt = mrboom_probe()
    (executable / "stock-input.json").write_text(
        json.dumps({"probe": probe, "receipt": receipt}),
        encoding="utf-8",
    )
    (executable / "integration-manifest.json").write_text(
        json.dumps(
            manifest
            if manifest is not None
            else manifest_record(profile_selection("batocera-v44-v3"))
        ),
        encoding="utf-8",
    )
    inspection = directory / "image-inspect.json"
    inspection.write_text(
        json.dumps(
            {
                "Id": "sha256:" + "b" * 64 if fault == "wrong-image" else image,
                "Config": {
                    "Labels": {
                        "io.gow.full-x86.build-id": "e" * 32
                        if fault == "wrong-build"
                        else build_id
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    environment = dict(
        os.environ,
        PARENT_GATE_INSPECTION=str(inspection),
        PARENT_GATE_FAULT=fault,
        GOW_PARENT_INPUT_SOURCE="must-remove",
        GOW_PARENT_INPUT_SHIM="must-remove",
        PYTEST_ADDOPTS="--collect-only",
    )
    return qualification_checks.ParentInputChecks(
        root=root,
        image=image,
        build_id=build_id,
        processes=qualification_checks.SystemProcesses(),
        environment=environment,
        required_cases=integration_cases.PARENT_INPUT_CASES
        if required_cases is None
        else required_cases,
    )


def completed_parent_gate(
    directory: Path,
    *,
    image: str = IMAGE,
    build_id: str = BUILD_ID,
    fault: str = "none",
) -> tuple[dict[str, object], Path]:
    """Retain actual process evidence for aggregate and strict-review consumers."""
    check = parent_gate_checks(directory, image=image, build_id=build_id, fault=fault)
    artifacts = Artifacts(directory / "results", uuid.uuid4().hex)
    try:
        return check.run(artifacts), artifacts.path / "parent-input-report.json"
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "fault", ["none", "fail", "skip", "wrong-image", "wrong-build"]
)
def test_parent_gate_consumes_real_pytest_outcomes_and_observed_candidate(
    tmp_path: Path,
    fault: str,
) -> None:
    """A zero exit cannot hide skips or a separately observed wrong candidate."""
    result, report = completed_parent_gate(tmp_path, fault=fault)
    assert result["status"] == ("passed" if fault == "none" else "failed")
    assert result["normal_candidate"] is (fault not in ("wrong-image", "wrong-build"))
    assert result["experimental_overlay"] is False
    assert result["cleanup_complete"] is True
    assert result["exit_code"] == (1 if fault == "fail" else 0)
    cases = result["cases"]
    assert isinstance(cases, list)
    assert len(cases) == 12
    assert {record(row)["status"] for row in cases} == {
        "failed" if fault == "fail" else "skipped" if fault == "skip" else "passed"
    }
    assert report.is_file()
    assert all(
        path.stat().st_mode & 0o777 == 0o600
        for path in report.parent.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize(
    "damage",
    [
        "candidate",
        "cleanup",
        "xml",
        "outcome",
        "symlink",
        "combined",
        "source",
        "terminal",
        "stock-hook",
    ],
)
def test_retained_parent_gate_reloads_raw_evidence_instead_of_success_flags(
    tmp_path: Path,
    damage: str,
) -> None:
    """Changed observations and missing/private-path proof refuse local review."""
    result, report = completed_parent_gate(tmp_path)
    assert result["status"] == "passed"
    if damage == "xml":
        path = report.parent / "parent-input.xml"
        path.write_text("<testsuites/>", encoding="utf-8")
    else:
        name = {
            "candidate": "candidate.json",
            "cleanup": "consumer-cleanup.json",
            "outcome": "outcome.json",
            "symlink": "candidate.json",
            "combined": "combined-outcome.json",
            "source": "source-withdrawal.json",
            "terminal": "final-withdrawal.json",
            "stock-hook": "stock-game-stop-receipt.json",
        }[damage]
        path = next((report.parent / "cases").rglob(name))
        if damage == "symlink":
            target = tmp_path / "foreign.json"
            target.write_bytes(path.read_bytes())
            target.chmod(0o600)
            path.unlink()
            path.symlink_to(target)
        else:
            document = json.loads(path.read_bytes())
            document.update(
                {
                    "candidate": {"source_overlay": True},
                    "cleanup": {"absent": False},
                    "outcome": {"held": [42]},
                    "combined": {"parent_final_events": [[1, 30, 1]]},
                    "source": {"reader_enodev": False},
                    "terminal": {"node_absent": False},
                    "stock-hook": {"stock_dispatched": False},
                }[damage]
            )
            path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(NativeError):
        qualification_checks.retained_parent_input(
            report, image=IMAGE, build_id=BUILD_ID
        )


class ParentProcessTransport:
    """Run a finite external transport fixture instead of echoing gate requests."""

    def __init__(
        self,
        root: Path,
        fault: str,
        *,
        manifest: dict[str, object] | None = None,
    ) -> None:
        """Retain independently selected process inputs, not fabricated report rows."""
        self.root = root
        self.fault = fault
        self.manifest = manifest
        self.last_exchange: Exchange | None = None

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return actual pytest XML/candidates produced beyond the transport seam."""
        self.last_exchange = None
        request = dict(value)
        if self.manifest is not None:
            request["fixture_manifest"] = self.manifest
        try:
            observed = exchange(
                command=[
                    sys.executable,
                    str(FIXTURES / "parent_transport.py"),
                    self.fault,
                ],
                payload=json.dumps(request).encode(),
                cwd=self.root,
                environment=os.environ,
                timeout=timeout,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            raise
        try:
            envelope = record(json.loads(observed.stdout))
        except (NativeError, ValueError) as error:
            self.last_exchange = Exchange(
                stdout=sample(observed.stdout),
                stderr=observed.stderr,
                facts={**observed.facts, "control_lost": True},
            )
            message = "Malformed parent fixture control response"
            raise RequestError(message, self.last_exchange) from error
        self.last_exchange = Exchange(
            stdout=sample(observed.stdout),
            stderr=observed.stderr,
            facts={
                **observed.facts,
                "payload_received": True,
                "stdout_truncated": len(observed.stdout) > 65536,
            },
        )
        if observed.facts.get("returncode") != 0 or envelope.get("ok") is not True:
            message = "Parent fixture operation failed"
            raise RequestError(
                message,
                self.last_exchange,
                record(envelope.get("private_failure", {})),
            )
        return record(envelope.get("result"))


@pytest.mark.parametrize(
    "fault", ["none", "fail", "skip", "wrong-image", "wrong-build", "traversal"]
)
def test_remote_parent_gate_consumes_real_transferred_process_evidence(
    tmp_path: Path,
    fault: str,
) -> None:
    """The authorized-target adapter must not upgrade remote failure or bad files."""
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, fault)
    checks.native = native_config()
    artifacts = Artifacts(tmp_path / "remote-results", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == ("passed" if fault == "none" else "failed")
        if fault != "traversal":
            assert result["exit_code"] == (1 if fault == "fail" else 0)
            assert result["cleanup_complete"] is True
            assert (artifacts.path / "remote-runner.json").is_file()
            assert (
                qualification_checks.retained_parent_input(
                    artifacts.path / "parent-input-report.json",
                    image=IMAGE,
                    build_id=BUILD_ID,
                )
                == result
            )
        assert not (artifacts.path.parent / "foreign.json").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "fault",
    [
        "combined-missing",
        "combined-source-withdrawal",
        "combined-terminal",
        "combined-hook",
        "combined-menu",
        "combined-reflection",
        "combined-release",
        "combined-owner-loss",
        "combined-held-parent",
        "combined-forced-withdrawal",
    ],
)
def test_parent_gate_refuses_incomplete_actual_combined_process_receipts(
    tmp_path: Path,
    fault: str,
) -> None:
    """A successful test process cannot replace required combined raw proof."""
    result, report = completed_parent_gate(tmp_path, fault=fault)
    assert (report.parent / "parent-input.xml").is_file()
    assert result["status"] == "failed"


def test_parent_driver_pins_actual_docker_cli_closure_without_daemon_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The driver CLI works by absolute Nix closure with no PATH or host helpers."""
    for key in (
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
        "DOCKER",
    ):
        monkeypatch.delenv(key, raising=False)
    executable = driver_docker()
    assert Path(executable).is_relative_to("/nix/store")
    process = qualification_checks.SystemProcesses().run(
        [executable, "--version"],
        cwd=Path.cwd(),
        environment={"PATH": "/unavailable"},
        timeout=10,
    )
    assert process.returncode == 0
    assert process.stdout.startswith("Docker version ")


@pytest.mark.parametrize(
    "override",
    ["DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"],
)
def test_parent_driver_refuses_explicit_other_daemon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    override: str,
) -> None:
    """Endpoint settings cannot silently reach the default daemon on the target."""
    monkeypatch.setenv(override, "other-daemon")
    with pytest.raises(ValueError, match="endpoint override"):
        driver_docker()
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, "none")
    checks.native = native_config()
    artifacts = Artifacts(tmp_path / "endpoint-refusal", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        assert not (artifacts.path / "remote-runner.json").exists()
    finally:
        artifacts.close()


def test_parent_driver_fixture_subtree_remains_readable_under_private_umask(
    tmp_path: Path,
) -> None:
    """Only the mounted driver-source subtree admits the dropped app UID."""
    root = tmp_path / "private-driver"
    root.mkdir(mode=0o700)
    original = os.umask(0o077)
    try:
        install_files(
            root,
            {
                (
                    "tests/integration/runtime/executable_fixtures/parent_input.py"
                ): base64.b64encode(b'"""Finite diagnostic driver."""\n').decode(),
            },
        )
    finally:
        os.umask(original)
    fixture = root / "tests/integration/runtime/executable_fixtures"
    assert root.stat().st_mode & 0o777 == 0o700
    assert fixture.stat().st_mode & 0o777 == 0o755
    assert (fixture / "parent_input.py").stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize(
    "damage",
    [
        "absolute",
        "traversal",
        "empty",
        "report-symlink",
        "ancestor-symlink",
        "changed-bytes",
        "duplicate-case",
        "boolean-exit",
        "missing-exit",
        "malformed-xml",
    ],
)
def test_parent_report_refuses_unsafe_private_reference_or_changed_proof(
    tmp_path: Path,
    damage: str,
) -> None:
    """Reopen pinned original bytes and actual child operands without rewriting them."""
    result, report = completed_parent_gate(tmp_path)
    root = tmp_path
    reference = report.relative_to(root).as_posix()
    pin = retention_file_pin(root, reference, exact_change=True)
    assert (
        qualification_checks.retained_parent_input(
            report, image=IMAGE, build_id=BUILD_ID
        )
        == result
    )
    if damage in ("absolute", "traversal", "empty"):
        reference = {
            "absolute": str(report),
            "traversal": "../" + reference,
            "empty": "",
        }[damage]
    elif damage in ("report-symlink", "ancestor-symlink"):
        scope = tmp_path / "session-scope"
        scope.mkdir()
        root = scope
        link = scope / "borrowed"
        link.symlink_to(
            report if damage == "report-symlink" else report.parent,
            target_is_directory=damage == "ancestor-symlink",
        )
        reference = (
            "borrowed"
            if damage == "report-symlink"
            else "borrowed/parent-input-report.json"
        )
    elif damage == "malformed-xml":
        (report.parent / "parent-input.xml").write_bytes(b"<testsuites>")
    elif damage == "duplicate-case":
        candidate = next((report.parent / "cases").rglob("candidate.json"))
        duplicate = candidate.parent.with_name("duplicate-case")
        shutil.copytree(candidate.parent, duplicate)
        reduced = qualification_checks.parent_input_evidence(
            directory=report.parent, image=IMAGE, build_id=BUILD_ID, exit_code=0
        )
        assert reduced["status"] == "failed"
        assert reduced["normal_candidate"] is False
    else:
        metadata = report.stat()
        if damage == "changed-bytes":
            raw = report.read_bytes()
            report.write_bytes(raw.replace(b'"passed"', b'"failed"', 1))
            os.utime(report, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        else:
            retained = json.loads(report.read_bytes())
            if damage == "boolean-exit":
                retained["exit_code"] = False
            else:
                del retained["exit_code"]
            report.write_text(json.dumps(retained), encoding="utf-8")
            pin = retention_file_pin(root, reference, exact_change=True)
    original = {
        path: path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file() and not path.is_symlink()
    }

    def admit_original() -> None:
        path = retained_artifact_path(root, reference)
        read_private_artifact(path, pin=pin)
        qualification_checks.retained_parent_input(path, image=IMAGE, build_id=BUILD_ID)

    with pytest.raises(NativeError):
        admit_original()
    assert all(path.read_bytes() == data for path, data in original.items())
    assert {
        path for path in tmp_path.rglob("*") if path.is_file() and not path.is_symlink()
    } == set(original)


@pytest.mark.parametrize("bound", ["bytes", "files"])
def test_parent_retention_refuses_oversized_bundle_without_removing_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bound: str,
) -> None:
    """Real filesystem retention fails closed at either bounded transfer budget."""
    first = tmp_path / "first.json"
    second = tmp_path / "second.xml"
    first.write_bytes(b'{"status":"failed"}')
    second.write_bytes(b"<testsuites/>")
    monkeypatch.setattr(
        parent_input_remote,
        "MAX_BYTES" if bound == "bytes" else "MAX_FILES",
        1,
    )
    with pytest.raises(ValueError, match="bound"):
        collect_files(tmp_path)
    assert first.read_bytes() == b'{"status":"failed"}'
    assert second.read_bytes() == b"<testsuites/>"


def test_parent_retention_excludes_links_sockets_and_unrelated_binary(
    tmp_path: Path,
) -> None:
    """Only supported regular observations enter the transferable evidence bundle."""
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "candidate.json").write_bytes(b'{"image":"observed"}')
    (evidence / "capture.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (evidence / "helper.so").write_bytes(b"\x7fELF")
    foreign = tmp_path / "foreign.json"
    foreign.write_bytes(b'{"private":"outside"}')
    (evidence / "linked.json").symlink_to(foreign)
    with socket.socket(socket.AF_UNIX) as endpoint:
        endpoint.bind(str(evidence / "control.json"))
        bundle = collect_files(evidence)
    assert {
        name: base64.b64decode(encoded, validate=True)
        for name, encoded in bundle.items()
    } == {
        "candidate.json": b'{"image":"observed"}',
        "capture.png": b"\x89PNG\r\n\x1a\n",
    }
    assert foreign.read_bytes() == b'{"private":"outside"}'
    assert (evidence / "helper.so").read_bytes() == b"\x7fELF"


@pytest.mark.parametrize("fault", ["collision", "missing-exit"])
def test_remote_parent_transfer_rejects_overwrite_or_missing_process_outcome(
    tmp_path: Path,
    fault: str,
) -> None:
    """Transferred success rows cannot replace launch identity or invent exit zero."""
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, fault)
    checks.native = native_config()
    artifacts = Artifacts(tmp_path / "remote-results", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        assert record(result["failure"])["class"] == "NativeError"
        launch = json.loads((artifacts.path / "parent-input-launch.json").read_bytes())
        assert launch["image"] == IMAGE
        assert launch["build_id"] == BUILD_ID
        assert (artifacts.path / "parent-input.xml").read_bytes().startswith(b"<?xml")
        assert (artifacts.path / "remote-runner.json").exists() is (
            fault == "missing-exit"
        )
    finally:
        artifacts.close()


@pytest.mark.parametrize("fault", ["missing-target", "file-budget"])
def test_remote_parent_gate_requires_target_and_bounded_retained_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """No target or an excessive real bundle can become remote qualification."""
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, "none")
    if fault == "file-budget":
        checks.native = native_config()
        monkeypatch.setattr(qualification_checks, "MAX_PARENT_FILES", 1)
    artifacts = Artifacts(tmp_path / "remote-results", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        assert record(result["failure"])["class"] == "NativeError"
        assert not (artifacts.path / "remote-runner.json").exists()
        assert not (artifacts.path / "parent-input.xml").exists()
        assert (artifacts.path / "parent-input-launch.json").exists() is (
            fault == "file-budget"
        )
    finally:
        artifacts.close()


@pytest.mark.parametrize("role", ["driver", "producer", "consumer"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "docker-memory",
        "kernel-memory",
        "kernel-swap",
        "kernel-cpu",
        "kernel-pids",
    ],
)
def test_parent_resources_gate_real_child_before_any_fixture_work(
    tmp_path: Path, role: str, damage: str
) -> None:
    """A modeled resource mismatch cannot release a real owned input-work gate."""
    cpus = 2 if role == "driver" else 4
    prefix = {"driver": "pytest", "producer": "source", "consumer": "consumer"}[role]
    name = "gow-parent-" + prefix + "-" + "d" * 32
    owner = "d" * 32 if role == "driver" else name
    limits = {
        "Memory": 4294967296,
        "MemorySwap": 4294967296,
        "NanoCpus": cpus * 1000000000,
        "PidsLimit": 512,
    }
    container: dict[str, object] = {
        "Id": "c" * 64,
        "Name": "/" + name,
        "Image": IMAGE,
        "Config": {"Labels": {"io.gow.parent-input.owner": owner}},
        "State": {"Running": True, "Pid": os.getpid()},
        "HostConfig": limits,
    }
    if damage == "docker-memory":
        limits["Memory"] = 0
    kernel = ["0::/", "4294967296", "0", f"{cpus * 100000} 100000", "512"]
    faults = {
        "kernel-memory": (1, "max"),
        "kernel-swap": (2, "max"),
        "kernel-cpu": (3, "max 100000"),
        "kernel-pids": (4, "max"),
    }
    if damage in faults:
        index, value = faults[damage]
        kernel[index] = value
    inspection = tmp_path / "inspection.json"
    inspection.write_text(json.dumps([container]), encoding="utf-8")
    observed_kernel = tmp_path / "kernel.txt"
    observed_kernel.write_text("\n".join(kernel) + "\n", encoding="utf-8")
    work = tmp_path / "input-work-started"
    with subprocess.Popen(  # noqa: S603 - fixed owned gate fixture and project marker; no untrusted argv.
        [
            "/bin/sh",
            "-c",
            RESOURCE_GATE,
            "parent-resource-gate",
            sys.executable,
            str(FIXTURES / "parent_gate_child.py"),
            "work",
            str(work),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        grant = tmp_path / "resource-admitted"
        gate = grant if role == "consumer" else child.stdin
        arguments = (
            [
                sys.executable,
                str(FIXTURES / "parent_resources.py"),
                str(inspection),
                str(observed_kernel),
            ],
            name,
            IMAGE,
        )
        if damage == "none":
            proof = admit_resources(
                *arguments, gate=gate, deadline=time.monotonic() + 5
            )
            assert proof["gate_released"] is True
            assert proof["container"] == "c" * 64
            if role == "consumer":
                child.stdin.write(grant.read_text(encoding="utf-8"))
                child.stdin.flush()
        else:
            with pytest.raises(RuntimeError, match="resource"):
                admit_resources(
                    *arguments,
                    gate=gate,
                    deadline=time.monotonic() + 5,
                )
            assert not work.exists()
            assert not grant.exists()
        child.communicate(timeout=5)
        assert (child.returncode == 0) is (damage == "none")
    assert work.exists() is (damage == "none")


@pytest.mark.parametrize(
    "fault",
    ["missing-resource-proof", "kernel-resource-drift", "unreleased-resource-gate"],
)
def test_parent_gate_requires_effective_resources_despite_passing_cases(
    tmp_path: Path, fault: str
) -> None:
    """Passing real pytest items cannot replace missing/refused input admission."""
    result, _ = completed_parent_gate(tmp_path, fault=fault)
    assert result["status"] == "failed"
    assert result["normal_candidate"] is True
    assert result["evidence_complete"] is False
    assert result["cleanup_complete"] is True


def test_parent_resource_gate_announces_before_admission() -> None:
    """A real child must be waiting before Docker inspection may begin."""
    with subprocess.Popen(  # noqa: S603 - fixed shell gate plus owned sibling fixture; no external input.
        [
            "/bin/sh",
            "-c",
            RESOURCE_GATE,
            "gate",
            sys.executable,
            str(FIXTURES / "parent_gate_child.py"),
            "released",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdout is not None
        assert child.stdin is not None
        await_resource_gate(child.stdout, deadline=time.monotonic() + 2)
        assert child.poll() is None
        child.stdin.write("gow-parent-resources\n")
        child.stdin.flush()
        assert child.stdout.readline() == "released\n"
        assert child.wait(timeout=2) == 0


@pytest.mark.parametrize("marker", ["wrong", ""])
def test_parent_resource_gate_refuses_unannounced_child(marker: str) -> None:
    """EOF or a foreign line cannot authorize a child resource inspection."""
    with subprocess.Popen(  # noqa: S603 - selected Python and fixed sibling marker fixture; no shell.
        [
            sys.executable,
            str(FIXTURES / "parent_gate_child.py"),
            "marker",
            marker,
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdout is not None
        with pytest.raises(RuntimeError, match="readiness differs"):
            await_resource_gate(child.stdout, deadline=time.monotonic() + 2)
        assert child.wait(timeout=2) == 0


@pytest.mark.parametrize("remote", [False, True])
@pytest.mark.parametrize("fault", ["none", "fail"])
def test_selected_parent_leaf_produces_installed_manifest_and_real_driver_outcome(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    remote: bool,
    fault: str,
) -> None:
    """Finite selection reaches a real pytest body without inventing installed proof."""
    leaf = "test_parent_and_stock_gamepad_menu_exit_without_reflection[wayland]"
    identifier = "parent-input/" + leaf
    selection = profile_selection("batocera-v44-v3")
    definition = integration_cases.get_case(identifier)
    monkeypatch.setattr(integration_cases, "CASES", (definition,))
    manifest = manifest_record(selection)
    checks = parent_gate_checks(
        directory=tmp_path,
        required_cases=(leaf,),
        fault=fault,
        manifest=manifest,
    )
    if remote:
        checks.remote = ParentProcessTransport(
            root=tmp_path, fault=fault, manifest=manifest
        )
        checks.native = native_config((identifier,))
    artifacts = Artifacts(tmp_path / "selected-parent", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == ("passed" if fault == "none" else "failed")
        assert result["exit_code"] == (0 if fault == "none" else 1)
        assert result["cleanup_complete"] is True
        rows = result["cases"]
        assert isinstance(rows, list)
        assert [record(row)["name"] for row in rows] == [leaf]
        assert [record(row)["status"] for row in rows] == [
            "passed" if fault == "none" else "failed",
        ]
        candidate = next((artifacts.path / "cases").rglob("candidate.json"))
        assert record(json.loads(candidate.read_bytes()))["nodeid"] == (
            "tests/integration/runtime/test_parent_input.py::" + leaf
        )
        installed = record(
            json.loads(
                (
                    candidate.parent / "stock-evidence/integration-manifest.json"
                ).read_bytes(),
            )
        )
        assert installed["selection"] == {
            "release": "44",
            "cpu_variant": "v3",
            "display_backend": "stock-labwc",
        }
        declared = installed["cases"]
        assert isinstance(declared, list)
        assert [record(row)["id"] for row in declared] == [identifier]
        integration_cases.admit_manifest_case(
            value=installed,
            definition=definition,
            selection=selection,
        )
        inner = record(
            json.loads(
                (artifacts.path / "parent-driver-settlement.json").read_bytes(),
            )
        )
        assert inner["exit_observed"] is True
        assert inner["returncode"] == (0 if fault == "none" else 1)
        assert inner["stdout_eof"] is True
        assert inner["stderr_eof"] is True
        assert inner["settled"] is True
        if remote:
            assert inner["source_role"] == "owned-parent-driver"
            assert inner["payload_received"] is True
            assert inner["selected_cases"] == [leaf]
            outer = record(
                json.loads(
                    (artifacts.path / "parent-transport-settlement.json").read_bytes(),
                )
            )
            assert outer["payload_received"] is True
            assert outer["returncode"] == 0
            assert outer["settled"] is True
            assert (
                artifacts.path / "pytest.stderr"
            ).read_bytes() == b"parent-case-private\x00\xff\n"
            assert (
                artifacts.path / "parent-transport.stderr"
            ).read_bytes() == b"parent-transport-private\x00\xff\n"
    finally:
        artifacts.close()
