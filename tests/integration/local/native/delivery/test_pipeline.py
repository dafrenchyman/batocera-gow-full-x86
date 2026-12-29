"""Exercise stream bytes, terminal boundaries and owned descendant settlement."""

import base64
import copy
import json
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import number, record, text_number
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.delivery.sender import deliver_image
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import DockerImages


def test_ssh_stream_preserves_actual_docker_tar_and_every_terminal_boundary(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """No archive is staged; the real consumer validates original file/link metadata."""
    transport, images, request, source, receipt = stream_inputs
    result = transport.stream_image(images=images, value=request, timeout=5)
    consumed = record(json.loads(receipt.read_bytes()))
    assert result["identity"] == consumed["identity"] == request["image_identity"]
    remote = record(result["pipeline"])
    local = record(result["local_pipeline"])
    assert remote["raw_bytes"] == local["raw_bytes"] == source.stat().st_size
    assert remote["wire_bytes"] == local["wire_bytes"]
    assert remote["load_exit"] == local["save_exit"] == local["ssh_exit"] == 0
    assert remote["stdin_eof"] is True
    assert remote["stdout_eof"] is remote["stderr_eof"] is True
    assert (
        local["save_stdout_eof"]
        is local["ssh_stdout_eof"]
        is local["ssh_stderr_eof"]
        is True
    )
    assert local["cleanup_failures"] == []
    assert not list(source.parent.glob("native-image-*"))


@pytest.mark.parametrize("docker_archive_child", [True], indirect=True)
@pytest.mark.parametrize("stall", ["save", "load"])
def test_owned_stream_distinguishes_save_input_stall_from_load_backpressure(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    stall: str,
) -> None:
    """Force a single slow boundary through the real producer and consumer pipes."""
    transport, images, request, source, receipt = stream_inputs
    delay = (
        "BUILD_FIXTURE_SAVE_START_DELAY"
        if stall == "save"
        else "BUILD_FIXTURE_LOAD_READ_DELAY"
    )
    monkeypatch.setenv(delay, "0.75")
    result = transport.stream_image(images=images, value=request, timeout=5)
    sender, receiver = record(result["local_pipeline"]), record(result["pipeline"])
    source_ns, sink_ns = record(sender["stage_ns"]), record(receiver["stage_ns"])
    timing = record(sender["timing"])
    started_at = number(timing["started_at"])
    first_source_byte = number(timing["first_source_byte_at"])
    assert started_at <= first_source_byte < number(timing["source_eof_at"])
    save_wait = text_number(source_ns["save_read_wait"])
    gated_wait = text_number(source_ns["ssh_write_wait_gated_save"])
    input_wait = text_number(sink_ns["input_wait"])
    load_wait = text_number(sink_ns["load_write_wait"])
    if stall == "save":
        assert first_source_byte - started_at > 0.5
        assert save_wait > gated_wait + 250_000_000
        assert input_wait > load_wait + 250_000_000
    else:
        assert gated_wait > save_wait + 250_000_000
        assert load_wait > input_wait + 250_000_000
        assert number(sender["pending_peak_bytes"]) >= 1024**2
    assert sender["wire_bytes_sent"] == receiver["wire_bytes"]
    assert (
        receiver["load_bytes_written"] == sender["raw_bytes"] == source.stat().st_size
    )
    assert all(number(source_ns[stage]) > 0 for stage in ("parse", "gzip"))
    assert all(number(sink_ns[stage]) > 0 for stage in ("decode", "validate"))
    assert record(json.loads(receipt.read_bytes()))["identity"] == result["identity"]


@pytest.mark.parametrize(
    "failure",
    ["load", "identity", "success-json-with-error-exit", "success-json-without-exit"],
)
def test_pipeline_failure_never_promotes_payload_or_exit_to_success(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Original remote load facts and independent local settlement remain distinct."""
    transport, images, request, _, _ = stream_inputs
    if failure == "load":
        monkeypatch.setenv("BUILD_FIXTURE_LOAD_FAILURE", "1")
    elif failure == "identity":
        expected = copy.deepcopy(record(request["image_identity"]))
        expected["Config"] = {"User": "unexpected"}
        request["image_identity"] = expected
    else:
        request["fixture_response"] = (
            "exit-after-json"
            if failure == "success-json-with-error-exit"
            else "no-exit"
        )
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(
            images=images,
            value=request,
            timeout=0.8 if failure == "success-json-without-exit" else 5,
        )
    facts = caught.value.facts
    assert type(facts["save_exit"]) is int
    assert type(facts["ssh_exit"]) is int
    assert facts["cleanup_failures"] == []
    if failure in ("load", "identity"):
        remote = record(facts["remote_failure"])
        assert remote["load_exit"] == (19 if failure == "load" else 0)
        assert "failed" in str(
            record(remote["failure"])["message"]
        ) or "mismatch" in str(record(remote["failure"])["message"])
        if failure == "load":
            assert (
                base64.b64decode(str(remote["stderr"]))
                == b"original-private-load-failure\n"
            )
    elif failure == "success-json-with-error-exit":
        assert facts["ssh_exit"] == 23
    else:
        original = record(facts["failure"])
        assert original["class"] in ("NativeError", "TimeoutExpired")
        assert facts["save_exit"] == 0
        assert facts["ssh_exit"] != 0
        assert facts["ssh_stdout_eof"] is facts["ssh_stderr_eof"] is True
        assert facts["save_descendants_settled"] is True
        assert facts["ssh_descendants_settled"] is True
        response = record(json.loads(base64.b64decode(str(facts["ssh_stdout"]))))
        assert response["ok"] is True


def test_early_success_receiver_cannot_accept_unconsumed_input(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """Even a complete-looking zero exit needs matching consumed bytes and EOF."""
    transport, images, request, _, receipt = stream_inputs
    request["fixture_response"] = "early-success"
    with pytest.raises(ImageDeliveryError):
        transport.stream_image(images=images, value=request, timeout=5)
    assert not receipt.exists()


@pytest.mark.parametrize("role", ["save", "ssh", "load"])
def test_pipeline_settles_escaped_adopted_descendants_at_each_process_boundary(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
) -> None:
    """An escaped child holding stream FDs cannot survive a successful transfer."""
    transport, images, request, _, _ = stream_inputs
    marker = tmp_path / "escaped-lifetime.json"
    producer = [*images.command, "image", "save", str(request["image"])]
    receiver = [*transport.config.argv(), transport.remote_command]
    wrapper = [
        sys.executable,
        str(Path(__file__).parent / "executable_fixtures/descendant_command.py"),
        str(marker),
    ]
    if role == "save":
        producer = [*wrapper, *producer]
    elif role == "ssh":
        receiver = [*wrapper, *receiver]
    else:
        monkeypatch.setenv("BUILD_FIXTURE_ESCAPE_LOAD", str(marker))
        monkeypatch.setenv(
            "BUILD_FIXTURE_ESCAPE_HELPER",
            str(Path(__file__).parent / "executable_fixtures/escaped_stream_child.py"),
        )
    result = deliver_image(
        producer=producer,
        receiver=receiver,
        request=request,
        timeout=7,
        control_prefix=transport.control_prefix(),
    )
    lifetime = record(json.loads(marker.read_bytes()))
    try:
        fields = (
            (Path("/proc") / str(lifetime["pid"]) / "stat")
            .read_text(encoding="ascii")
            .rsplit(") ", 1)[1]
            .split()
        )
    except FileNotFoundError:
        pass
    else:
        assert int(fields[19]) != lifetime["start"]
    local = record(result["local_pipeline"])
    assert local["save_descendants_settled"] is local["ssh_descendants_settled"] is True
    assert record(result["pipeline"])["load_descendants_settled"] is True
    assert local["wire_bytes_sent"] == record(result["pipeline"])["wire_bytes"]
