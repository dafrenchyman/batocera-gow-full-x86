"""Test transactions."""

import json
import stat

import pytest

from batocera_gow.host.remote_payload.contracts import UI_REVISION
from batocera_gow.host.remote_payload.deployment import operation, process
from batocera_gow.host.remote_payload.deployment.activation import ActivationError
from batocera_gow.host.remote_payload.deployment.activity import ActivityError
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from tests.integration.local.native.observations.protocol_fixtures import (
    IMAGE,
    ProcessTranscript,
)


def test_deployment_prepare_and_registration_transaction_preserve_private_state(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
) -> None:
    """Prepare records ownership, then activation preserves metadata and no backups."""
    service, request, boundary = deployment
    assert service.dispatch(request) == {
        "prepared": True,
        "ui_revision": UI_REVISION,
        "native_home": str(service.home),
        "image": IMAGE,
    }
    assert stat.S_IMODE(service.root.stat().st_mode) == 0o700
    marker = service.root / "deployment.json"
    assert stat.S_IMODE(marker.stat().st_mode) == 0o600
    assert not service.home.exists()
    request["action"] = "read-registration"
    registration = service.dispatch(request)
    assert registration["config"] == "unrelated = 'keep'\n"
    assert registration["owned"] is False
    request.update(
        action="activate",
        expected_config="unrelated = 'keep'\n",
        config="unrelated = 'keep'\nprivate_pin = 'only-in-config'\n",
        ui_revision=UI_REVISION,
    )
    original = service.config.stat()
    result = service.dispatch(request)
    assert result["changed"] is True
    assert (
        service.config.read_text(encoding="utf-8")
        == "unrelated = 'keep'\nprivate_pin = 'only-in-config'\n"
    )
    assert stat.S_IMODE(service.config.stat().st_mode) == 0o640
    assert (service.config.stat().st_uid, service.config.stat().st_gid) == (
        original.st_uid,
        original.st_gid,
    )
    saved = record(decode(marker.read_text(encoding="utf-8")))
    assert saved["registered"] is True
    assert saved["activated"] is True
    assert saved["registered_image"] == IMAGE
    assert "only-in-config" not in marker.read_text(encoding="utf-8")
    assert [path.name for path in service.root.iterdir()] == ["deployment.json"]
    assert sorted(path.name for path in service.root.parent.iterdir()) == [
        "config.toml",
        "deployment",
    ]
    assert [call[0] for call in boundary.calls].count(
        ("systemctl", "restart", "wolf.service")
    ) == 1


@pytest.mark.parametrize("failure", ["changed-source", "busy", "revision", "restart"])
def test_deployment_activation_refuses_or_records_failed_restart_truthfully(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
    failure: str,
) -> None:
    """Preserve original bytes on refusal; retain ownership after restart failure."""
    service, request, boundary = deployment
    service.dispatch(request)
    request.update(
        action="activate",
        expected_config="unrelated = 'keep'\n",
        config="new = 'private-value'\n",
        ui_revision=UI_REVISION,
    )
    if failure == "changed-source":
        service.config.write_text("operator edit\n", encoding="utf-8")
    elif failure == "busy":
        boundary.api["lobbies"] = {
            "success": True,
            "lobbies": [{"private": "not-empty"}],
        }
    elif failure == "revision":
        request["ui_revision"] = "f" * 40
    else:
        boundary.failures[("systemctl", "restart", "wolf.service")] = 1
    expected = service.config.read_bytes()
    with pytest.raises((ActivationError, ActivityError, process.RemoteError)):
        service.dispatch(request)
    saved = record(
        decode((service.root / "deployment.json").read_text(encoding="utf-8"))
    )
    if failure == "restart":
        assert service.config.read_text(encoding="utf-8") == "new = 'private-value'\n"
        assert saved["registered"] is True
        assert saved["activated"] is False
        del boundary.failures[("systemctl", "restart", "wolf.service")]
        request["expected_config"] = "new = 'private-value'\n"
        assert service.dispatch(request)["changed"] is False
        assert (
            record(
                decode((service.root / "deployment.json").read_text(encoding="utf-8"))
            )["activated"]
            is True
        )
    else:
        assert service.config.read_bytes() == expected
        assert saved["registered"] is False
        assert not any(
            call[0][:2] == ("systemctl", "restart") for call in boundary.calls
        )
    assert not any(
        path.name.startswith(".gow-") for path in service.root.parent.iterdir()
    )


