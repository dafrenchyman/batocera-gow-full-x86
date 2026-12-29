"""Run the fixed child protocol with modeled stock and kernel boundaries.

Parent-integration modes use real permanent numeric confinement. Other helper
tests model credentials. No input device is created; packets, TERM, parent EOF,
grant revocation and descriptor sealing remain real.
"""

import os
import select
import signal
import socket
import stat
import sys
from pathlib import Path

import pytest
from coverage import Coverage

import batocera_gow.runtime.input.worker.lifecycle as input_worker_lifecycle
import batocera_gow.runtime.input.worker.prepared as input_worker_prepared
import batocera_gow.runtime.input.worker.stock as input_worker_stock
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model
from batocera_gow.runtime.input.confinement import (
    attest_service_confinement,
    confine_service,
)


class Importer:
    """Require confinement before either stock module is requested."""

    def __init__(
        self, evdev: stock_model.Evdev, stock: stock_model.Stock, log: list[str]
    ) -> None:
        """Retain explicit stock models and an observable authority flag."""
        self.evdev = evdev
        self.stock = stock
        self.log = log
        self.confined = False

    def import_module(self, name: str) -> object:
        """Refuse construction/import before modeled confinement."""
        if not self.confined:
            message = "stock import preceded confinement"
            raise AssertionError(message)
        self.log.append("import:" + name)
        if name == "evdev":
            return self.evdev
        if name == "evmapy.multiplexer":
            return self.stock
        raise AssertionError(name)


def clear() -> None:
    """Use the real confined clear consumer against this fixture's directory."""
    input_worker_prepared.CONFIGURATION = Path(sys.argv.pop())
    input_worker_stock.main()


def main() -> None:  # noqa: C901, PLR0915 - isolated fixture sets all stock/confinement seams before running the real protocol.
    """Execute one app-authority model through production run_child."""
    if sys.argv[1] == "clear":
        clear()
        return
    channel_fd, directory_fd = int(sys.argv[1]), int(sys.argv[2])
    directory = Path(sys.argv[3])
    outcome = Path(sys.argv[4])
    log: list[str] = []
    evdev = stock_model.Evdev(directory, log)
    mode = sys.argv[5] if len(sys.argv) > 5 else "run"
    real_credentials = mode.startswith("parent-")
    evdev.fail = not real_credentials or "no-target" in mode
    stock = stock_model.Stock(directory, evdev, log)
    stock.events = {
        1: [139]
        if mode == "parent-transport"
        else [57]
        if mode == "parent-usable"
        else [],
        2: [],
    }
    stock.sources = "inactive" not in mode
    stock.partial = mode == "partial"
    original_constructor = stock.Multiplexer

    def construct() -> stock_model.Mux:
        mux = original_constructor()
        for source in mux.devices:
            source.keys = {
                "key": (
                    {"KEY_MENU": True}
                    if mode == "parent-transport"
                    else {"KEY_SPACE": True}
                    if stock.events[1]
                    else {}
                ),
                "rel": {},
            }
        target = mux.target
        if target is not None and (device := target.device) is not None:
            device.events = {0: [0], **stock.events}
            device.keys = []
        if mode == "mutate":
            (directory / "event1.json").write_text(
                "changed during construction", encoding="utf-8"
            )
        return mux

    patches = pytest.MonkeyPatch()
    patches.setattr(stock, "Multiplexer", construct)
    importer = Importer(evdev, stock, log)
    patches.setattr(input_worker_prepared, "CONFIGURATION", directory)
    patches.setattr(input_worker_stock, "importlib", importer)

    if real_credentials:
        patches.setattr(input_worker_stock, "confine_service", confine_service)
    else:

        def confine(*, uid: int, gid: int, groups: list[int]) -> None:
            del uid, gid, groups
            importer.confined = True
            log.append("confine")

        def credentials(*, uid: int, gid: int, groups: list[int]) -> dict[str, object]:
            if not importer.confined:
                message = "credential receipt preceded confinement"
                raise AssertionError(message)
            return {"uid": uid, "gid": gid, "groups": groups, "modeled": True}

        patches.setattr(input_worker_stock, "confine_service", confine)
        patches.setattr(input_worker_stock, "attest_service_confinement", credentials)
    real_stat = os.stat

    def grant_stat(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes] | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        info = real_stat(path, dir_fd=dir_fd, follow_symlinks=follow_symlinks)
        if path == "uinput" and dir_fd is not None:
            values = list(info)
            values[0] = stat.S_IFCHR | 0o600
            values[4] = 1000
            return os.stat_result(values, {"st_rdev": os.makedev(10, 223)})
        return info

    patches.setattr(os, "stat", grant_stat)
    original_receipt = input_worker_lifecycle.StockLifecycle.receipt

    def receipt(
        lifecycle: input_worker_lifecycle.StockLifecycle, grant: tuple[int, int, int]
    ) -> dict[str, object]:
        if lifecycle.target is None:
            return original_receipt(lifecycle, grant)
        target = lifecycle.target
        if not isinstance(target, stock_model.Target):
            raise TypeError(type(target))
        with pytest.MonkeyPatch.context() as kernel:
            kernel.setattr(input_worker_lifecycle, "os", stock_model.KernelView(target))
            kernel.setattr(input_worker_lifecycle, "sysname", lambda _: "input91")
            kernel.setattr(
                input_worker_lifecycle,
                "device_identity",
                lambda _: ("event91", os.makedev(13, 91)),
            )
            return original_receipt(lifecycle, grant)

    patches.setattr(input_worker_lifecycle.StockLifecycle, "receipt", receipt)
    if real_credentials:
        # The actual confinement helper remains intact. Import order is observed
        # through the production credentials receipt, before the stock imports.
        def confined_credentials(
            *, uid: int, gid: int, groups: list[int]
        ) -> dict[str, object]:
            value = attest_service_confinement(uid=uid, gid=gid, groups=groups)
            importer.confined = True
            log.append("confine")
            return value

        patches.setattr(
            input_worker_stock, "attest_service_confinement", confined_credentials
        )

    def run(mux: stock_model.Mux) -> None:
        del mux
        log.append("stock-run")

        def terminate(number: int, frame: object) -> None:
            del number, frame
            raise stock_model.Terminated

        signal.signal(signal.SIGTERM, terminate)
        outcome.with_suffix(".running").write_text("stock-loop", encoding="utf-8")
        # Stock polls finitely for the model's active mouse state. An indefinite
        # pause can strand Python's TERM handler when the watcher gets the signal.
        poller = select.poll()
        while True:
            poller.poll(50)

    patches.setattr(stock_model.Mux, "run_turn", run)
    try:
        with socket.socket(fileno=channel_fd) as channel:
            try:
                input_worker_stock.run_child(
                    channel=channel,
                    directory=directory_fd,
                    uid=1000,
                    gid=1000,
                    groups=[1000],
                )
            except RuntimeError as error:
                outcome.with_suffix(".failure").write_text(
                    "\n".join([f"{type(error).__name__}: {error}", *log]),
                    encoding="utf-8",
                )
                raise
            finally:
                # Parent refusal cleanup sends TERM as soon as this socket closes.
                # Save application tracing while that real control lifetime is
                # still owned, before exit-time lazy SQLite initialization races
                # with the parent's reap. Keep collection active through exit.
                collector = Coverage.current()
                if collector is not None:
                    collector.save()
    finally:
        patches.undo()
        outcome.write_text("\n".join(log), encoding="utf-8")


if __name__ == "__main__":
    main()
