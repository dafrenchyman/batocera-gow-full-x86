"""Controlled filesystem and kernel-mount contracts for development staging."""

import base64
import io
import json
import os
import shutil
import stat
import tarfile
import uuid
from collections.abc import Sequence
from dataclasses import replace
from functools import partial
from itertools import cycle
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from batocera_gow.host import native_preparation, native_remote, output_references
from batocera_gow.host.development_image import inspect_image_runtime
from batocera_gow.host.development_remote import SnapshotUpload, admit_snapshot_mounts
from batocera_gow.host.development_snapshot import (
    DevelopmentSnapshot,
    admit_image_runtime,
    validate_development_mounts,
)
from batocera_gow.host.integration_recovery import reconcile_run
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_delivery import local_evidence_admission
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import (
    NativeError,
    Operations,
    OwnedState,
    identity,
    image_identity,
    retention_target_identity,
)
from batocera_gow.host.native_request import Exchange
from batocera_gow.host.parent_input_remote import (
    parent_development_arguments,
    validate_parent_development,
)
from batocera_gow.host.runtime_inputs import (
    required_compiled_artifacts,
    required_compiled_inputs,
    stage_project_inputs,
)
from batocera_gow.runtime.development import validate_execution_mode
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.test_native_integration import config
from tests.integration.local.test_native_retention_observer import DockerObservation
from tests.integration.local.test_output_references import (
    container as reference_container,
)
from tests.integration.local.test_output_references import (
    scanner as reference_scanner,
)
from tests.integration.local.test_output_references import (
    synthetic_proc,
)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """Independent source tree, never a worker's partially written module."""
    root = tmp_path / "source"
    for name, text in {
        "src/batocera_gow/__init__.py": "",
        "src/batocera_gow/runtime/__init__.py": "",
        "src/batocera_gow/runtime/scenario.py": "CHANGED = True\n",
        "src/batocera_gow/runtime/__pycache__/ignored.pyc": "private bytecode",
        "src/batocera_gow/host/private.py": "private host source",
        "build-assets/runtime/entrypoint.sh": "#!/bin/sh\n",
        "build-assets/runtime/emulator-wrappers/game": "#!/bin/sh\n",
        "build-assets/runtime/parent-input/receiver.c": "receiver source\n",
        "build-assets/runtime/parent-input/build.sh": "receiver build\n",
        "build-assets/bridge.nix": "dependency declaration\n",
        "build-assets/builder.Dockerfile": "compiler declaration\n",
        "build-assets/runtime/.env.local": "PRIVATE=secret\n",
        "build-assets/runtime/old-image.tar": "archive not runtime\n",
        "tests/assets/input/.env": "PRIVATE=secret\n",
        "tests/assets/input/controller.json": "{}\n",
        "LICENSE": "legal notice\n",
        ".env": "PRIVATE=secret\n",
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def installed(source: Path, tmp_path: Path) -> Path:
    """Controlled image view with independent seed and dependency receipts."""
    root = tmp_path / "image"
    selection = profile_selection("batocera-v43.1-generic")
    stage_project_inputs(root=source, destination=root, selection=selection)
    (root / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    (root / "bridge.env").write_text(
        "export TOOL=/nix/store/selected/tool\n", encoding="utf-8"
    )
    (root / "seed-presence.json").write_text(
        '{"regular":true,"size":1234}', encoding="utf-8"
    )
    (root / "dependency-interface.json").write_text(
        json.dumps(
            {
                "selection": selection.record(),
                "bridge_env": "export TOOL=/nix/store/selected/tool\n",
            }
        ),
        encoding="utf-8",
    )
    captured = root / ".source-inputs/build-assets/bridge.nix"
    captured.parent.mkdir(parents=True)
    captured.write_bytes((source / "build-assets/bridge.nix").read_bytes())
    return root


def snapshot(source: Path, installed: Path, parent: Path) -> DevelopmentSnapshot:
    """Freeze independent fixture source after exact image-interface admission."""
    selection = profile_selection("batocera-v43.1-generic")
    compatibility = admit_image_runtime(
        root=source, installed=installed, selection=selection, cases=("mrboom/x11",)
    )
    return DevelopmentSnapshot.create(
        root=source,
        parent=parent,
        selection=selection,
        image="sha256:" + "a" * 64,
        build_id="b" * 32,
        compatibility=compatibility,
    )


def test_snapshot_is_fresh_frozen_complete_and_preserves_mixed_image_assets(
    source: Path, installed: Path, tmp_path: Path
) -> None:
    """Freeze fresh code without shadowing protected stock assets."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    first = snapshot(source, installed, parent)
    (source / "src/batocera_gow/runtime/scenario.py").write_text(
        "CHANGED = False\n", encoding="utf-8"
    )
    second = snapshot(source, installed, parent)
    assert first.path != second.path
    assert first.path.stat().st_mode & 0o777 == 0o700
    assert (first.path / "runtime/batocera_gow/runtime/scenario.py").read_text(
        encoding="utf-8"
    ) == "CHANGED = True\n"
    assert (
        first.path / "runtime/batocera_gow/runtime/scenario.py"
    ).stat().st_mode & 0o222 == 0
    destinations = {mount["destination"] for mount in first.mounts()}
    assert "/opt/gow-full-x86/batocera_gow" in destinations
    assert "/opt/gow-full-x86/entrypoint.sh" in destinations
    assert not (first.path / "runtime/.env.local").exists()
    assert not (first.path / "runtime/old-image.tar").exists()
    assert "/opt/gow-full-x86" not in destinations
    for name in (
        "stock-share.tar",
        "bridge.env",
        "image-selection.json",
        "parent-input",
        "native-parent-input",
        "windows-support",
    ):
        assert "/opt/gow-full-x86/" + name not in destinations
    assert not (first.path / "runtime/.env").exists()
    assert not (first.path / "runtime/batocera_gow/host").exists()
    assert not list(first.path.rglob("*.pyc"))
    first.retire(consumers=[], visibility_complete=True)
    second.retire(consumers=[], visibility_complete=True)


@pytest.mark.parametrize(
    "damage", ["dependency", "layout", "selection", "seed", "bridge"]
)
def test_unknown_or_changed_image_interface_refuses_before_stage(
    source: Path, installed: Path, damage: str
) -> None:
    """Refuse each changed or unknown image compatibility input."""
    if damage == "dependency":
        (source / "build-assets/bridge.nix").write_text(
            "changed dependency\n", encoding="utf-8"
        )
    elif damage == "layout":
        (installed / "runtime-inputs.json").unlink()
    elif damage == "selection":
        (installed / "image-selection.json").write_text(
            json.dumps(profile_selection("batocera-v44-v3").record()), encoding="utf-8"
        )
    elif damage == "seed":
        (installed / "seed-presence.json").write_text(
            '{"regular":false,"size":0}', encoding="utf-8"
        )
    else:
        (installed / "bridge.env").write_text("unknown", encoding="utf-8")
    with pytest.raises((ValueError, FileNotFoundError)):
        admit_image_runtime(
            root=source,
            installed=installed,
            selection=profile_selection("batocera-v43.1-generic"),
            cases=("mrboom/x11",),
        )


def test_symlink_source_refuses_without_reading_outside_payload(
    source: Path, tmp_path: Path
) -> None:
    """Refuse source symlinks without reading the external target."""
    outside = tmp_path / "secret"
    outside.write_text("secret", encoding="utf-8")
    (source / "src/batocera_gow/runtime/escape.py").symlink_to(outside)
    with pytest.raises(ValueError, match="links"):
        stage_project_inputs(
            root=source,
            destination=tmp_path / "stage",
            selection=profile_selection("batocera-v43.1-generic"),
        )


def test_stopped_bind_consumer_and_unknown_visibility_protect_snapshot(
    source: Path, installed: Path, tmp_path: Path
) -> None:
    """Keep frozen source while bind consumers or visibility are unresolved."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    owned = snapshot(source, installed, parent)
    with pytest.raises(ValueError, match="visibility"):
        owned.retire(consumers=[], visibility_complete=False)
    with pytest.raises(ValueError, match="stopped"):
        owned.retire(
            consumers=[
                {
                    "State": {"Running": False},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(owned.path / "runtime/batocera_gow"),
                        }
                    ],
                }
            ],
            visibility_complete=True,
        )
    assert owned.path.is_dir()
    owned.retire(consumers=[], visibility_complete=True)
    assert not owned.path.exists()


