"""Local delivery uses the checked helper and preserves the actual exec context."""

import errno
import json
import os
import sys
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import pytest

import batocera_gow.host.native.preparation.development as preparation_development
from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.probe import configuration_from_record
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native.transport.local import (
    LocalTransport,
    local_target_identity,
)
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from tests.integration.local.native.delivery.preparation_fixtures import Target
from tests.integration.local.native.validation.coordination_fixtures import config


def test_local_transport_uses_lexical_interpreter_and_checked_payload() -> None:
    """The actual fixed helper refuses foreign authority without touching state."""
    payload = (
        files("batocera_gow.host")
        .joinpath("remote_payload/native/request.py")
        .read_text(encoding="utf-8")
    )
    transport = LocalTransport(payload)
    command = transport.observation_command()
    assert command[:5] == [
        "sudo",
        "-n",
        str(Path(sys.executable).absolute()),
        "-I",
        "-B",
    ]
    assert Path(command[5]).name == "loader.py"
    assert command[6:] == ["--local-native"]
    assert transport.target_kind == "local"
    assert transport.target == "local"
    assert transport.target_identity == {
        "machine_id": Path("/etc/machine-id").read_text().strip(),
    }
    assert transport.caller_identity["uid"] == os.getuid()
    # Run that exact maintained loader as the ordinary caller, not sudo. The
    # real protocol must refuse root effects and settle both pipes independently.
    result = exchange(
        command=command[2:],
        payload=json.dumps(
            {
                "action": "image_local_root_create",
                "timeout": 2,
            }
        ).encode(),
        timeout=3,
    )
    response = json.loads(result.stdout)
    assert result.facts["returncode"] == 1
    assert response["ok"] is False
    assert response["private_failure"]["class"] == "NativeError"
    assert result.facts["stdout_eof"] is True
    assert result.facts["stderr_eof"] is True


def test_local_machine_identity_is_an_observation_not_a_target_alias() -> None:
    """A local target identifies this OS rather than a configured SSH nickname."""
    assert local_target_identity() == {
        "machine_id": Path("/etc/machine-id").read_text().strip(),
    }


@pytest.mark.parametrize(
    ("target_kind", "target", "identity"),
    [
        ("unknown", "local", None),
        ("ssh", "host", {"machine_id": "a" * 32}),
        ("local", "host", {"machine_id": "a" * 32}),
        ("local", "local", None),
    ],
)
def test_native_configuration_refuses_untyped_or_mismatched_target(
    target_kind: str,
    target: str,
    identity: dict[str, str] | None,
) -> None:
    """An invalid explicit boundary cannot become execution or cleanup authority."""
    with pytest.raises(NativeError, match="target"):
        replace(
            config(),
            target_kind=target_kind,
            target=target,
            target_identity=identity,
        )


def test_local_target_context_is_immutable_and_reconstructs_without_inference() -> None:
    """Target identity survives complete serialization, never implicit defaults."""
    identity = local_target_identity()
    native = replace(
        config(),
        target_kind="local",
        target="local",
        target_identity=identity,
    )
    captured = json.loads(json.dumps(native.context_record()))
    identity["machine_id"] = "0" * 32
    assert json.loads(json.dumps(native.context_record())) == captured
    reconstructed = configuration_from_record(captured).context_record()
    assert json.loads(json.dumps(reconstructed)) == captured
    for key in ("target_kind", "target", "target_identity", "local_namespace"):
        incomplete = {name: value for name, value in captured.items() if name != key}
        with pytest.raises(NativeError):
            configuration_from_record(incomplete)


def test_original_failure_survives_an_unsafe_producer_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real publisher refusal cannot erase the original producer's OS cause."""
    native = replace(config(), execution_mode="development")

    class FixtureImages(DockerImages):
        def inspect(self, image: str) -> dict[str, object]:
            assert image == native.image
            return {
                "Id": image,
                "RootFS": {"Type": "layers", "Layers": ["sha256:" + "c" * 64]},
                "Config": {},
                "Architecture": "amd64",
                "Os": "linux",
            }

    def broken_producer(**arguments: object) -> Path:
        destination = arguments["destination"]
        assert isinstance(destination, Path)
        destination.mkdir(mode=0o700)
        unsafe = destination / "original-producer.json"
        unsafe.write_bytes(b"unmodified producer bytes\n")
        unsafe.chmod(0o644)
        raise OSError(errno.EIO, "original-fixture-cause")

    monkeypatch.setattr(
        preparation_development, "inspect_image_runtime", broken_producer
    )
    snapshot = BuildSnapshot(
        root=tmp_path,
        runtime=tmp_path / "unused",
        image=native.image,
        build_id=native.build_id,
    )
    images = FixtureImages(["unused-docker"])
    target = Target(present=True, images=images)
    with Artifacts(tmp_path / "history", "1" * 32) as artifacts:
        session = NativeSession(
            snapshot=snapshot,
            config=native,
            transport=target,
            images=images,
            artifacts=artifacts,
        )
        with pytest.raises(OSError, match="original-fixture-cause"), session:
            pytest.fail("The producer must fail before allocating target state")
        assert target.actions == ["preflight", "snapshot", "image_status"]
        assert session.emergency_contexts
        retained = [
            json.loads(read_private_artifact(path / "foreground-failure.json"))
            for path in session.emergency_contexts
        ]
        primary = [
            value["primary_failure"]
            for value in retained
            if value["primary_failure"]["operation"] == "foreground"
        ]
        assert primary
        for failure in primary:
            assert failure["class"] == "OSError"
            assert failure["errno"] == errno.EIO
            assert "original-fixture-cause" in failure["message"]
        unsafe = artifacts.path / "image-compatibility/original-producer.json"
        assert unsafe.read_bytes() == b"unmodified producer bytes\n"
        assert unsafe.stat().st_mode & 0o777 == 0o644
