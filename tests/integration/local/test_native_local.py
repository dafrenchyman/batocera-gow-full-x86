"""Local delivery uses the checked helper and preserves the actual exec context."""

import errno
import json
import os
import sys
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.host import native_preparation
from batocera_gow.host.integration_evidence import configuration_from_record
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages
from batocera_gow.host.native_local import LocalTransport, local_target_identity
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.native_request import exchange
from tests.integration.local.test_native_integration import config


def test_local_transport_uses_lexical_interpreter_and_checked_payload() -> None:
    """The actual fixed helper refuses foreign authority without touching state."""
    payload = (
        files("batocera_gow.host")
        .joinpath("native_remote.py")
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
    assert Path(command[5]).name == "native_payload.py"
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

    class UnusedTarget:
        target_kind = "ssh"
        target = "test-target"
        target_identity = None

        def request(
            self,
            value: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            raise AssertionError((value, timeout))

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

    monkeypatch.setattr(native_preparation, "inspect_image_runtime", broken_producer)
    snapshot = BuildSnapshot(
        root=tmp_path,
        runtime=tmp_path / "unused",
        image=native.image,
        build_id=native.build_id,
    )
    with Artifacts(tmp_path / "history", "1" * 32) as artifacts:
        session = NativeSession(
            snapshot=snapshot,
            config=native,
            transport=UnusedTarget(),
            images=FixtureImages(["unused-docker"]),
            artifacts=artifacts,
        )
        with pytest.raises(OSError, match="original-fixture-cause"), session:
            pytest.fail("The producer must fail before preparing any target")
        assert session.emergency_contexts
        retained = [
            json.loads(read_private_artifact(path / "foreground-failure.json"))
            for path in session.emergency_contexts
        ]
        assert all(value["primary_failure"]["class"] == "OSError" for value in retained)
        assert all(value["primary_failure"]["errno"] == errno.EIO for value in retained)
        assert all(
            "original-fixture-cause" in value["primary_failure"]["message"]
            for value in retained
        )
        unsafe = artifacts.path / "image-compatibility/original-producer.json"
        assert unsafe.read_bytes() == b"unmodified producer bytes\n"
        assert unsafe.stat().st_mode & 0o777 == 0o644
