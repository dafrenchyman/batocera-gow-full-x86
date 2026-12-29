"""Preserve native frontend keyboard challenge contracts."""

import json
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend import (
    keyboard_client,
    keyboard_configuration,
    native_observation,
)
from tests.unit.runtime.diagnostics.frontend.display_fixtures import (
    stage_frontend_resolution,
)
from tests.unit.runtime.diagnostics.frontend.lifecycle_fixtures import FrontendLifecycle


def test_opted_in_keyboard_refuses_wrong_policy_before_source_connection(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real frontend lifetime/captures survive refusal before any raw-source API."""
    lifecycle = frontend_lifecycle
    stock = lifecycle.directory / "stock-input.xml"
    stock.write_text(
        '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
        'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
        "</inputConfig></inputList>"
    )
    user = lifecycle.directory / "user-input.xml"
    user.write_text(stock.read_text().replace('id="32"', 'id="13"'))
    monkeypatch.setenv("GOW_NATIVE_KEYBOARD", "key-menu-once")
    monkeypatch.setattr(keyboard_configuration, "USER_KEYBOARD", user)
    monkeypatch.setattr(keyboard_configuration, "STOCK_KEYBOARD", stock)
    before = user.read_bytes()

    assert native_observation.observe_frontend(lifecycle.directory, timeout=10) == 1

    report = json.loads((lifecycle.directory / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    assert report["errors"] == [
        "Effective native keyboard start is not uniquely SPACE32"
    ]
    assert [item["path"] for item in report["captures"]] == [
        "frontend-ready.png",
    ]
    assert "keyboard_source" not in report
    assert user.read_bytes() == before
    assert lifecycle.children == []


@contextmanager
def keyboard_peer() -> Iterator[tuple[Path, list[str]]]:
    """Own a short-path Unix peer modeling root replies, never kernel input."""
    phases: list[str] = []
    errors: list[Exception] = []

    def serve(listener: socket.socket) -> None:
        try:
            connection, _ = listener.accept()
            with connection, connection.makefile("rb") as source:
                for line in source:
                    phase = keyboard_client.parse_phase(line)
                    phases.append(phase)
                    reply = {
                        "schema": 1,
                        "phase": {"idle": "live", "withdraw": "withdrawn"}.get(
                            phase, phase
                        ),
                        "monotonic_ns": time.monotonic_ns(),
                    }
                    connection.sendall((json.dumps(reply) + "\n").encode())
        except (OSError, ValueError, RuntimeError) as error:
            errors.append(error)

    with (
        tempfile.TemporaryDirectory(prefix="nf-") as directory,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener,
    ):
        control = Path(directory) / "keyboard.sock"
        listener.bind(str(control))
        listener.listen(1)
        listener.settimeout(5)
        worker = threading.Thread(target=serve, args=(listener,))
        worker.start()
        try:
            yield control, phases
        finally:
            worker.join(timeout=6)
            control.unlink()
        assert not worker.is_alive()
        assert errors == []


@pytest.mark.parametrize(
    "failure", ["second-client", "x11-fallback", "x11-window-absent"]
)
def test_one_keyboard_cycle_survives_later_consumer_failure(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Retain real client phases and PNGs when a later NoCore consumer refuses.

    The Unix peer models root input observations, not kernel input or shortcut
    UI acceptance. The observer's process, capture, configuration and client
    protocol paths remain real.
    """
    lifecycle = frontend_lifecycle
    lifecycle.fault = failure
    stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/full")
    stock = lifecycle.directory / "stock-input.xml"
    stock.write_text(
        '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
        'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
        "</inputConfig></inputList>"
    )
    original_client = keyboard_client.KeyboardClient

    monkeypatch.setenv("GOW_NATIVE_KEYBOARD", "key-menu-once")
    monkeypatch.setattr(
        keyboard_configuration, "USER_KEYBOARD", lifecycle.directory / "absent.xml"
    )
    monkeypatch.setattr(keyboard_configuration, "STOCK_KEYBOARD", stock)
    with keyboard_peer() as (control, phases):

        def client(*, deadline: float) -> keyboard_client.KeyboardClient:
            return original_client(control, deadline=deadline)

        monkeypatch.setattr(keyboard_client, "KeyboardClient", client)
        assert native_observation.observe_frontend(lifecycle.directory, timeout=3) == 1
    assert phases == ["idle", "down", "up", "withdraw"]
    report = json.loads((lifecycle.directory / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    expected_error = {
        "second-client": "FileNotFoundError",
        "x11-fallback": "Stock menu context/rendering readiness deadline expired",
        "x11-window-absent": "Native X11 consumer active window deadline expired",
    }[failure]
    assert report["errors"] == [expected_error]
    assert report["keyboard_source"]["status"] == "observed"
    assert report["keyboard_source"]["shortcut_transition"] == "pending-visual-review"
    assert report["keyboard_source"]["visual_review"] == "pending"
    challenge = report["keyboard_source"]
    snapshots = challenge["phases"]
    assert [phase["phase"] for phase in snapshots] == [
        "live",
        "down",
        "up",
        "withdrawn",
    ]
    assert (
        challenge["before"]["captured_monotonic_ns"]
        < snapshots[1]["monotonic_ns"]
        <= snapshots[2]["monotonic_ns"]
        < challenge["after"][0]["captured_monotonic_ns"]
        < challenge["after"][1]["captured_monotonic_ns"]
        < snapshots[3]["monotonic_ns"]
    )
    assert [capture["path"] for capture in report["captures"]] == [
        "frontend-ready.png",
        "frontend-keyboard-before.png",
        "frontend-keyboard-after-1.png",
        "frontend-keyboard-after-2.png",
        "retroarch-wayland.png",
    ]
    for capture in report["captures"]:
        assert (lifecycle.directory / capture["path"]).read_bytes() == (
            lifecycle.pixels.getvalue()
        )
    assert [consumer["display_protocol"] for consumer in report["consumers"]] == [
        "wayland"
    ]
    assert "returned_frontend" not in report
    lifecycle.assert_started_menus_closed()
