"""Test image inspection."""

import json
import os
import stat
import uuid
from collections.abc import Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest

import batocera_gow.host.native.preparation.development as preparation_development
from batocera_gow.common.files import identity
from batocera_gow.host.development.image import inspect_image_runtime
from batocera_gow.host.development.snapshot import admit_image_runtime
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.delivery.admission import local_evidence_admission
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native_request import Exchange
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.remote_payload.native.target import Operations
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.development.image_fixtures import image_wire
from tests.integration.local.development.retirement_fixtures import (
    bind_retention_visibility,
)
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.output.reference_fixtures import synthetic_proc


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

    monkeypatch.setattr("batocera_gow.host.development.image.exchange", docker_exchange)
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
        "batocera_gow.host.development.image.exchange",
        partial(image_wire, native_installed),
    )
    monkeypatch.setattr(
        "batocera_gow.host.development.image.dependency_interface",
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

        def verified_image(self) -> dict[str, object]:
            return images.inspect(native.image)

        def docker(self, *args: str) -> str:
            assert args == ("image", "ls", "--quiet", "--no-trunc")
            return native.image

        def image_storage(self) -> dict[str, object]:
            return local_evidence_admission(host_root)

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
        "batocera_gow.host.development.image.exchange",
        partial(image_wire, installed),
    )
    monkeypatch.setattr(
        "batocera_gow.host.development.image.dependency_interface",
        lambda _root, _selection: dependencies,
    )
    monkeypatch.setattr(
        preparation_development, "local_bind_consumers", lambda _command: []
    )
    proc, sysfs = synthetic_proc(tmp_path)
    bind_retention_visibility(monkeypatch=monkeypatch, proc=proc, system=sysfs)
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
