"""Exercise complete modeled stock lifecycle without creating real input devices."""

import os
import socket
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

import batocera_gow.runtime.input.worker.lifecycle as input_worker_lifecycle
import batocera_gow.runtime.input.worker.prepared as input_worker_prepared
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model


@pytest.fixture
def generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[
    tuple[
        input_worker_lifecycle.StockLifecycle,
        stock_model.Evdev,
        stock_model.Stock,
        socket.socket,
        list[str],
    ]
]:
    """Own real ordinary resources surrounding modeled stock construction."""
    stock_model.prepare(tmp_path)
    monkeypatch.setattr(input_worker_prepared, "CONFIGURATION", tmp_path)
    completion_path = tmp_path / "completion-events"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as completion:
        completion.bind(str(completion_path))
        try:
            with ExitStack() as resources:
                directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
                resources.callback(os.close, directory)
                parent, connection = socket.socketpair(
                    socket.AF_UNIX, socket.SOCK_SEQPACKET
                )
                resources.callback(connection.close)
                resources.callback(parent.close)
                parent.settimeout(1)
                log: list[str] = []
                owner, evdev, stock = stock_model.lifecycle(
                    directory=tmp_path,
                    channel=connection,
                    descriptor=directory,
                    log=log,
                )
                resources.callback(owner.close)
                yield owner, evdev, stock, parent, log
        finally:
            completion.close()
            completion_path.unlink()


def admit_target(
    owner: input_worker_lifecycle.StockLifecycle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Corroborate the modeled kernel target through the production receipt."""
    target = owner.target
    assert isinstance(target, stock_model.Target)
    view = stock_model.KernelView(target)
    info = view.fstat(target.fd)
    with monkeypatch.context() as kernel:
        kernel.setattr(input_worker_lifecycle, "os", view)
        kernel.setattr(input_worker_lifecycle, "sysname", lambda _: "input91")
        kernel.setattr(
            input_worker_lifecycle,
            "device_identity",
            lambda _: ("event91", os.makedev(13, 91)),
        )
        assert (
            owner.receipt((info.st_dev, info.st_ino, info.st_rdev))["output"]
            == "usable"
        )
