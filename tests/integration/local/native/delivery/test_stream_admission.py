"""Enforce independent stream envelopes and unambiguous archive admission."""

import json
import zlib
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native.delivery import archive as native_image_archive
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.admission import DockerImages
from tests.integration.local.native.delivery.stream_fixtures import (
    adversarial_saved_archive,
)


@pytest.mark.parametrize(
    ("limit", "message"), [(128, "wire byte limit"), (2048, "raw byte limit")]
)
def test_remote_load_independently_bounds_wire_and_decompressed_bytes(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    limit: int,
    message: str,
) -> None:
    """A gzip stream admitted by the sender still meets the receiver's own bound."""
    transport, images, request, _, _ = stream_inputs
    request["fixture_byte_limit"] = limit
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    remote = record(caught.value.facts["remote_failure"])
    assert message in str(record(remote["failure"])["message"])
    assert remote["load_descendants_settled"] is True


@pytest.mark.parametrize("limit", [True, 0, -1, 32 * 1024**3 + 1, "1024"])
def test_delivery_rejects_invalid_invocation_byte_envelope_before_children(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    limit: object,
) -> None:
    """Malformed or ceiling-growing requests never start a save/load pipeline."""
    transport, images, request, _, receipt = stream_inputs
    request["image_byte_limit"] = limit
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    assert not receipt.exists()
    assert "save_exit" not in caught.value.facts
    assert "ssh_exit" not in caught.value.facts
    assert "positive integer" in str(record(caught.value.facts["failure"])["message"])


def test_delivery_honors_smaller_invocation_limit_and_settles_pipeline(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """An actual save cannot inherit the global ceiling instead of its grant."""
    transport, images, request, _, receipt = stream_inputs
    request["image_byte_limit"] = 4096
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    assert caught.value.facts["byte_limit"] == 4096
    assert caught.value.facts["save_descendants_settled"] is True
    assert caught.value.facts["ssh_descendants_settled"] is True
    assert not receipt.exists()


@pytest.mark.parametrize("side", ["sender", "receiver"])
@pytest.mark.parametrize("kind", ["alias", "extensions", "parents", "names"])
def test_actual_pipeline_refuses_archive_resource_and_name_ambiguities(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    side: str,
    kind: str,
) -> None:
    """Both maintained stream ends refuse before an invalid consumer can promote it."""
    transport, images, request, source, receipt = stream_inputs
    data = adversarial_saved_archive(source, kind)
    if kind == "parents":
        request.update(image_entry_limit=5, fixture_min_image_inodes=5)
        monkeypatch.setattr(native_image_archive, "MIN_IMAGE_INODES", 5)
    elif kind == "names":
        request["fixture_name_memory_limit"] = 512
        monkeypatch.setattr(native_image_archive, "NAME_MEMORY_BYTES", 512)
    if side == "sender":
        source.write_bytes(data)
        with pytest.raises(ImageDeliveryError) as caught:
            transport.stream_image(images=images, value=request, timeout=5)
        failure = record(caught.value.facts["failure"])
        assert caught.value.facts["save_descendants_settled"] is True
        assert caught.value.facts["ssh_descendants_settled"] is True
    else:
        header = json.dumps({**request, "timeout": 5}, separators=(",", ":")).encode()
        framed = (
            b"GOWIMG1\n"
            + len(header).to_bytes(4, "big")
            + header
            + zlib.compress(data, wbits=31)
        )
        result = exchange(
            command=transport.observation_command(),
            payload=transport.control_prefix() + framed,
            timeout=7,
        )
        response = record(json.loads(result.stdout))
        assert response["ok"] is False
        remote = record(response["delivery_failure"])
        failure = record(remote["failure"])
        assert remote["load_descendants_settled"] is True
        assert result.facts["settled"] is True
        assert result.facts["exit_observed"] is True
        assert result.facts["stdout_eof"] is result.facts["stderr_eof"] is True
    assert failure["class"] == "ImageArchiveError"
    assert not receipt.exists()


def test_receiver_requires_admitted_parser_memory_before_starting_load(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """A missing parser memory grant prevents Docker from starting."""
    transport, images, request, _, receipt = stream_inputs
    phases = record(request["storage_phases"])
    state = record(record(phases["load"])["state"])
    state.pop("memory_bytes")
    load = record(phases["load"])
    load["state"] = state
    phases["load"] = load
    request["storage_phases"] = phases
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    remote = record(caught.value.facts["remote_failure"])
    assert "load_exit" not in remote
    assert remote["wire_bytes"] == remote["raw_bytes"] == 0
    assert caught.value.facts["ssh_descendants_settled"] is True
    assert record(remote["failure"])["class"] == "NativeError"
    assert not receipt.exists()
