"""Retained parent-input candidate, resource and cleanup evidence."""

import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.qualification.parent.cases import (
    ORIGINAL_PARENT_SUITE,
    parent_case_node,
    retained_parent_case_name,
)
from batocera_gow.host.qualification.parent.contracts import PARENT_PRODUCER_IMAGE
from batocera_gow.host.qualification.parent.resources import validate_resources
from batocera_gow.host.qualification.parent_combined import validate_parent_combined
from batocera_gow.runtime.integration_cases import PARENT_INPUT_CASES

PARENT_HELPER = "/opt/gow-full-x86/native-parent-input/parent-pointer.so"


def parent_test_cases(xml: bytes) -> list[dict[str, object]]:
    """Parse bounded pytest output without accepting skipped or failed cases."""
    try:
        document = ET.fromstring(xml)  # noqa: S314 - local bounded pytest output, no entity resolver.
    except ET.ParseError as error:
        message = "Invalid parent-input pytest evidence"
        raise NativeError(message) from error
    return [
        {
            "name": item.get("name"),
            "status": (
                "failed"
                if item.find("failure") is not None or item.find("error") is not None
                else "skipped"
                if item.find("skipped") is not None
                else "passed"
            ),
        }
        for item in document.iter("testcase")
    ]


def _parent_resource_admitted(
    directory: Path,
    raw: dict[str, object],
    path: Path,
    expected: tuple[str, object, str],
) -> bool:
    """Retain raw proof, then join the expected role, owned name and exact image."""
    role, name, image = expected
    try:
        proof = record(json.loads(read_private_artifact(path)))
        raw[path.relative_to(directory).as_posix()] = proof
        if not isinstance(name, str):
            return False
        validate_resources(proof, role=role, name=name, image=image)
        return role == "driver" or proof.get("gate_released") is True
    except (NativeError, OSError, ValueError, RuntimeError):
        return False


def _parent_driver_evidence(
    directory: Path, raw: dict[str, object], *, image: str, build_id: str
) -> tuple[bool, bool, bool]:
    """Retain optional remote-driver identity, cleanup and effective resources."""
    remote_path = directory / "remote-runner.json"
    if not remote_path.exists():
        return True, True, True
    remote = record(json.loads(read_private_artifact(remote_path)))
    raw["remote-runner.json"] = remote
    runner = record(remote.get("runner"))
    normal = runner.get("image") == image and runner.get("build_id") == build_id
    cleanup = remote.get("cleanup_complete") is True and runner.get("absent") is True
    resources = _parent_resource_admitted(
        directory=directory,
        raw=raw,
        path=directory / "driver-resources.json",
        expected=("driver", runner.get("name"), image),
    )
    return normal, cleanup, resources


def _parent_development_matches(
    proof: dict[str, object],
    *,
    execution_mode: str,
    development_snapshot: str | None,
    development_mounts: tuple[dict[str, str], ...],
) -> bool:
    """Compare retained actual Docker mounts with the admitted immutable snapshot."""
    if execution_mode == "packaged":
        return (
            proof.get("execution_mode", "packaged") == "packaged"
            and proof.get("development_snapshot") is None
            and proof.get("development_mounts", []) == []
            and proof.get("actual_development_mounts", []) == []
        )
    if (
        execution_mode != "development"
        or not development_snapshot
        or not development_mounts
        or any(mount.get("mode") != "ro" for mount in development_mounts)
        or proof.get("execution_mode") != execution_mode
        or proof.get("development_snapshot") != development_snapshot
        or proof.get("development_mounts") != list(development_mounts)
    ):
        return False
    actual = [
        record(value) for value in sequence(proof.get("actual_development_mounts"))
    ]
    expected = sorted(
        (mount["source"], mount["destination"]) for mount in development_mounts
    )
    if any(
        mount.get("Type") != "bind" or mount.get("RW") is not False for mount in actual
    ):
        return False
    return (
        sorted(
            (text(mount.get("Source")), text(mount.get("Destination")))
            for mount in actual
        )
        == expected
    )


