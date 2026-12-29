"""Order actual terminal socket replies against process-directed shutdown."""

import json
import os
import signal
import socket
import threading
import time
from collections.abc import Mapping
from functools import partial
from pathlib import Path

import pytest

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_process,
    consumers,
    control,
    probe,
)
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
)

from .terminal_fixtures import (
    assert_terminal_publication,
)


def serve_terminal_socket(
    driver: consumers.ConsumerDiagnostic,
    server: socket.socket,
    *,
    marker: Path,
    ordering: str,
    finished: threading.Event,
) -> None:
    """Order real socket closure/replies against actual process-directed SIGTERM."""
    assert input_shortcut_protocol.packet(server)["operation"] == "remove-final"
    began = time.monotonic_ns()
    if ordering.startswith("pre-reply"):
        os.kill(os.getpid(), signal.SIGTERM)
        while not finished.wait(0.001):
            row = driver.consumer_cases[-1]
            timing = fixture_record(row.get("terminal_observation", {}))
            if timing.get("parent_stopped_ns") is not None:
                break
    if ordering == "pre-reply-eof":
        server.close()
        return
    marker.write_text(
        json.dumps(
            {
                "phase": "remove-final",
                "actions": {
                    "foreground": ["release"] if ordering == "post-release" else [],
                },
            }
        ),
        encoding="ascii",
    )
    prepared = fixture_record(driver.consumer_result["prepare"])
    final = fixture_record(prepared["final"])
    input_shortcut_protocol.send_packet(
        server,
        {
            "status": "terminal-fault",
            "record": {
                "name": "remove-final",
                "status": "terminal-fault",
                "final": final,
                "worker": prepared["worker"],
                "begin_monotonic_ns": began,
                "end_monotonic_ns": time.monotonic_ns(),
                "removal": {
                    "creator": final["creator"],
                    "signal": signal.SIGKILL,
                    "lifecycle": "required-daemon-terminal-fault",
                },
            },
        },
    )
    if ordering != "pre-reply":
        while not finished.wait(0.001):
            row = driver.consumer_cases[-1]
            if (
                row.get("held_release") == "observed"
                if ordering == "post-release"
                else "root_phase" in row
            ):
                os.kill(os.getpid(), signal.SIGTERM)
                break


def assert_terminal_signal_order(
    driver: consumers.ConsumerDiagnostic,
    timeline: Mapping[str, int],
    ordering: str,
) -> None:
    """Compare the actual signal receipt with peer/socket/consumer observations."""
    row = driver.consumer_cases[-1]
    timing = fixture_record(row["terminal_observation"])
    stop = int(str(timing["parent_stopped_ns"]))
    assert driver.consumer_result["status"] == "terminal-fault"
    assert row["held_release"] == (
        "observed" if ordering == "post-release" else "unobserved"
    )
    assert stop <= int(str(timing["deadline_ns"]))
    if ordering == "pre-reply-eof":
        assert "root_phase" not in row
        assert row["root_reply_error"]
        assert row["consumers"] == {}
    elif ordering == "pre-reply":
        sent = fixture_record(row["root_phase"])["end_monotonic_ns"]
        assert stop < int(str(sent)) <= timeline["reply_received"]
        assert row["consumers"] == {}
    elif ordering == "post-reply":
        assert timeline["reply_received"] <= stop
        assert timing["release_observed_ns"] is None
    else:
        assert int(str(timing["release_observed_ns"])) <= stop


@pytest.mark.parametrize("exit_mode", ["normal", "xio", "forced", "unexplained"])
@pytest.mark.parametrize(
    "ordering", ["pre-reply", "pre-reply-eof", "post-reply", "post-release"]
)
def test_legacy_terminal_signal_keeps_real_socket_reply_without_late_release(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    ordering: str,
    exit_mode: str,
) -> None:
    """Retain actual signal/reply ordering without reading a stopped display."""
    unused, marker = external_consumer
    unused.close()
    owner = probe.Probe()
    owner.output = marker.parent / "transport-probe.json"
    monkeypatch.setenv("DISPLAY", ":0")
    if exit_mode != "normal":
        marker.with_name("terminal-exit").write_text(exit_mode, encoding="ascii")
    driver = consumers.ConsumerDiagnostic(
        owner=owner,
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    child = driver.new_consumer("foreground")
    driver.consumers["foreground"] = child
    child.snapshot()
    assert child.pin is not None
    creator = {"pid": child.pin.pid, "start": child.pin.start}
    final = {"creator": creator}
    driver.consumer_result["prepare"] = {"final": final, "worker": creator}
    client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    client.settimeout(3)
    server.settimeout(3)
    finished = threading.Event()
    timeline: dict[str, int] = {}

    def exchange(value: Mapping[str, object]) -> dict[str, object]:
        input_shortcut_protocol.send_packet(client, value)
        result = input_shortcut_protocol.packet(client)
        timeline["reply_received"] = time.monotonic_ns()
        return result

    actor = threading.Thread(
        target=partial(
            serve_terminal_socket,
            driver=driver,
            server=server,
            marker=marker,
            ordering=ordering,
            finished=finished,
        )
    )
    monkeypatch.setattr(control, "request", exchange)
    actor.start()
    try:
        driver.legacy_terminal_phase()
        assert_terminal_signal_order(
            driver=driver, timeline=timeline, ordering=ordering
        )
        assert_terminal_publication(
            driver,
            status="failed"
            if exit_mode in ("forced", "unexplained")
            else "terminal-fault",
            cleanup_status="failed"
            if exit_mode in ("forced", "unexplained")
            else "passed",
        )
    finally:
        finished.set()
        actor.join(3)
        client.close()
        server.close()
        child.close()
