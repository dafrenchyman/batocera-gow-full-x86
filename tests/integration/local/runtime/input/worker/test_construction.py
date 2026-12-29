"""Exercise complete modeled stock lifecycle without creating real input devices."""

import errno
import os
import socket

import pytest

import batocera_gow.runtime.input.worker.lifecycle as input_worker_lifecycle
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model
from tests.integration.local.runtime.input.worker.fixtures import (
    admit_target,
)


def test_fresh_stock_constructor_runs_once_and_neutralizes_before_destroy(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual source/target/controller paths survive until ordered release."""
    owner, evdev, stock, parent, log = generation
    original = evdev.UInput
    owner.construct()
    admit_target(owner, monkeypatch)
    assert evdev.UInput == original
    assert stock_model.receive(parent) == {
        "phase": "creating",
        "events": {"2": [0, 1, 8], "1": [57]},
        "name": "evmapy",
    }
    assert len(evdev.calls) == 1
    events, name, path = evdev.calls[0]
    assert events is stock.events
    assert name == "evmapy"
    assert path == f"/proc/self/fd/{owner.directory}/uinput"
    mux = stock.constructed
    assert mux is not None
    with pytest.raises(stock_model.Terminated):
        mux.run_turn()
    owner.close()
    assert mux.is_neutral()
    assert log == [
        "create",
        "stock-run",
        "active-keys",
        "write:1:30:0",
        "write:1:57:0",
        "syn",
        "controller-close",
        "source-close",
        "reader-close",
        "creator-close",
    ]
    assert not (stock.directory / "evmapy.socket").exists()
    # Fixture finalization repeats close only to prove it is harmless.
    owner.mux = None
    owner.target = None


@pytest.mark.parametrize("failure", ["repeat", "partial"])
def test_factory_restored_and_returned_target_closed_on_partial_construction(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
    failure: str,
) -> None:
    """Neither constructor exceptions nor repeated requests retain the adapter."""
    owner, evdev, stock, _, log = generation
    original = evdev.UInput
    setattr(stock, failure, True)
    with pytest.raises(RuntimeError):
        owner.construct()
    assert evdev.UInput == original
    assert len(evdev.calls) == 1
    owner.close()
    assert log[-2:] == ["reader-close", "creator-close"]
    assert len(stock.failed_descriptors) == 2
    for descriptor in stock.failed_descriptors:
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
            os.fstat(descriptor)
    assert not (stock.directory / "evmapy.socket").exists()
    owner.target = None


@pytest.mark.parametrize(
    ("sources", "expected"), [(False, "inactive-no-output"), (True, "action-only")]
)
def test_no_target_is_honest_only_without_requested_outputs(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
    *,
    sources: bool,
    expected: str,
) -> None:
    """Stock's caught UInput error never manufactures kernel success."""
    owner, evdev, stock, _, _ = generation
    evdev.fail = True
    stock.events = {1: [], 2: []}
    stock.sources = sources
    owner.construct()
    mux = stock.constructed
    assert mux is not None
    for source in mux.devices:
        source.keys = {"key": {}, "rel": {}}
    receipt = owner.receipt((0, 0, 0))
    assert receipt["output"] == expected
    assert receipt["creator"] is None
    assert receipt["sysname"] is None
    assert receipt["node"] is None
    assert receipt["events"] == {"1": [], "2": []}


def test_configured_output_warn_is_not_ready(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
) -> None:
    """A caught constructor error cannot claim configured output readiness."""
    owner, evdev, _, _, _ = generation
    evdev.fail = True
    owner.construct()
    with pytest.raises(RuntimeError, match="without a required shortcut target"):
        owner.receipt((0, 0, 0))


def test_admitted_source_union_must_match_constructor_request(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
) -> None:
    """Reject changed live source mappings rather than trust the constructor union."""
    owner, _, stock, _, _ = generation
    owner.construct()
    mux = stock.constructed
    assert mux is not None
    mux.devices[0].keys["key"]["KEY_UNKNOWN"] = True
    # A changed actual mapping with a known code cannot be ignored.
    stock.evdev.ecodes.ecodes["KEY_UNKNOWN"] = 31
    with pytest.raises(RuntimeError, match="union changed"):
        owner.receipt((0, 0, 0))


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "foreign-inode",
        "foreign-path",
        "capabilities",
        "missing-reader",
        "wrong-grant",
    ],
)
def test_actual_target_is_corroborated_not_same_name_ready(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Modeled kernel boundary exercises identity and exact output rules."""
    owner, _, _, _, _ = generation
    owner.construct()
    target = owner.target
    assert isinstance(target, stock_model.Target)
    reader = target.device
    assert isinstance(reader, stock_model.Device)
    if fault == "foreign-path":
        reader.path = "/dev/input/event92"
    if fault == "capabilities":
        reader.events[1].append(31)
    if fault == "missing-reader":
        target.device = None
    view = stock_model.KernelView(target, foreign=fault == "foreign-inode")
    info = view.fstat(target.fd)
    grant = (info.st_dev, info.st_ino, info.st_rdev)
    if fault == "wrong-grant":
        grant = (info.st_dev, info.st_ino + 1, info.st_rdev)
    with monkeypatch.context() as kernel:
        kernel.setattr(input_worker_lifecycle, "os", view)
        kernel.setattr(input_worker_lifecycle, "sysname", lambda _: "input91")
        kernel.setattr(
            input_worker_lifecycle,
            "device_identity",
            lambda _: ("event91", os.makedev(13, 91)),
        )
        if fault == "none":
            receipt = owner.receipt(grant)
            assert receipt["output"] == "usable"
            assert receipt["sysname"] == "input91"
            assert receipt["node"] == "/dev/input/event91"
            assert receipt["devt"] == os.makedev(13, 91)
        else:
            with pytest.raises(RuntimeError):
                owner.receipt(grant)
    target.device = reader