def parent_input_evidence(  # noqa: PLR0913, PLR0915 - explicit expected context joins pytest, candidates, mounts and cleanup once.
    directory: Path,
    *,
    image: str,
    build_id: str,
    exit_code: int,
    required_cases: tuple[str, ...] = PARENT_INPUT_CASES,
    execution_mode: str = "packaged",
    development_snapshot: str | None = None,
    development_mounts: tuple[dict[str, str], ...] = (),
) -> dict[str, object]:
    """Reduce actual pytest XML and independently retained candidate/cleanup bytes.

    The returned raw-evidence map is compared again during retained review.
    Missing, skipped, duplicate and unexpected test identities never qualify.
    """
    raw: dict[str, object] = {}
    if execution_mode not in ("packaged", "development"):
        message = "Unknown parent-input execution mode"
        raise NativeError(message)
    if (
        not required_cases
        or len(required_cases) != len(set(required_cases))
        or not set(required_cases).issubset(PARENT_INPUT_CASES)
    ):
        message = "Unknown or duplicate parent-input recipe"
        raise NativeError(message)
    xml = read_private_artifact(directory / "parent-input.xml")
    raw["parent-input.xml"] = xml.decode()
    cases = parent_test_cases(xml)
    names = [row["name"] for row in cases]
    exact = len(names) == len(required_cases) and set(names) == set(required_cases)
    candidates: dict[str, dict[str, object]] = {}
    cleanup = True
    normal = True
    overlay = False
    clean_exit = True
    combined_complete = True
    resources_complete = True

    for path in sorted((directory / "cases").rglob("candidate.json")):
        candidate = record(json.loads(read_private_artifact(path)))
        relative = path.relative_to(directory).as_posix()
        raw[relative] = candidate
        nodeid = candidate.get("nodeid")
        name = retained_parent_case_name(nodeid)
        if name in candidates or name not in required_cases:
            normal = False
        candidates[name] = candidate
        overlay = (
            overlay
            or candidate.get("source_overlay") is True
            or candidate.get("helper_overlay") is True
        )
        normal = normal and (
            candidate.get("schema") == 1
            and nodeid in (parent_case_node(name), ORIGINAL_PARENT_SUITE + "::" + name)
            and candidate.get("image") == image
            and candidate.get("build_id") == build_id
            and candidate.get("source_overlay") is (execution_mode == "development")
            and candidate.get("mode", "packaged") == execution_mode
            and candidate.get("development_snapshot") == development_snapshot
            and candidate.get("helper_overlay") is False
            and candidate.get("helper_path") == PARENT_HELPER
        )
        for kind in ("producer", "consumer"):
            receipt_path = path.with_name(kind + "-cleanup.json")
            receipt = record(json.loads(read_private_artifact(receipt_path)))
            raw[receipt_path.relative_to(directory).as_posix()] = receipt
            cleanup = cleanup and (
                receipt.get("absent") is True and type(receipt.get("returncode")) is int
            )
            clean_exit = clean_exit and receipt.get("returncode") == 0
            resource_ok = _parent_resource_admitted(
                directory=directory,
                raw=raw,
                path=path.with_name(kind + "-resources.json"),
                expected=(
                    kind,
                    receipt.get("name"),
                    PARENT_PRODUCER_IMAGE if kind == "producer" else image,
                ),
            )
            if kind == "consumer":
                resource = record(
                    raw.get(
                        path.with_name(kind + "-resources.json")
                        .relative_to(directory)
                        .as_posix()
                    )
                )
                resource_ok = resource_ok and _parent_development_matches(
                    resource,
                    execution_mode=execution_mode,
                    development_snapshot=development_snapshot,
                    development_mounts=development_mounts,
                )
            resources_complete = resource_ok and resources_complete
        outcome = path.with_name("outcome.json")
        raw[outcome.relative_to(directory).as_posix()] = record(
            json.loads(read_private_artifact(outcome))
        )
        for evidence_path in sorted(path.parent.rglob("*.json")):
            raw[evidence_path.relative_to(directory).as_posix()] = record(
                json.loads(read_private_artifact(evidence_path))
            )
        if name.startswith("test_parent_and_stock_gamepad_"):
            try:
                validate_parent_combined(path.parent)
            except (NativeError, OSError, ValueError):
                combined_complete = False
            held = path.parent / "held-source"
            held_cleanup = record(
                json.loads(read_private_artifact(held / "consumer-cleanup.json"))
            )
            resource_ok = _parent_resource_admitted(
                directory=directory,
                raw=raw,
                path=held / "consumer-resources.json",
                expected=("consumer", held_cleanup.get("name"), image),
            )
            resource = record(
                raw.get(
                    (held / "consumer-resources.json").relative_to(directory).as_posix()
                )
            )
            resource_ok = resource_ok and _parent_development_matches(
                resource,
                execution_mode=execution_mode,
                development_snapshot=development_snapshot,
                development_mounts=development_mounts,
            )
            resources_complete = resource_ok and resources_complete
    complete = set(candidates) == set(required_cases)
    driver_normal, driver_cleanup, driver_resources = _parent_driver_evidence(
        directory=directory, raw=raw, image=image, build_id=build_id
    )
    normal = normal and complete and driver_normal
    cleanup = cleanup and complete and driver_cleanup
    resources_complete = driver_resources and resources_complete
    passed = (
        exit_code == 0
        and exact
        and normal
        and cleanup
        and clean_exit
        and combined_complete
        and resources_complete
        and all(row["status"] == "passed" for row in cases)
    )
    return {
        "schema": 1,
        "status": "passed" if passed else "failed",
        "image": image,
        "build_id": build_id,
        "normal_candidate": normal and execution_mode == "packaged",
        "mode": execution_mode,
        "development_snapshot": development_snapshot,
        "experimental_overlay": overlay,
        "exit_code": exit_code,
        "cases": cases,
        "evidence_complete": (
            exact and complete and combined_complete and resources_complete
        ),
        "resource_admission_complete": resources_complete,
        "cleanup_complete": cleanup,
        "raw_evidence": raw,
    }


