"""Exercise public lifecycle requests around modeled process/kernel boundaries.

Files, FD identities and independent receipt publication are real. Only the
external stock process table, input device and netlink operations are modeled;
these tests do not qualify a native route or execute a privileged notification.
"""

import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

import batocera_gow.runtime.input.lifecycle as input_lifecycle
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.runtime.input.lifecycle.fixtures import (
    Final,
    Monitor,
    Process,
    start_and_pin,
)

V44 = ImageSelection("44", "v3", "stock-labwc")


def test_actual_stop_requires_death_reset_and_same_fd_and_publishes_independent_receipt(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
) -> None:
    """Only the genuine post-exit stock callback can cause exactly one CHANGE."""
    owner, final, commands, _monitor = service
    args = start_and_pin(owner, commands)
    Process.alive.remove(400)
    receipt = owner.event(Process(300), args)
    assert receipt["status"] == "passed"
    assert receipt["emulator_exited"] is True
    assert receipt["default_context_reset"] is True
    assert receipt["baseline_context"] == ["emulationstation", {"exit": [1]}]
    assert receipt["reset_context"] == receipt["baseline_context"]
    assert receipt["device_before"] == receipt["device_after"]
    assert receipt["admission_before"] == receipt["admission_after"]
    assert receipt["metadata_change"] is True
    assert receipt["independent"] is True
    assert receipt["stock_dispatched"] is True
    duration = receipt["request_seconds"]
    assert isinstance(duration, float)
    assert 0 <= duration <= 4
    assert final.publisher.notifications == ["change"]
    recorded = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert recorded == receipt
    owner.state()
    owner.state()
    assert final.publisher.notifications == ["change"]
    with pytest.raises(PermissionError, match="already consumed"):
        owner.event(Process(300), args)
    assert final.publisher.notifications == ["change"]


def test_production_start_tick_stop_needs_no_probe_or_observer_registration(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real hook establishes baseline and ordinary service tick pins the child."""
    owner, final, commands, _monitor = service
    arguments = commands[300][2:]
    owner.event(Process(300), arguments)
    assert owner.emulator is None
    original = Path.iterdir

    def processes(path: Path) -> Iterator[Path]:
        if path == Path("/proc"):
            return iter([Path("/proc/400")])
        return original(path)

    monkeypatch.setattr(Path, "iterdir", processes)
    owner.tick()
    assert owner.emulator_identity is not None
    assert owner.emulator_identity["pid"] == 400
    Process.alive.remove(400)
    arguments = ["gameStop", *arguments[1:]]
    commands[300] = [*commands[300][:2], *arguments]
    receipt = owner.event(Process(300), arguments)
    assert receipt["status"] == "passed"
    assert receipt["emulator_exited"] is True
    assert receipt["default_context_reset"] is True
    assert final.publisher.notifications == ["change"]


@pytest.mark.parametrize(
    "failure",
    [
        "live-emulator",
        "changed-device",
        "refused-request",
        "wrong-arguments",
        "missing-admission",
        "wrong-launcher",
        "context-not-reset",
        "changed-fd",
    ],
)
def test_refused_lifecycle_never_emits_success_or_wakes_from_observation(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stock ignoring a callback's error cannot manufacture a successful receipt."""
    owner, final, commands, _monitor = service
    args = start_and_pin(owner, commands)
    if failure != "live-emulator":
        Process.alive.remove(400)
    if failure == "changed-device":
        owner.device = {"foreign": True}
    elif failure == "refused-request":
        final.publisher.refused = True
    elif failure == "wrong-arguments":
        args[-1] = "/unowned.libretro"
    elif failure == "missing-admission":
        owner.hook["effective_executable"] = False
    elif failure == "wrong-launcher":
        commands[200][-1] = "/another.libretro"
    elif failure == "context-not-reset":
        monkeypatch.setattr(
            input_lifecycle,
            "stock_details",
            lambda *_args, **_kwargs: {"context": ["retroarch", {"exit": [42, 1]}]},
        )
    elif failure == "changed-fd":
        owner.admission = [{"fd": 999, "node_identity": [1, 2, 3]}]
    with pytest.raises((PermissionError, RuntimeError, ValueError)):
        owner.event(Process(300), args)
    assert final.publisher.notifications == []
    recorded = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert recorded["status"] != "passed"


def test_later_state_reads_reject_final_node_replacement(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
) -> None:
    """Earlier readiness never masks later device loss or changed input admission."""
    owner, final, commands, _monitor = service
    start_and_pin(owner, commands)
    assert owner.state()["device"]
    assert final.node is not None
    replacement = owner.root / "replacement"
    replacement.write_bytes(b"foreign final")
    replacement.replace(final.node.path)
    with pytest.raises(RuntimeError, match="same final"):
        owner.state()
    assert final.publisher.notifications == []


def test_missing_independent_change_observation_fails_even_after_sender_success(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A successful sender is not an independently observed metadata callback."""
    owner, final, commands, monitor = service
    args = start_and_pin(owner, commands)
    Process.alive.remove(400)
    monitor.missing = True
    ticks = iter(index / 10 for index in range(1000))
    monkeypatch.setattr(time, "monotonic", lambda: next(ticks))
    with pytest.raises(TimeoutError, match="CHANGE observation missing"):
        owner.event(Process(300), args)
    assert final.publisher.notifications == ["change"]
    receipt = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert receipt["status"] == "failed"
    assert receipt["metadata_change"] is False


def test_held_final_keyboard_refuses_metadata_change_within_existing_bound(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The callback waits for real neutral input rather than manufacturing release."""
    owner, final, commands, _monitor = service
    args = start_and_pin(owner, commands)
    Process.alive.remove(400)
    ticks = iter(index / 10 for index in range(1000))
    monkeypatch.setattr(time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(input_lifecycle, "read_ioctl_bits", lambda **_kwargs: [42])
    with pytest.raises(TimeoutError, match="remained held"):
        owner.event(Process(300), args)
    assert final.publisher.notifications == []
    receipt = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert receipt["status"] == "failed"
    assert receipt["metadata_change"] is False
