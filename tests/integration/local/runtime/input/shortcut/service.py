"""Keep the real shortcut service, helper handshake and cleanup in one lifetime."""

import json
import os
import select
import subprocess
import sys
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

import batocera_gow.runtime.input.shortcut.completion as input_shortcut_completion
import batocera_gow.runtime.input.shortcut.generation as input_shortcut_generation
import batocera_gow.runtime.input.shortcut.service as input_shortcut_service
import batocera_gow.runtime.input.shortcut.target as input_shortcut_target
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import node_identity
from tests.integration.local.runtime.input.shortcut.fixtures import (
    FinalFixture,
    ProtocolKernel,
    ProtocolProcesses,
    reap,
    run_client,
)


@contextmanager
def protocol_service(  # noqa: C901, PLR0915 - keep the owned service, consumer handshake and cleanup in one fixture lifetime.
    root: Path, mode: str
) -> Iterator[
    tuple[
        input_shortcut_service.StockShortcutService,
        FinalFixture,
        ProtocolKernel,
        ProtocolProcesses,
    ]
]:
    """Run real service/generation/helper code, modeling only external input APIs."""
    directory = root / "stock"
    directory.mkdir(mode=0o700)
    stock_model.prepare(directory)
    (directory / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
    os.chown(directory, 1000, 1000)
    for path in directory.iterdir():
        os.chown(path, 1000, 1000)
    kernel, processes = ProtocolKernel(directory), ProtocolProcesses(directory, mode)
    final = FinalFixture(root / "final")
    consumer = subprocess.Popen(  # noqa: S603 - fixed confined fixture module and owned directory.
        [
            sys.executable,
            "-m",
            "tests.integration.local.runtime.input.shortcut.executable_fixtures.consumer",
            str(directory),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert consumer.stdin is not None
    assert consumer.stdout is not None
    assert select.select([consumer.stdout], [], [], 5)[0]
    assert consumer.stdout.readline() == b"ready\n"
    announced: set[int] = set()

    def duplicate(actor: OwnedProcess, number: int) -> int:
        return os.open(f"/proc/{actor.pid}/fd/{number}", os.O_RDONLY | os.O_CLOEXEC)

    def bits(descriptor: int, request: int, size: int) -> list[int]:
        del size
        if descriptor == final.reader:
            if request == 0x80804521:
                return [57]
            if request == 0x80804522:
                return [0, 1, 8]
            return []
        return [57] if request == 0x80804521 and mode == "parent-usable" else []

    def details(
        generation: input_shortcut_generation.StockShortcutGeneration,
    ) -> dict[str, object]:
        live = generation.child is not None and generation.child.poll() is None
        if (
            generation.route.completion_listener is not None
            and generation.route.completion_token not in announced
        ):
            assert consumer.stdin is not None
            assert consumer.stdout is not None
            consumer.stdin.write(
                json.dumps(
                    {
                        "root": str(root),
                        "route": json.loads(
                            (root / "shortcut-ordinary.json").read_bytes()
                        ),
                    }
                ).encode()
                + b"\n"
            )
            consumer.stdin.flush()
            assert select.select([consumer.stdout], [], [], 3)[0]
            assert consumer.stdout.readline() == b"connected\n"
            announced.add(generation.route.completion_token)
        return {
            "context": ["libretro", {}],
            "mappings": [[["/dev/input/event91"], [{}, {}]]]
            if live and mode == "parent-usable"
            else [],
        }

    with (
        pytest.MonkeyPatch.context() as patch,
        closing(OwnedProcess(os.getpid())) as compositor,
        closing(OwnedProcess(consumer.pid)) as final_process,
        (root / "final").open("rb") as final_reader,
    ):
        final.process = final_process
        final.reader = final_reader.fileno()
        final.number = final.reader
        final.sysname = "input-local-final"
        if final.node is None:
            message = "Ordinary final backing node is absent"
            raise RuntimeError(message)
        final.node.identity = node_identity(final.path.stat())
        patch.setattr(os, "mknod", kernel.mknod)
        patch.setattr(os, "stat", kernel.stat)
        patch.setattr(input_shortcut_generation, "EventNode", kernel.node_type())
        patch.setattr(input_shortcut_target, "UdevPublisher", kernel.publisher_type())
        patch.setattr(
            input_shortcut_generation,
            "open_udev_monitor",
            lambda: SimpleNamespace(
                poll=lambda **_: SimpleNamespace(
                    action=kernel.notifications[-1], device_node="/dev/input/event91"
                )
            ),
        )
        patch.setattr(input_shortcut_generation, "sysname", lambda _: "input91")
        patch.setattr(
            input_shortcut_generation,
            "device_identity",
            lambda _: ("event91", os.makedev(13, 91)),
        )
        patch.setattr(
            input_shortcut_generation, "final_input_descriptors", lambda *_: [1]
        )
        patch.setattr(input_shortcut_generation, "read_ioctl_bits", bits)
        patch.setattr(input_shortcut_target, "read_ioctl_bits", bits)
        patch.setattr(input_shortcut_completion, "read_ioctl_bits", bits)
        patch.setattr(input_shortcut_generation, "subprocess", processes)
        patch.setattr(input_shortcut_service, "subprocess", processes)
        patch.setattr(OwnedProcess, "duplicate", duplicate)
        patch.setattr(
            input_shortcut_generation.StockShortcutGeneration, "stock_details", details
        )
        service = input_shortcut_service.StockShortcutService(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env=dict(
                os.environ, DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + str(root / "bus")
            ),
            final=final,
            compositor=compositor,
            check=lambda: None,
        )
        try:
            yield service, final, kernel, processes
        finally:
            try:
                service.close()
            finally:
                with ExitStack() as cleanup:
                    for process in processes.children:
                        cleanup.callback(reap, process, check=False)
                    if consumer.stdin is not None:
                        consumer.stdin.close()
                        consumer.stdin = None
                    cleanup.callback(reap, consumer)


def drive(service: input_shortcut_service.StockShortcutService, operation: str) -> None:
    """Deliver one actual confined CLI request and reap its process."""
    child = run_client(
        service.path, json.dumps({"command": operation}).encode(), "confined"
    )
    try:
        if not select.select([service.listener], [], [], 5)[0]:
            raise TimeoutError(operation)
        service.tick()
    finally:
        reap(child)
