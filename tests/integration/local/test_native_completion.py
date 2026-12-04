"""Exercise graceful source retirement through the existing generation lifecycle."""

import importlib.util
import os
import signal
import socket
import subprocess
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from pathlib import Path
from typing import cast, override

import pytest

from batocera_gow.runtime import stock_shortcut_service as shortcut
from batocera_gow.runtime.input_transport import OwnedProcess, Source


class Final(Source):
    """Model only kernel identity while retaining the real process pin."""

    @override
    def valid(self) -> bool:
        return self.process.valid()

    @override
    def summary(self) -> dict[str, object]:
        return {"pid": self.process.pid, "identity": "same-final"}


class Producer:
    """A recording child boundary which cannot retire before root authorization."""

    pid = 987654321

    def __init__(self, channel: socket.socket, token: int) -> None:
        """Retain the producer control channel and destruction observation."""
        self.channel, self.token = channel, token
        self.stopping = threading.Event()
        self.destroyed = threading.Event()
        self.returncode: int | None = None
        self.thread = threading.Thread(target=self.run)
        self.thread.start()

    def run(self) -> None:
        """Respond to root stop without destroying the queued event source."""
        try:
            request = shortcut.packet(self.channel)
            assert request == {"command": "stop", "token": self.token}
            self.stopping.set()
            shortcut.send_packet(
                self.channel, {"phase": "draining", "token": self.token}
            )
            response = shortcut.packet(self.channel)
            assert response["command"] in ("retire", "abort")
            self.returncode = 0 if response["command"] == "retire" else 1
        except (OSError, RuntimeError, ValueError):
            self.returncode = 1
        finally:
            self.destroyed.set()

    def wait(self, timeout: float) -> int:
        """Expose the same bounded wait contract as the owned child process."""
        if not self.destroyed.wait(timeout):
            command = "owned recording producer"
            raise subprocess.TimeoutExpired(command, timeout)
        assert self.returncode is not None
        return self.returncode

    def signal(self, number: int) -> None:
        """Model only signals directed at this exact recording child."""
        assert number in (signal.SIGTERM, signal.SIGKILL)
        # Old graceful close destroys the producer before consumer completion.
        if number == signal.SIGTERM:
            self.returncode = 0
            self.destroyed.set()
            self.channel.shutdown(socket.SHUT_RDWR)


def generation_type() -> type[shortcut.StockShortcutGeneration]:
    """Allow the coordinator's RED run to consume frozen, unmodified source221."""
    baseline = os.environ.get("GOW_COMPLETION_BASELINE")
    if baseline is None:
        return shortcut.StockShortcutGeneration
    path = Path(baseline) / "stock_shortcut_service.py"
    specification = importlib.util.spec_from_file_location(
        "batocera_gow.runtime._completion_baseline", path
    )
    assert specification is not None
    assert specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return cast(
        "type[shortcut.StockShortcutGeneration]", module.StockShortcutGeneration
    )


@contextmanager
def owned_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[shortcut.StockShortcutGeneration, Producer, socket.socket]]:
    """Keep real socket/FD lifetimes and replace only external kernel/process IO."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    receiver, consumer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    child.settimeout(3)
    with parent, child, receiver, consumer, closing(OwnedProcess(os.getpid())) as pin:
        final = object.__new__(Final)
        final.process = pin
        final.reader = None
        owner = generation_type()(
            root=tmp_path,
            uid=os.getuid(),
            gid=os.getgid(),
            groups=[],
            env={},
            final=final,
            compositor=pin,
            check=lambda: None,
            generation=7,
        )
        # These are external resources normally supplied by start's platform
        # construction. The public close implementation remains unchanged.
        owner.channel = parent
        owner.running = True
        owner.completion_token = 9021
        owner.completion_peer = receiver
        producer = Producer(child, 9021)
        monkeypatch.setattr(owner, "child", producer)
        monkeypatch.setattr(
            owner, "_target_live", lambda: not producer.destroyed.is_set()
        )
        monkeypatch.setattr(os, "killpg", lambda _pid, number: producer.signal(number))
        try:
            yield owner, producer, consumer
        finally:
            with suppress(OSError):
                child.shutdown(socket.SHUT_RDWR)
            producer.thread.join(timeout=3)
            assert not producer.thread.is_alive()


def test_graceful_retirement_waits_for_actual_consumer_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither queued release nor a popped activation permits early destruction."""
    with owned_generation(tmp_path, monkeypatch) as (owner, producer, consumer):
        errors: list[BaseException] = []
        finished = threading.Event()

        def retire() -> None:
            """Retain any real lifecycle failure for the caller's assertion."""
            try:
                owner.close()
            except BaseException as error:  # noqa: BLE001 - retain errors from the owned thread for the assertion.
                errors.append(error)
            finally:
                finished.set()

        thread = threading.Thread(target=retire)
        thread.start()
        try:
            assert producer.stopping.wait(1) or finished.is_set()
            assert not producer.destroyed.is_set()
            assert not finished.is_set()
            # This receipt is the external stock-consumer boundary. Original
            # method regressions independently prove when it may be emitted.
            shortcut.send_packet(
                consumer, {"phase": "drained", "generation": 7, "token": 9021}
            )
            assert finished.wait(3)
            assert errors == []
            assert producer.destroyed.is_set()
            assert owner.cleanup_receipt["completion"] == {
                "phase": "drained",
                "generation": 7,
                "token": 9021,
            }
        finally:
            consumer.close()
            thread.join(timeout=3)
        assert not thread.is_alive()


@pytest.mark.parametrize("failure", ["dead", "stale", "wrong-token", "silent"])
def test_failed_consumer_completion_reports_failure_after_owned_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """EOF and a foreign generation/token never authorize successful retirement."""
    with owned_generation(tmp_path, monkeypatch) as (owner, producer, consumer):
        if failure == "dead":
            consumer.close()
        elif failure != "silent":
            shortcut.send_packet(
                consumer,
                {
                    "phase": "drained",
                    "generation": 6 if failure == "stale" else 7,
                    "token": 9020 if failure == "wrong-token" else 9021,
                },
            )
        with pytest.raises(ExceptionGroup, match="generation cleanup failed"):
            owner.close()
        assert producer.destroyed.is_set()
        assert producer.returncode == 1
        assert owner.channel is None
        assert owner.completion_peer is None
        assert "completion" not in owner.cleanup_receipt