def test_effective_mounts_refuse_packaged_writable_mixed_and_extra_shadows() -> None:
    """Reject packaged, writable, mixed and extra effective code mounts."""
    expected = [
        {
            "source": "/owned/one/runtime/batocera_gow",
            "destination": "/opt/gow-full-x86/batocera_gow",
            "mode": "ro",
        }
    ]
    mount: dict[str, object] = {
        "Source": "/owned/one/runtime/batocera_gow",
        "Destination": "/opt/gow-full-x86/batocera_gow",
        "Type": "bind",
        "RW": False,
    }
    validate_development_mounts(mounts=[mount], expected=expected, mode="development")
    for mode, actual in (
        ("packaged", [mount]),
        ("development", [{**mount, "RW": True}]),
        ("development", [{**mount, "Source": "/owned/two/runtime/batocera_gow"}]),
        ("development", [mount, {**mount, "Destination": "/opt"}]),
    ):
        with pytest.raises(ValueError, match="mount"):
            validate_development_mounts(
                mounts=actual,
                expected=expected if mode == "development" else [],
                mode=mode,
            )


def test_installed_guard_rejects_real_code_shadow_regardless_of_mode_label(
    tmp_path: Path,
) -> None:
    """Check actual code mounts rather than trusting the mode label."""
    mounts = tmp_path / "mountinfo"
    mounts.write_text(
        "1 0 0:1 / / rw - overlay overlay rw\n"
        "2 1 0:2 /source /opt/gow-full-x86/batocera_gow ro"
        " - ext4 /dev/disk ro\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Packaged mode"):
        validate_execution_mode(
            environment={"GOW_INTEGRATION_MODE": "packaged"}, mountinfo=mounts
        )
    mounts.write_text("1 0 0:1 / / rw - overlay overlay rw\n", encoding="utf-8")
    assert validate_execution_mode(environment={}, mountinfo=mounts) == {
        "mode": "packaged",
        "development_mounts": False,
    }


