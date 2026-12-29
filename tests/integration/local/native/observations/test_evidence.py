"""Observe original resource evidence."""

import base64
import json
import os
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.common.records import NativeError
from batocera_gow.host.remote_payload.json_data import record, sequence
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.observations.evidence import (
    collect_evidence,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import (
    Operations,
)
from batocera_gow.runtime.resources import publish_bytes
from tests.integration.local.native.observations.protocol_fixtures import (
    ProcessTranscript,
)


def test_native_collect_keeps_valid_completed_evidence_when_a_sibling_is_unsafe(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
) -> None:
    """An unsafe file is unavailable, not an excuse to drop other completed evidence."""
    request, home, boundary = native_run
    evidence = home / ".native-evidence"
    owner = evidence.stat()
    startup = evidence / "startup.json"
    startup.write_bytes(b'{"status":"ready"}')
    startup.chmod(0o600)
    os.chown(startup, owner.st_uid, owner.st_gid)
    report = evidence / "frontend-probe.json"
    report.write_bytes(b"unsafe-public-evidence")
    report.chmod(0o644)
    request.update(
        action="collect",
        files=["startup.json", "frontend-probe.json", "frontend-ready.png"],
    )
    result = target.Operations(request).dispatch()
    assert result["files"] == {"startup.json": "eyJzdGF0dXMiOiJyZWFkeSJ9"}
    assert result["unavailable"] == ["frontend-probe.json"]
    failures = sequence(result["collection_failures"])
    assert len(failures) == 1
    failure = record(failures[0])
    assert failure["operation"] == "read-selected-artifact"
    assert failure["name"] == "frontend-probe.json"
    assert failure["class"] == "NativeError"
    assert failure["errno"] is None
    assert isinstance(failure["message"], str)
    assert failure["message"]
    request["files"] = ["../.native-owner"]
    with pytest.raises(native_records.NativeError, match="selected evidence name"):
        target.Operations(request).dispatch()
    assert startup.read_bytes() == b'{"status":"ready"}'
    assert boundary.calls == []


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize(
    ("canonical_id", "legacy_name"),
    [
        ("duckstation/opengl", "psx-duckstation"),
        ("duckstation/vulkan", "psx-duckstation-vulkan"),
    ],
)
def test_native_collect_transfers_original_duckstation_actor_and_boundary(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    release: str,
    canonical_id: str,
    legacy_name: str,
) -> None:
    """Both renderer routes keep private receipt bytes before final publication."""
    request, original_home, boundary = native_run
    case_id = "local-contract-001-" + legacy_name
    request.update(action="allocate", case_id=case_id, canonical_id=canonical_id)
    if release == "44":
        request.update(release=release, cpu_variant="v3", display_backend="stock-labwc")
    request["pin"] = target.Operations(request).dispatch()["pin"]
    evidence = original_home.with_name(case_id) / ".native-evidence"
    owner = evidence.stat()
    actor_name = "duckstation-provider-actor.json"
    originals = {
        actor_name: b'{ "pid": 42, "start": 127 }\n',
        "emulator-before-chord.json": b'{ "phase": "before-chord" }\n',
        "source-log-containment.json": b'{ "status": "contained" }\n',
        "duckstation-source-log-private.json": b'{ "bounded": true }\n',
    }
    for name, payload in originals.items():
        artifact = evidence / name
        artifact.write_bytes(payload)
        artifact.chmod(0o600)
        os.chown(artifact, owner.st_uid, owner.st_gid)
    request.update(action="collect", files=[*originals, "emulator-probe.json"])
    expected = {
        name: base64.b64encode(payload).decode("ascii")
        for name, payload in originals.items()
    }
    assert target.Operations(request).dispatch() == {
        "files": expected,
        "unavailable": [],
        "collection_failures": [],
    }

    actor = evidence / actor_name
    actor.chmod(0o644)
    refused = target.Operations(request).dispatch()
    expected.pop(actor_name)
    assert refused["files"] == expected
    assert refused["unavailable"] == [actor_name]
    assert record(sequence(refused["collection_failures"])[0])["operation"] == (
        "read-selected-artifact"
    )
    actor.chmod(0o600)
    with actor.open("r+b") as stream:
        stream.truncate(65537)
    oversized = target.Operations(request).dispatch()
    assert oversized["files"] == expected
    assert oversized["unavailable"] == [actor_name]

    request["files"] = [actor_name]
    other_renderer = (
        "duckstation/vulkan"
        if canonical_id == "duckstation/opengl"
        else "duckstation/opengl"
    )
    for rejected in (
        {**request, "canonical_id": "frontend/full"},
        {**request, "canonical_id": other_renderer},
        {**request, "release": "unknown"},
    ):
        with pytest.raises(native_records.NativeError, match="case or release"):
            target.Operations(rejected).dispatch()
    request["files"] = ["duckstation-provider.json"]
    with pytest.raises(
        native_records.NativeError, match="Invalid selected evidence name"
    ):
        target.Operations(request).dispatch()
    assert boundary.calls == []


@pytest.mark.parametrize("release", ["43.1", "44"])
def test_native_collect_transfers_only_canary_private_winebus_receipts(
    native_run: tuple[dict[str, object], Path, ProcessTranscript], release: str
) -> None:
    """Transfer existing original bytes for the declared positive case only."""
    request, original_home, boundary = native_run
    case_id = "local-contract-001-xbox360-xenia-canary"
    request.update(action="allocate", case_id=case_id, canonical_id="xenia/canary")
    if release == "44":
        request.update(release=release, cpu_variant="v3", display_backend="stock-labwc")
    request["pin"] = target.Operations(request).dispatch()["pin"]
    evidence = original_home.with_name(case_id) / ".native-evidence"
    owner = evidence.stat()
    originals = {
        f"winebus-{phase}-private.json": json.dumps({"phase": phase}).encode() + b"\n"
        for phase in ("fresh-warm", "cold-warm", "settled-cold")
    }
    for name, payload in originals.items():
        artifact = evidence / name
        artifact.write_bytes(payload)
        artifact.chmod(0o600)
        os.chown(artifact, owner.st_uid, owner.st_gid)
    request.update(action="collect", files=list(originals))
    result = target.Operations(request).dispatch()
    expected = {
        name: base64.b64encode(data).decode() for name, data in originals.items()
    }
    assert result["files"] == expected
    assert result["unavailable"] == []
    assert result["collection_failures"] == []

    name = "winebus-settled-cold-private.json"
    (evidence / name).chmod(0o644)
    result = target.Operations(request).dispatch()
    expected.pop(name)
    assert result["files"] == expected
    assert result["unavailable"] == [name]
    for change in (
        {"canonical_id": "frontend/full"},
        {"canonical_id": "xenia/canary/refusal/withhold-readiness"},
        {"release": "unknown"},
    ):
        with pytest.raises(native_records.NativeError, match="case or release"):
            target.Operations({**request, **change}).dispatch()
    request["files"] = ["winebus-fresh-warm-00-private.json"]
    with pytest.raises(
        native_records.NativeError, match="Invalid selected evidence name"
    ):
        target.Operations(request).dispatch()
    assert boundary.calls == []


def test_owned_native_menu_evidence_is_collectable_without_broadening_file_access(
    tmp_path: Path,
) -> None:
    """Real pinned private files cross the helper; arbitrary names still refuse."""
    state = OwnedState(tmp_path, "f" * 32, "token", os.getuid(), os.getgid())
    pin = state.allocate()
    names = [
        "retroarch-wayland.png",
        "retroarch-wayland.log",
        "retroarch-x11.png",
        "retroarch-x11.log",
        "mrboom-launcher-private.json",
        "xenia-failure-log-private.json",
        "xenia-failure-setup-leaf-private.json",
    ]
    for name in names:
        publish_bytes(state.path / ".native-evidence" / name, name.encode())
    operation = Operations(
        {
            "timeout": 2,
            "files": names,
            "wolf_container": "unused-filesystem-only",
            "api_socket": str(tmp_path / "unused.sock"),
        }
    )

    result = collect_evidence(context=operation, state=state, pin=pin)

    files = result["files"]
    assert isinstance(files, dict)
    assert {name: base64.b64decode(value) for name, value in files.items()} == {
        name: name.encode() for name in names
    }
    operation.request["files"] = ["../foreign"]
    with pytest.raises(NativeError, match="Invalid selected evidence"):
        collect_evidence(context=operation, state=state, pin=pin)
    state.remove(pin)
    assert not state.path.exists()
