"""Keep producer and receiver deadlines distinct from pipe completion."""

import base64
import json
import os
import sys
import time
import zlib
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.common.records import number, record
from batocera_gow.host.native.delivery import sender as native_delivery
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.admission import DockerImages


def test_completed_save_is_not_charged_for_receiver_response_delay(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A settled save keeps its own deadline while SSH response uses the whole bound."""
    transport, images, request, source, receipt = stream_inputs
    monkeypatch.setattr(native_delivery, "_SAVE_LOAD_SECONDS", 0.5)
    monkeypatch.setenv("BUILD_FIXTURE_SAVE_EXIT_DELAY", "0.08")
    request["fixture_response_delay"] = 0.6
    result = transport.stream_image(images=images, value=request, timeout=3)
    local = record(result["local_pipeline"])
    remote = record(result["pipeline"])
    timing = record(local["timing"])
    assert number(timing["source_eof_at"]) < number(timing["save_completed_at"])
    assert number(timing["save_completed_at"]) < number(timing["save_deadline"])
    assert number(timing["input_closed_at"]) < number(timing["save_deadline"])
    assert time.monotonic() > number(timing["save_deadline"])
    assert local["save_completed"] is True
    assert local["save_exit"] == local["ssh_exit"] == remote["load_exit"] == 0
    assert local["save_stdout_eof"] is local["save_stderr_eof"] is True
    assert local["ssh_stdout_eof"] is local["ssh_stderr_eof"] is True
    assert remote["stdin_eof"] is remote["stdout_eof"] is remote["stderr_eof"] is True
    assert remote["raw_bytes"] == local["raw_bytes"] == source.stat().st_size
    assert remote["wire_bytes"] == local["wire_bytes_sent"] == local["wire_bytes"]
    assert json.loads(receipt.read_bytes())["identity"] == request["image_identity"]


def test_save_deadline_still_rejects_early_eof_without_timely_owned_exit(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """EOF and complete bytes do not waive the pending save's settled-exit bound."""
    transport, images, request, _, receipt = stream_inputs
    monkeypatch.setattr(native_delivery, "_SAVE_LOAD_SECONDS", 0.4)
    monkeypatch.setenv("BUILD_FIXTURE_SAVE_EXIT_DELAY", "0.8")
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=3)
    facts = caught.value.facts
    timing = record(facts["timing"])
    assert facts["save_stdout_eof"] is facts["save_stderr_eof"] is True
    assert facts.get("save_completed") is not True
    assert number(timing["source_eof_at"]) < number(timing["save_deadline"])
    assert number(timing["failure_at"]) >= number(timing["save_deadline"])
    assert "deadline" in str(record(facts["failure"])["message"])
    assert facts["save_descendants_settled"] is True
    assert facts["ssh_descendants_settled"] is True
    assert facts["cleanup_failures"] == []
    assert not receipt.exists()


def test_remote_image_deadline_retains_interrupted_stack_and_original_pipe_facts(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real helper's typed delivery error must not discard its SIGALRM frames."""
    _, _, request, source, receipt = stream_inputs
    monkeypatch.setenv("BUILD_FIXTURE_NATIVE_MAIN", "1")
    monkeypatch.setenv("BUILD_FIXTURE_LOAD_DELAY", "0.8")
    request["timeout"] = 0.4
    header = json.dumps(request).encode()
    body = zlib.compress(source.read_bytes(), wbits=31)
    exchanged = exchange(
        command=[
            sys.executable,
            str(Path(__file__).parent / "executable_fixtures/native_delivery_peer.py"),
        ],
        payload=b"GOWIMG1\n" + len(header).to_bytes(4, "big") + header + body,
        timeout=3,
    )
    response = record(json.loads(exchanged.stdout))
    assert response["ok"] is False
    failure = record(response["delivery_failure"])
    assert record(failure["failure"])["message"] == "Native operation deadline expired"
    deadline = record(failure["deadline"])
    frames = [
        record(frame)
        for frame in native_records.sequence(deadline["interrupted_stack"])
    ]
    assert any(frame["function"] == "_pump" for frame in frames)
    assert 1 <= len(frames) <= 8
    assert all(set(frame) == {"file", "function", "line"} for frame in frames)
    assert failure["raw_bytes"] == source.stat().st_size
    assert failure["wire_bytes"] == len(body)
    assert failure["stdin_eof"] is True
    assert failure["stdout_eof"] is failure["stderr_eof"] is False
    assert failure["terminal_phase"] == "settlement_wait"
    assert number(record(failure["stage_ns"])["settlement_wait"]) > 0
    assert failure["load_descendants_settled"] is True
    assert exchanged.facts["returncode"] == 1
    assert exchanged.facts["stdout_eof"] is exchanged.facts["stderr_eof"] is True
    assert exchanged.facts["settled"] is True
    assert not receipt.exists()


@pytest.mark.parametrize(
    "mode", ["failure", "closed-timeout", "raw-over", "encoded-over"]
)
def test_save_failure_caps_and_eof_without_exit_settle_owned_producer(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    docker_save_child: list[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """A compressible or noisy producer cannot evade stream caps or remain alive."""
    transport, _, request, _, _ = stream_inputs
    if mode in ("raw-over", "encoded-over"):
        monkeypatch.setattr(native_delivery, "MAX_IMAGE_BYTES", 4096)
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(
            images=DockerImages([*docker_save_child, mode]),
            value=request,
            timeout=0.8 if mode == "closed-timeout" else 5,
        )
    facts = caught.value.facts
    assert facts["cleanup_failures"] == []
    assert type(facts["save_exit"]) is int
    if mode == "failure":
        assert facts["save_exit"] == 17
        assert (
            base64.b64decode(str(facts["save_stderr"]))
            == b"synthetic-private-diagnostic\n"
        )
    elif mode == "closed-timeout":
        assert "deadline" in str(record(facts["failure"])["message"])
    elif mode == "raw-over":
        assert "bounded raw archive size" in str(record(facts["failure"])["message"])
    else:
        assert "uncompressed TAR" in str(record(facts["failure"])["message"])
    pid = int(
        Path(docker_save_child[1]).with_suffix(".pid").read_text(encoding="utf-8")
    )
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