def test_structured_upload_freezes_before_use_and_protects_stopped_consumer(
    tmp_path: Path,
) -> None:
    """Require complete freezing and retain source used by a stopped consumer."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    identifier = "c" * 32
    upload = SnapshotUpload(home, identifier)
    allocated = upload.begin()
    marker = json.dumps({"snapshot": identifier, "mode": "development"}).encode()
    upload.put(
        [
            {
                "name": ".development-snapshot.json",
                "content": base64.b64encode(marker).decode(),
            },
            {
                "name": "batocera_gow/runtime/scenario.py",
                "content": base64.b64encode(b"changed scenario").decode(),
            },
        ]
    )
    with pytest.raises(ValueError, match="incomplete"):
        upload.freeze([".development-snapshot.json"])
    frozen = upload.freeze(
        [".development-snapshot.json", "batocera_gow/runtime/scenario.py"]
    )
    assert frozen["frozen"] is True
    assert Path(str(allocated["path"])).stat().st_mode & 0o222 == 0
    with pytest.raises(ValueError, match="frozen"):
        upload.put([])
    with pytest.raises(ValueError, match="references"):
        upload.retire(
            [
                {
                    "State": {"Running": False},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(allocated["path"]) + "/batocera_gow",
                        }
                    ],
                }
            ]
        )
    assert upload.retire([])["non_use_verified"] is True


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "one/../../escape", "one//two"]
)
def test_structured_upload_refuses_escape_paths(tmp_path: Path, name: str) -> None:
    """Reject noncanonical paths before writing upload bytes."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, "d" * 32)
    upload.begin()
    with pytest.raises(ValueError, match="path"):
        upload.put([{"name": name, "content": base64.b64encode(b"payload").decode()}])
    assert not (tmp_path / "escape").exists()
    upload.retire([])