def bound_parent_root(
    directory: Path, binding: Mapping[str, object]
) -> dict[str, object]:
    """Return the original remote parent root from its bound cleanup report."""
    name = "parent-input-report.json"
    if binding.get("path") != name or not isinstance(binding.get("pin"), dict):
        message = "Original parent root report binding required"
        raise NativeError(message)
    report = record(
        json.loads(read_private_artifact(directory / name, pin=record(binding["pin"])))
    )
    raw = record(report.get("raw_evidence"))
    remote_name = "remote-runner.json"
    remote = record(raw.get(remote_name))
    if remote != record(json.loads(read_private_artifact(directory / remote_name))):
        message = "Original parent root runner receipt differs"
        raise NativeError(message)
    launch = record(
        json.loads(read_private_artifact(directory / "parent-input-launch.json"))
    )
    runner = record(remote.get("runner"))
    pin = record(runner.get("root_pin"))
    owner = text(launch.get("owner"))
    cases = sequence(report.get("cases"))
    if (
        report.get("cleanup_complete") is not True
        or remote.get("cleanup_complete") is not True
        or remote.get("retained_remote_root") is not None
        or runner.get("absent") is not True
        or re.fullmatch(r"[a-f0-9]{32}", owner) is None
        or runner.get("name") != "gow-parent-pytest-" + owner
        or runner.get("name") != launch.get("runner_name")
        or re.fullmatch(r"sha256:[a-f0-9]{64}", text(report.get("image"))) is None
        or not text(report.get("build_id"))
        or any(
            runner.get(key) != report.get(key)
            or pin.get(key) != report.get(key)
            or launch.get(key) != report.get(key)
            for key in ("image", "build_id")
        )
        or pin.get("owner") != owner
        or launch.get("remote_root_prefix") != "/tmp/gp-"  # noqa: S108 - fixed producer prefix.
        or re.fullmatch(r"/tmp/gp-[A-Za-z0-9_-]+", text(pin.get("root"))) is None  # noqa: S108 - fixed original producer namespace.
        or pin.get("schema") != 1
        or not cases
        or pin.get("required_cases") != len(cases)
        or re.fullmatch(r"[a-f0-9]{64}", text(pin.get("token"))) is None
        or any(
            type(pin.get(key)) is not int
            for key in ("device", "inode", "uid", "creator_pid")
        )
        or not text(pin.get("creator_start"))
        or not text(pin.get("boot_id"))
    ):
        message = "Original parent root capability differs from its bound launch"
        raise NativeError(message)
    return pin


def retained_parent_input(
    path: Path, *, image: str, build_id: str
) -> dict[str, object]:
    """Recompute a normal parent-input report from its retained private artifacts."""
    retained = record(json.loads(read_private_artifact(path)))
    code = retained.get("exit_code")
    if type(code) is not int or not isinstance(code, int):
        message = "Original parent-input process outcome missing"
        raise NativeError(message)
    observed = parent_input_evidence(
        path.parent, image=image, build_id=build_id, exit_code=code
    )
    if observed != retained:
        message = "Original parent-input evidence changed"
        raise NativeError(message)
    return {key: value for key, value in observed.items() if key != "raw_evidence"}
