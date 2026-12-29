"""Exercise complete modeled stock lifecycle without creating real input devices."""

import errno
import os
import socket

import pytest

import batocera_gow.runtime.input.worker.interfaces as input_worker_interfaces
import batocera_gow.runtime.input.worker.lifecycle as input_worker_lifecycle
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model
from tests.integration.local.runtime.input.worker.fixtures import (
    admit_target,
)


@pytest.mark.parametrize("failed", [False, True])
def test_consumer_barrier_runs_after_neutralization_before_owned_destruction(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
    monkeypatch: pytest.MonkeyPatch,
    *,
    failed: bool,
) -> None:
    """A live source is retained for completion; failed completion still cleans."""
    owner, _evdev, stock, _parent, log = generation
    owner.construct()
    admit_target(owner, monkeypatch)
    target = owner.target
    assert target is not None

    def drain(actual: input_worker_interfaces.Target) -> None:
        assert actual is target
        assert actual.fd >= 0
        assert actual.device is not None
        assert actual.device.fd >= 0
        assert log[-3:] == ["write:1:30:0", "write:1:57:0", "syn"]
        log.append("consumer-handler-complete")
        if failed:
            message = "recording consumer did not complete"
            raise TimeoutError(message)

    if failed:
        with pytest.raises(ExceptionGroup, match="neutralization or cleanup failed"):
            owner.close(drain=drain)
    else:
        owner.close(drain=drain)
    assert log.index("consumer-handler-complete") < log.index("creator-close")
    assert log[-2:] == ["reader-close", "creator-close"]
    assert not (stock.directory / "evmapy.socket").exists()
    assert owner.target is None
    assert owner.mux is None


def test_socket_replacement_is_preserved_during_cleanup(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
) -> None:
    """Close the owned socket but preserve a later foreign pathname replacement."""
    owner, _, stock, _, _ = generation
    owner.construct()
    path = stock.directory / "evmapy.socket"
    path.unlink()
    path.write_text("foreign replacement", encoding="utf-8")
    owner.close()
    assert path.read_text(encoding="utf-8") == "foreign replacement"
    owner.mux = None
    owner.target = None


@pytest.mark.parametrize("failure", ["write", "syn"])
def test_failed_neutralization_still_closes_all_resources(
    generation: tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Release errors propagate after every independently owned descriptor closes."""
    owner, _, stock, _, log = generation
    owner.construct()
    admit_target(owner, monkeypatch)
    target = owner.target
    assert isinstance(target, stock_model.Target)

    mux = stock.constructed
    assert mux is not None
    reader = target.device
    assert reader is not None
    descriptors = [target.fd, reader.fd]
    descriptors.extend(mux.retained_descriptors())
    error = BrokenPipeError(errno.EPIPE, "modeled target disappeared")

    def disconnected_write(etype: int, code: int, value: int, /) -> None:
        del etype, code, value
        raise error

    def disconnected_syn() -> None:
        raise error

    if failure == "write":
        monkeypatch.setattr(target, "write", disconnected_write)
    else:
        monkeypatch.setattr(target, "syn", disconnected_syn)
    with pytest.raises(ExceptionGroup, match="neutralization or cleanup") as raised:
        owner.close()
    assert raised.value.exceptions == (error,)
    assert target.fd == -1
    assert log == [
        "create",
        "active-keys",
        *(["write:1:30:0", "write:1:57:0"] if failure == "syn" else []),
        "controller-close",
        "source-close",
        "reader-close",
        "creator-close",
    ]
    for descriptor in descriptors:
        try:
            os.fstat(descriptor)
        except OSError as closed:
            closed_errno = closed.errno
        else:
            pytest.fail("Owned descriptor remains open after cleanup")
        assert closed_errno == errno.EBADF
    assert not (stock.directory / "evmapy.socket").exists()
    owner.close()
