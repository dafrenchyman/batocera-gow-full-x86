"""Admit only original bounded and private parent-input evidence."""

import base64
import json
import os
import shutil
import socket
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import (
    read_private_artifact,
    retention_file_pin,
)
from batocera_gow.host.qualification import parent_evidence
from batocera_gow.host.qualification.parent import files as parent_files
from batocera_gow.host.qualification.parent.files import collect_files
from tests.integration.local.qualification.parent_fixtures import (
    BUILD_ID,
    IMAGE,
    completed_parent_gate,
)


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
                parent_evidence.bound_parent_root(artifacts.path, binding)
        else:
            found = parent_evidence.bound_parent_root(artifacts.path, binding)
            assert found == pin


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
        parent_evidence.retained_parent_input(report, image=IMAGE, build_id=BUILD_ID)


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
        parent_evidence.retained_parent_input(report, image=IMAGE, build_id=BUILD_ID)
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
        reduced = parent_evidence.parent_input_evidence(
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
        parent_evidence.retained_parent_input(path, image=IMAGE, build_id=BUILD_ID)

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
        parent_files,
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