@pytest.fixture
def native_installed(source: Path, installed: Path, tmp_path: Path) -> Path:
    """Package an independent native input footprint and compatible support view."""
    native = source / "build-assets/native-parent-input"
    (native / "include").mkdir(parents=True)
    for name, content in {
        "include/pointer.h": "original ABI declaration\n",
        "parent-pointer.c": "original implementation\n",
        "build.sh": "original compiler command\n",
    }.items():
        (native / name).write_text(content, encoding="utf-8")
    selection = profile_selection("batocera-v44-v3")
    image = tmp_path / "native-image"
    stage_project_inputs(root=source, destination=image, selection=selection)
    (image / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    for name in ("bridge.env", "seed-presence.json"):
        shutil.copyfile(installed / name, image / name)
    (image / "dependency-interface.json").write_text(
        json.dumps(
            {
                "selection": selection.record(),
                "bridge_env": "export TOOL=/nix/store/selected/tool\n",
            }
        ),
        encoding="utf-8",
    )
    captured = image / ".source-inputs/build-assets/bridge.nix"
    captured.parent.mkdir(parents=True)
    shutil.copyfile(source / "build-assets/bridge.nix", captured)
    (image / "native-parent-input/parent-pointer.so").write_bytes(
        b"\x7fELF\x02\x01" + b"\0" * 12 + b"\x3e\0"
    )
    (image / "native-parent-input/build-info.txt").write_text(
        "fixture", encoding="utf-8"
    )
    for name in ("startup.py", "runtime.py"):
        (image / name).write_text("fixture image entry point\n", encoding="utf-8")
    return image


@pytest.mark.parametrize("damage", ["changed", "missing", "added"])
def test_compiled_inputs_refuse_image_source_mismatches(
    source: Path, native_installed: Path, damage: str
) -> None:
    """Require equal native compiler inputs, not only equal retained bytes."""
    admit = partial(
        admit_image_runtime,
        root=source,
        installed=native_installed,
        selection=profile_selection("batocera-v44-v3"),
        cases=("mrboom/x11",),
    )
    compared = admit()["compared_inputs"]
    assert isinstance(compared, list)
    assert "native-parent-input/include/pointer.h" in compared
    header = source / "build-assets/native-parent-input/include/pointer.h"
    if damage == "changed":
        header.write_text("changed ABI declaration\n", encoding="utf-8")
    elif damage == "missing":
        header.unlink()
    else:
        header.with_name("new.h").write_text("added header\n", encoding="utf-8")
    with pytest.raises(ValueError, match="explicit compatible artifact"):
        admit()


def test_parent_attribution_rejects_mixed_mounts() -> None:
    """Keep parent development attribution bound to actual readonly mounts."""
    mount = {
        "source": "/etc/wolf/test-runs/owned/.native-control/development-"
        + "e" * 32
        + "/runtime/batocera_gow",
        "destination": "/opt/gow-full-x86/batocera_gow",
        "mode": "ro",
    }
    environment = {
        "GOW_PARENT_INPUT_MODE": "development",
        "GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT": "e" * 32,
        "GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS": json.dumps([mount]),
    }
    arguments = parent_development_arguments(environment)
    assert "GOW_INTEGRATION_MODE=development" in arguments
    assert "GOW_DEVELOPMENT_SNAPSHOT=" + "e" * 32 in arguments
    actual = {
        "Type": "bind",
        "Source": mount["source"],
        "Destination": mount["destination"],
        "RW": False,
    }
    validate_parent_development({"Mounts": [actual]}, environment)
    with pytest.raises(ValueError, match="code mounts"):
        validate_parent_development({"Mounts": [{**actual, "RW": True}]}, environment)
    with pytest.raises(ValueError, match="code mounts"):
        validate_parent_development({"Mounts": [actual]}, {})
    with pytest.raises(ValueError, match="Packaged"):
        parent_development_arguments(
            {**environment, "GOW_PARENT_INPUT_MODE": "packaged"}
        )


def test_frozen_server_upload_admits_only_its_complete_generated_mount_set(
    source: Path,
    installed: Path,
    tmp_path: Path,
) -> None:
    """Admit exactly the complete generated mount set after freezing."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    owned = snapshot(source, installed, parent)
    host_root = tmp_path / "target"
    home = host_root / "test-runs/case"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, owned.identifier)
    allocated = upload.begin()
    names: list[str] = []
    for path in sorted((owned.path / "runtime").rglob("*")):
        if path.is_file():
            name = path.relative_to(owned.path / "runtime").as_posix()
            upload.put(
                [
                    {
                        "name": name,
                        "content": base64.b64encode(path.read_bytes()).decode(),
                        "executable": bool(path.stat().st_mode & 0o111),
                    }
                ]
            )
            names.append(name)
    mounts = owned.mounts(str(allocated["path"]))
    with pytest.raises(ValueError, match="not frozen"):
        admit_snapshot_mounts(
            host_root=host_root,
            mode="development",
            identifier=owned.identifier,
            mounts=mounts,
        )
    upload.freeze(names)
    assert (
        admit_snapshot_mounts(
            host_root=host_root,
            mode="development",
            identifier=owned.identifier,
            mounts=mounts,
        )
        == mounts
    )
    with pytest.raises(ValueError, match="complete frozen snapshot"):
        admit_snapshot_mounts(
            host_root=host_root,
            mode="development",
            identifier=owned.identifier,
            mounts=mounts[:-1],
        )
    with pytest.raises(ValueError, match="Packaged"):
        admit_snapshot_mounts(
            host_root=host_root,
            mode="packaged",
            identifier=owned.identifier,
            mounts=mounts,
        )
    upload.retire([])
    owned.retire(consumers=[], visibility_complete=True)


def test_bind_alias_and_unavailable_sources_protect_snapshot(
    source: Path, installed: Path, tmp_path: Path
) -> None:
    """Retain source for aliases and unresolved bind-source paths."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    owned = snapshot(source, installed, parent)
    alias = tmp_path / "alias"
    alias.symlink_to(owned.path / "runtime/batocera_gow", target_is_directory=True)
    with pytest.raises(ValueError, match="stopped"):
        owned.retire(
            consumers=[{"Mounts": [{"Type": "bind", "Source": str(alias)}]}],
            visibility_complete=True,
        )
    alias.unlink()
    with pytest.raises(FileNotFoundError):
        owned.retire(
            consumers=[{"Mounts": [{"Type": "bind", "Source": str(alias)}]}],
            visibility_complete=True,
        )
    assert owned.path.exists()
    owned.retire(consumers=[], visibility_complete=True)


@pytest.mark.parametrize(
    "condition",
    [
        "unrelated-missing",
        "live-alias",
        "deleted-alias",
        "incomplete",
        "late-consumer",
    ],
)
def test_uploaded_snapshot_full_observer_preserves_uncertain_and_late_consumers(
    tmp_path: Path,
    condition: str,
) -> None:
    """Full kernel/Docker visibility distinguishes absence from lost aliases."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, "e" * 32)
    upload.begin()
    marker = json.dumps({"snapshot": "e" * 32, "mode": "development"}).encode()
    upload.put(
        [
            {
                "name": ".development-snapshot.json",
                "content": base64.b64encode(marker).decode(),
            },
            {
                "name": "source.py",
                "content": base64.b64encode(b"owned source\n").decode(),
            },
        ]
    )
    upload.freeze([".development-snapshot.json", "source.py"])
    proc, system = synthetic_proc(tmp_path)
    source = tmp_path / "unrelated" / "absent"
    alias = tmp_path / "alias"
    if condition in ("live-alias", "deleted-alias"):
        alias.symlink_to(upload.path / "runtime", target_is_directory=True)
        source = alias
        if condition == "deleted-alias":
            alias.unlink()
            (proc / "123/fd/4").symlink_to(upload.path / "runtime")
    elif condition == "incomplete":
        (proc / "123/maps").unlink()
    containers = [
        reference_container(
            mounts=[{"Type": "bind", "Source": str(source)}],
            binds=[str(source) + ":/source:ro"],
        )
    ]
    observer = reference_scanner(tmp_path, proc, system, containers)

    def check_nonuse() -> None:
        if observer.protected([upload.path]):
            message = "Snapshot consumer or incomplete visibility"
            raise ValueError(message)
        if condition == "late-consumer":
            (proc / "123/fd/4").symlink_to(upload.path / "runtime")

    if condition == "unrelated-missing":
        assert upload.retire(containers, check_nonuse=check_nonuse)["removed"] is True
        assert not upload.path.exists()
    else:
        with pytest.raises(ValueError, match="consumer or incomplete"):
            upload.retire(containers, check_nonuse=check_nonuse)
        assert (upload.path / "runtime/source.py").read_bytes() == b"owned source\n"


def test_failed_actual_batch_write_cannot_be_reused_or_frozen(tmp_path: Path) -> None:
    """A partial upload cannot be reused or frozen after a write failure."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, "f" * 32)
    allocated = upload.begin()
    runtime = Path(str(allocated["path"]))
    (runtime / "blocked.py").mkdir()
    with pytest.raises(FileExistsError):
        upload.put(
            [
                {
                    "name": "first.py",
                    "content": base64.b64encode(b"first bounded bytes").decode(),
                },
                {
                    "name": "blocked.py",
                    "content": base64.b64encode(b"second bounded bytes").decode(),
                },
            ]
        )
    assert (runtime / "first.py").read_bytes() == b"first bounded bytes"
    with pytest.raises(ValueError, match="unsettled"):
        upload.put([])
    with pytest.raises(ValueError, match="unsettled"):
        upload.freeze([])
    assert upload.retire([])["non_use_verified"] is True


def test_x11_parent_does_not_require_wayland_receiver(source: Path) -> None:
    """Keep X11 compiled inputs independent of the Wayland receiver."""
    native = source / "build-assets/native-parent-input"
    native.mkdir()
    (native / "parent-pointer.c").write_text("pointer source", encoding="utf-8")
    (native / "build.sh").write_text("pointer build", encoding="utf-8")
    selection = profile_selection("batocera-v44-v3")
    x11 = ("parent-input/test_parent_pointer_button_and_scroll_once[x11]",)
    wayland = ("parent-input/test_parent_pointer_button_and_scroll_once[wayland]",)
    x11_inputs = required_compiled_inputs(root=source, selection=selection, cases=x11)
    wayland_inputs = required_compiled_inputs(
        root=source, selection=selection, cases=wayland
    )
    assert all(entry.destination.parts[0] != "parent-input" for entry in x11_inputs)
    assert {
        entry.destination.as_posix()
        for entry in wayland_inputs
        if entry.destination.parts[0] == "parent-input"
    } == {
        "parent-input/receiver.c",
        "parent-input/build.sh",
        "parent-input/PROJECT-LICENSE",
    }
    assert "parent-input/native-receiver" not in required_compiled_artifacts(
        selection, x11
    )
    assert "parent-input/native-receiver" in required_compiled_artifacts(
        selection, wayland
    )


def test_inspection_original_failure_survives_failed_nonforce_removal(
    source: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve the original inspection failure alongside removal diagnostics."""

    def docker_exchange(
        command: Sequence[str],
        payload: bytes,
        *,
        timeout: float,
        max_response_bytes: int,
    ) -> Exchange:
        assert payload == b""
        assert timeout > 0
        assert max_response_bytes > 0
        operation = command[1]
        if operation == "create":
            assert command[2:4] == ["--pull", "never"]
            return Exchange(
                stdout=("a" * 64 + "\n").encode(), stderr=b"", facts={"returncode": 0}
            )
        if operation == "start":
            return Exchange(
                stdout=b"Python 0.0.0\n", stderr=b"", facts={"returncode": 0}
            )
        assert operation == "rm"
        return Exchange(
            stdout=b"", stderr=b"original removal refusal", facts={"returncode": 1}
        )

    monkeypatch.setattr("batocera_gow.host.development_image.exchange", docker_exchange)
    with pytest.raises(
        ValueError, match="Actual stock interpreter differs"
    ) as captured:
        inspect_image_runtime(
            command=["fixture-docker"],
            image="sha256:" + "a" * 64,
            root=source,
            destination=tmp_path / "inspection",
            selection=profile_selection("batocera-v43.1-generic"),
            cases=("mrboom/x11",),
        )
    facts = captured.value.__dict__["facts"]
    assert facts["cleanup_failure"]["facts"]["stderr"] == "original removal refusal"


def _image_wire(
    installed: Path,
    command: Sequence[str],
    payload: bytes,
    *,
    timeout: float,
    max_response_bytes: int,
) -> Exchange:
    """Supply only unavailable Docker wire bytes to real staging operations."""
    assert payload == b""
    assert timeout > 0
    assert max_response_bytes > 0
    action = command[1]
    if action == "create":
        output = ("a" * 64 + "\n").encode()
    elif action == "start":
        selection = json.loads((installed / "image-selection.json").read_bytes())
        version = "3.14.5" if selection["release"] == "44" else "3.12.8"
        output = f"Python {version}\n".encode()
    elif action == "cp":
        relative = command[2].split("/opt/gow-full-x86/", 1)[1]
        source_path = installed / relative
        if not source_path.exists():
            return Exchange(stdout=b"", stderr=b"absent", facts={"returncode": 1})
        encoded = io.BytesIO()
        with tarfile.open(fileobj=encoded, mode="w") as archive:
            archive.add(source_path, arcname=source_path.name)
        output = encoded.getvalue()
    elif action == "run":
        output = (
            b"regular file:1234\n"
            if command[-1].endswith("stock-share.tar")
            else b"/nix/store/selected/tool:regular file\n"
        )
    else:
        assert action == "rm"
        output = b""
    return Exchange(stdout=output, stderr=b"", facts={"returncode": 0})


@pytest.mark.parametrize("keep_source", [True, False])
def test_legacy_image_inspection_collects_native_compiled_inputs_independently(
    source: Path,
    native_installed: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    keep_source: bool,  # noqa: FBT001 - named test input
) -> None:
    """Keep legacy exact images eligible without trusting a shortened checkout."""
    selection = profile_selection("batocera-v44-v3")
    dependencies = {
        **json.loads((native_installed / "dependency-interface.json").read_bytes()),
        "bindings": {"TOOL": "/nix/store/selected/tool"},
        "declaration": (source / "build-assets/bridge.nix").read_text(encoding="utf-8"),
    }
    monkeypatch.setattr(
        "batocera_gow.host.development_image.exchange",
        partial(_image_wire, native_installed),
    )
    monkeypatch.setattr(
        "batocera_gow.host.development_image.dependency_interface",
        lambda *_args: dependencies,
    )
    (native_installed / "runtime-inputs.json").unlink()
    if not keep_source:
        (source / "build-assets/native-parent-input/include/pointer.h").unlink()
    cases = ("system/userdata-lifecycle",)
    inspected = inspect_image_runtime(
        command=["fixture-docker"],
        image="sha256:" + "a" * 64,
        root=source,
        destination=tmp_path / "inspection",
        selection=selection,
        cases=cases,
    )
    admit = partial(
        admit_image_runtime,
        root=source,
        installed=inspected,
        selection=selection,
        cases=cases,
    )
    if keep_source:
        compared = admit()["compared_inputs"]
        assert isinstance(compared, list)
        assert "native-parent-input/include/pointer.h" in compared
    else:
        with pytest.raises(ValueError, match="Native compiled input inventory differs"):
            admit()


def test_prepared_frozen_source_does_not_poison_private_evidence(
    source: Path,
    installed: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled image wire input composes with real staging, ownership and quotas."""
    host_root = tmp_path / "target"
    host_root.mkdir(mode=0o700)
    native = replace(
        config(("system/userdata-lifecycle",)),
        project_root=source,
        host_root=str(host_root),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        execution_mode="development",
        uid=os.getuid(),
        gid=os.getgid(),
    )
    for name in ("startup.py", "runtime.py"):
        (installed / name).write_bytes(b"fixture image entry point\n")
    dependencies = {
        **json.loads((installed / "dependency-interface.json").read_bytes()),
        "bindings": {"TOOL": "/nix/store/selected/tool"},
        "declaration": (source / "build-assets/bridge.nix").read_text(),
    }

    class FixtureImages(DockerImages):
        def inspect(self, image: str) -> dict[str, object]:
            assert image == native.image
            return {
                "Id": image,
                "Config": {"Labels": {"io.gow.full-x86.integration-manifest": "old"}},
                "RootFS": {"Type": "layers", "Layers": ["sha256:" + "d" * 64]},
                "Architecture": "amd64",
                "Os": "linux",
            }

    images = FixtureImages(["fixture-docker"])

    class FilesystemOperations(Operations):
        def image_preflight(self) -> dict[str, object]:
            return {"root_pin": identity(host_root.stat())}

        def image_status(self) -> dict[str, object]:
            return {
                "present": True,
                "image": native.image,
                "identity": image_identity(images.inspect(native.image)),
            }

        def image_storage(self) -> dict[str, object]:
            return local_evidence_admission(host_root)

        def image_snapshot(self) -> dict[str, object]:
            return {"containers": [], "lobbies": []}

        def inspect_all(self) -> list[dict[str, object]]:
            return []

    class FilesystemTransport:
        target_kind = "ssh"
        target = "test-target"
        target_identity = None

        def request(
            self,
            value: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            return FilesystemOperations({**value, "timeout": timeout}).dispatch()

    monkeypatch.setattr(
        "batocera_gow.host.development_image.exchange",
        partial(_image_wire, installed),
    )
    monkeypatch.setattr(
        "batocera_gow.host.development_image.dependency_interface",
        lambda _root, _selection: dependencies,
    )
    monkeypatch.setattr(native_preparation, "local_bind_consumers", lambda _command: [])
    proc, sysfs = synthetic_proc(tmp_path)
    monkeypatch.setattr(
        native_remote,
        "scan_local",
        lambda matches, _proc, _sysfs: output_references.scan_local(
            matches, proc_root=proc, sys_root=sysfs
        ),
    )
    selected = BuildSnapshot(
        root=source,
        runtime=installed,
        image=native.image,
        build_id=native.build_id,
    )
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        session = NativeSession(
            snapshot=selected,
            config=native,
            transport=FilesystemTransport(),
            images=images,
            artifacts=artifacts,
        )
        with session:
            assert session.development is not None
            assert session.development_workspace is not None
            frozen = session.development.path
            workspace = session.development_workspace
            assert not frozen.is_relative_to(artifacts.history_root)
            assert stat.S_IMODE(workspace.stat().st_mode) == 0o700
            artifacts.put(
                "after-source-freeze.json",
                b'{"publisher":"still-private"}\n',
            )
            compatibility = artifacts.path / "image-compatibility"
            for path in compatibility.rglob("*"):
                expected = 0o700 if path.is_dir() else 0o600
                assert stat.S_IMODE(path.stat().st_mode) == expected
        assert not frozen.exists()
        assert not workspace.exists()
        assert session.finish()["cleanup_complete"] is True
        assert session.finish()["acceptance_complete"] is False


def _reconcile_snapshot_history(
    *,
    artifact_root: Path,
    root: Path,
    state: OwnedState,
    upload: SnapshotUpload,
    output_root: Path,
) -> None:
    """Reconcile twice without changing the original failed run or epoch pins."""

    class ReconciliationTransport:
        target_kind = "ssh"
        target = "fixture"
        target_identity = None

        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "image_preflight":
                return {"root_pin": identity(root.stat())}
            return DockerObservation({**value, "timeout": timeout}).dispatch()

    for _attempt in range(2):
        reconciled = reconcile_run(
            artifact_root,
            operation="cleanup",
            transport=ReconciliationTransport(),
            target="fixture",
            authorized_target="fixture",
            host_root=str(root),
            authorized_root=str(root),
            enabled=True,
            output_root=output_root,
        )
        assert reconciled["status"] == "completed", reconciled
        assert reconciled["acceptance_complete"] is False
        assert not state.path.exists()
        assert not upload.path.exists()
        result_path = Path(str(reconciled["artifact_directory"]))
        checkpoint = json.loads(
            (result_path / "reconciliation-resources.json").read_bytes()
        )
        assert checkpoint["local_cleanup_started"] is False
        assert checkpoint["resources"][0]["cleanup_complete"] is True


def _install_snapshot_visibility(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use complete synthetic kernel/Docker observations for the owned target."""
    proc, system = synthetic_proc(tmp_path / "visibility")
    scan = output_references.scan_local

    def inspect_kernel(
        matches: output_references.ReferenceMatches, _proc: Path, _system: Path
    ) -> None:
        scan(matches, proc, system)

    monkeypatch.setattr("batocera_gow.host.native_remote.scan_local", inspect_kernel)
    monkeypatch.setattr(DockerObservation, "containers", [])
    monkeypatch.setattr(DockerObservation, "lobbies", [])


def _retire_with_reordered_docker_mounts(
    request: dict[str, object], tmp_path: Path
) -> dict[str, object]:
    """Read an unrelated stopped container's same mounts in different orders."""
    foreign_state = tmp_path / "foreign-state"
    foreign_state.write_bytes(b"unrelated stopped-container data")
    mounts = [
        {"Type": "bind", "Source": str(foreign_state), "Destination": "/opt/foreign"},
        {"Type": "volume", "Source": "foreign", "Destination": "/var/foreign"},
    ]
    rows = cycle(
        [
            reference_container(mounts=mounts, binds=None),
            reference_container(mounts=mounts[::-1], binds=None),
        ]
    )

    class ReorderedMounts(DockerObservation):
        containers: Sequence[dict[str, object]] = (next(rows),)

        def _command_result(
            self, argv: list[str], data: str | None = None
        ) -> CompletedProcess[str]:
            self.containers = (next(rows),)
            return super()._command_result(argv, data)

    result = ReorderedMounts(request).dispatch()
    assert foreign_state.read_bytes() == b"unrelated stopped-container data"
    return result


def test_generated_snapshot_first_and_repeated_cleanup_preserve_original_epochs(
    source: Path,
    installed: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real generated upload bindings survive retirement and repeated recovery."""
    parent = tmp_path / "snapshots"
    parent.mkdir(mode=0o700)
    development = snapshot(source, installed, parent)
    root = tmp_path / "target"
    root.mkdir(mode=0o700)
    state = OwnedState(
        root=root,
        run_id="0123456789abcdef-image-reservation",
        token="a" * 64,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    allocation: dict[str, object] = {
        "case_id": state.run_id,
        "run_id": state.run_id,
        "token": state.token,
        "host_root": str(root),
        "local_root": str(root),
        "pin": pin,
        "root_pin": pin["root"],
        "uid": state.uid,
        "gid": state.gid,
        "image": "sha256:" + "a" * 64,
        "build_id": "b" * 32,
        "target_kind": "ssh",
        "target": "fixture",
        "target_identity": retention_target_identity(),
        "local_namespace": None,
        "execution_mode": "development",
        "development_snapshot": None,
        "development_mounts": [],
        "retention_snapshot": None,
        "retention_resources": {
            "containers": [],
            "lobbies": [],
            "development_snapshot": None,
            "shared_container": None,
        },
    }
    _install_snapshot_visibility(tmp_path, monkeypatch)
    upload = SnapshotUpload(state.path, development.identifier)
    request = {**allocation, "snapshot_id": development.identifier, "timeout": 5}
    try:
        DockerObservation({**request, "action": "image_development_begin"}).dispatch()
        files = [
            {
                "name": path.relative_to(development.path / "runtime").as_posix(),
                "content": base64.b64encode(path.read_bytes()).decode("ascii"),
            }
            for path in sorted((development.path / "runtime").rglob("*"))
            if path.is_file()
        ]
        DockerObservation(
            {**request, "action": "image_development_put", "files": files}
        ).dispatch()
        frozen = DockerObservation(
            {
                **request,
                "action": "image_development_freeze",
                "files": [value["name"] for value in files],
            }
        ).dispatch()
        # The allocation remains snapshot-less. Its supplementary freeze pin
        # is the same original fact as the separately saved upload epoch.
        allocation["retention_snapshot"] = frozen["retention_snapshot"]
        mounts = development.mounts(str(upload.path / "runtime"))
        native = replace(
            config(),
            image=str(allocation["image"]),
            build_id=str(allocation["build_id"]),
            host_root=str(root),
            local_root=str(root),
            uid=state.uid,
            gid=state.gid,
            target="fixture",
            session_required=False,
            roots=None,
            execution_mode="development",
            development_snapshot=development.identifier,
            development_mounts=tuple(mounts),
        )
        owner = {
            **allocation,
            "target_identity": None,
            "name": "image-reservation",
            "payload": {},
            "runner": {},
            "development_snapshot": development.identifier,
            "development_mounts": mounts,
            "configuration": native.context_record(),
        }
        cleanup = {
            **owner,
            "action": "image_remove_state",
            "timeout": 5,
            "retention_original": allocation,
            "retention_upload": {
                "request": owner,
                "snapshot": frozen["retention_snapshot"],
            },
        }
        saved = json.dumps(cleanup, sort_keys=True)
        assert len(mounts) > 1
        retired = _retire_with_reordered_docker_mounts(
            request={
                **request,
                "action": "image_development_retire",
                "retention_snapshot": frozen["retention_snapshot"],
            },
            tmp_path=tmp_path,
        )
        assert retired["non_use_verified"] is True
        assert not upload.path.exists()

        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            context = RunContext(
                artifacts,
                {
                    "image": native.image,
                    "build_id": native.build_id,
                    "selection": native.image_selection.record(),
                    "target": "fixture",
                    "target_kind": "ssh",
                    "target_identity": None,
                    "host_root": str(root),
                    "configuration": native.context_record(),
                    "owned_requests": {"image-reservation": owner},
                    "retention_snapshot": frozen["retention_snapshot"],
                },
            )
            context.state["retention_originals"] = [allocation]
            context.failed(
                "original-outer-cleanup", OSError("original failed outer cleanup")
            )
            context.settled("failed", cleanup_complete=False)
            original_context = (artifacts.path / "run-context.json").read_bytes()
            _reconcile_snapshot_history(
                artifact_root=artifacts.path,
                root=root,
                state=state,
                upload=upload,
                output_root=tmp_path / "independent",
            )
            assert (
                artifacts.path / "run-context.json"
            ).read_bytes() == original_context
        assert json.dumps(cleanup, sort_keys=True) == saved
        assert allocation["development_snapshot"] is None
        assert allocation["development_mounts"] == []
        changed = json.loads(saved)
        changed["retention_original"]["retention_snapshot"]["pin"][1] += 1
        with pytest.raises(NativeError, match="cannot be replaced"):
            DockerObservation(changed).dispatch()
    finally:
        development.retire(consumers=[], visibility_complete=True)
        if state.path.exists():
            for path in state.path.rglob("*"):
                if path.is_dir():
                    path.chmod(0o700)
            shutil.rmtree(state.path)
