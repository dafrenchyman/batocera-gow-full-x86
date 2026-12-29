"""Keep checked source framing separate from controls and image-stream bytes."""

import json
import time
from importlib.resources import files
from pathlib import Path

from batocera_gow.common.records import record
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.admission import DockerImages
from batocera_gow.host.renderer_provider_observation import ProviderObservation
from tests.integration.local.native.delivery.stream_fixtures import large_checked_frame


def test_checked_native_payload_keeps_standalone_read_only_protocol(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """The full checked helper executes through real argv/stdin, not a source stub."""
    original, _, _, _, _ = stream_inputs
    transport = SSHTransport(
        original.config,
        files("batocera_gow.host")
        .joinpath("remote_payload/native/request.py")
        .read_text(encoding="utf-8"),
    )
    result = transport.request(
        {
            "action": "image_snapshot",
            "wolf_container": "unused",
            "api_socket": "unused",
            "timeout": 5,
        },
        5,
    )
    assert result == {"containers": [], "lobbies": []}


def test_large_checked_source_uses_stdin_for_control_and_provider_children(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """The full maintained loader settles real children without source in argv."""
    supplied, _images, _request, _source, _receipt = stream_inputs
    transport = SSHTransport(
        supplied.config,
        files("batocera_gow.host")
        .joinpath("remote_payload/native/request.py")
        .read_text(encoding="utf-8"),
    )
    frame = large_checked_frame(transport)
    assert (
        max(len(value.encode()) for value in transport.observation_command())
        < 32 * 1024
    )
    control = {"action": "image_snapshot", "timeout": 5}
    exchanged = exchange(
        command=transport.observation_command(),
        payload=frame + json.dumps(control).encode(),
        timeout=7,
    )
    assert json.loads(exchanged.stdout) == {
        "ok": True,
        "result": {"containers": [], "lobbies": []},
    }
    assert exchanged.facts["returncode"] == 0
    assert (
        exchanged.facts["settled"]
        is exchanged.facts["stdout_eof"]
        is exchanged.facts["stderr_eof"]
        is True
    )
    observer = ProviderObservation(
        command=transport.observation_command(),
        control_prefix=frame,
        request={"action": "provider-observe", "timeout": 2},
        deadline=time.monotonic() + 5,
    )
    observed = observer.finish(cleanup_timeout=2)
    assert observed["diagnostics"] == "failed"
    assert observed["exchange"]["settled"] is True
    assert (
        observed["exchange"]["stdout_eof"] is observed["exchange"]["stderr_eof"] is True
    )
    assert json.loads(observed["stdout"])["ok"] is False


def test_large_checked_source_frame_preserves_actual_image_stream_boundaries(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """Keep checked source, image framing and settled stream facts distinct."""
    transport, images, request, source, receipt = stream_inputs
    transport.source_frame = large_checked_frame(transport)
    result = transport.stream_image(images=images, value=request, timeout=7)
    assert json.loads(receipt.read_bytes())["identity"] == request["image_identity"]
    local = record(result["local_pipeline"])
    remote = record(result["pipeline"])
    assert local["raw_bytes"] == remote["raw_bytes"] == source.stat().st_size
    assert local["wire_bytes_sent"] == remote["wire_bytes"]
    assert local["save_exit"] == local["ssh_exit"] == remote["load_exit"] == 0
    assert remote["stdout_eof"] is remote["stderr_eof"] is remote["stdin_eof"] is True