@pytest.mark.parametrize("failure", ["space", "image", "labels", "runtime", "ui"])
def test_failed_preparation_cannot_authorize_later_operations(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
    failure: str,
) -> None:
    """Preparation ownership alone is not proof of usable image and prerequisites."""
    service, request, boundary = deployment
    if failure == "space":
        request["required_bytes"] = 1 << 100
    elif failure == "image":
        request["image_id"] = "sha256:" + "f" * 64
    elif failure == "labels":
        request["adapter_revision"] = "wrong"
    elif failure == "runtime":
        boundary.failures[
            (
                "sudo",
                "-n",
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--entrypoint",
                "/opt/gow-full-x86/check-runtime.sh",
                IMAGE,
            )
        ] = 1
    else:
        boundary.docker("image", "inspect", "ui-image", output=[], privileged=True)
    with pytest.raises(process.RemoteError):
        service.dispatch(request)
    request["action"] = "read-registration"
    with pytest.raises(process.RemoteError, match="prepare the published image first"):
        service.dispatch(request)
    assert not service.home.exists()
    assert service.config.read_text(encoding="utf-8") == "unrelated = 'keep'\n"
    if service.root.exists():
        assert "prepared_image" not in record(
            decode((service.root / "deployment.json").read_text(encoding="utf-8"))
        )


def test_deployment_diagnostics_refuse_partial_collision_and_preserve_foreign_file(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
) -> None:
    """Exclusive publication neither truncates an existing partial nor follows links."""
    service, request, _boundary = deployment
    service.dispatch(request)
    partial = service.root / "remote-session.json.partial"
    partial.write_text("operator-file", encoding="utf-8")
    request.update(
        action="write-diagnostics",
        filename="remote-session.json",
        diagnostics={
            "logs": "ready\npassword=private-value\nfinished",
            "access_token": "private-value",
            "status": "ok",
        },
    )
    with pytest.raises(FileExistsError):
        service.dispatch(request)
    assert partial.read_text(encoding="utf-8") == "operator-file"
    partial.unlink()
    assert service.dispatch(request) == {"saved": True}
    result = service.root / "remote-session.json"
    assert json.loads(result.read_text(encoding="utf-8")) == {
        "logs": "ready\n[redacted sensitive log line]\nfinished",
        "status": "ok",
    }
    assert stat.S_IMODE(result.stat().st_mode) == 0o600
    foreign = service.root.parent / "foreign"
    foreign.write_text("keep", encoding="utf-8")
    result.unlink()
    result.symlink_to(foreign)
    with pytest.raises(process.RemoteError, match="symlinked"):
        service.dispatch(request)
    assert foreign.read_text(encoding="utf-8") == "keep"
    assert not partial.exists()


def test_deployment_native_home_requires_registered_matching_release(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
) -> None:
    """Require deployment ownership and a compatible marker for an existing home."""
    service, request, _boundary = deployment
    service.dispatch(request)
    service.home.mkdir()
    sentinel = service.home / "save"
    sentinel.write_text("persistent-state", encoding="utf-8")
    request["action"] = "read-registration"
    with pytest.raises(process.RemoteError, match="unowned occupied"):
        service.dispatch(request)
    ownership = service.root / "deployment.json"
    value = record(decode(ownership.read_text(encoding="utf-8")))
    value["registered"] = True
    ownership.write_text(json.dumps(value), encoding="utf-8")
    marker = service.home / ".gow-full-x86-state.json"
    marker.write_text('{"release":"42"}', encoding="utf-8")
    with pytest.raises(process.RemoteError, match="another release"):
        service.dispatch(request)
    marker.write_text('{"release":"43.1"}', encoding="utf-8")
    assert service.dispatch(request)["owned"] is True
    assert sentinel.read_text(encoding="utf-8") == "persistent-state"


def test_unknown_operation_preserves_owned_state_without_process_effects(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
) -> None:
    """A prepared owned destination cannot turn an unknown action into execution."""
    service, request, boundary = deployment
    service.dispatch(request)
    marker = service.root / "deployment.json"
    before = marker.read_bytes()
    boundary.calls.clear()
    request["action"] = "unknown"
    with pytest.raises(process.RemoteError, match="unknown remote operation"):
        service.dispatch(request)
    assert boundary.calls == []
    assert marker.read_bytes() == before
    assert not service.home.exists()
