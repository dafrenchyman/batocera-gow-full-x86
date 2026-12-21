"""Own runtime process groups independently of either display integration."""

import math
import os
import signal
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import FrameType
from typing import Protocol, TextIO


class ProcessFactory(Protocol):
    """Create a new owned binary-mode process group without owning its streams."""

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Start the supplied argv with explicit descriptor inheritance."""
        ...


def launch_process(  # noqa: PLR0913 - explicit Popen command, environment and borrowed descriptor parameters.
    command: Sequence[str],
    *,
    env: Mapping[str, str] | None,
    stdout: TextIO | int | None,
    stderr: int | None,
    pass_fds: Sequence[int],
    stdin: int | None = None,
) -> subprocess.Popen[bytes]:
    """Launch approved runtime argv in its own group, borrowing passed streams."""
    return subprocess.Popen(  # noqa: S603  # Runtime command selection is explicit.
        command,
        env=env,
        start_new_session=True,
        stdin=stdin,
        stdout=stdout,
        stderr=stderr,
        pass_fds=pass_fds,
    )


def unreaped_child_identity(process: subprocess.Popen[bytes]) -> tuple[int, int]:
    """Read this owned child's identity before its sole wait can release the PID.

    An exited, unreaped child still has immutable procfs start ticks. Unlike
    live actor admission, this receipt must accept that child's zombie state.
    The caller must own this Popen child and must not have polled or waited it.
    """
    value = Path(f"/proc/{process.pid}/stat").read_text(encoding="utf-8")
    try:
        leader, separator, tail = value.rpartition(") ")
        fields = tail.split()
        parent, start = int(fields[1]), int(fields[19])
    except (IndexError, ValueError) as error:
        message = "Cannot establish owned child identity"
        raise ProcessLookupError(message) from error
    if (
        not separator
        or not leader.startswith(f"{process.pid} (")
        or parent != os.getpid()
        or start <= 0
    ):
        message = "Owned child identity changed"
        raise ProcessLookupError(message)
    return parent, start


class ProcessSupervisor:
    """Own only processes it starts and borrow its factory, clock and sleeper."""

    def __init__(
        self,
        process_factory: ProcessFactory,
        monotonic: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        """Configure process creation and timing without allocating resources."""
        self.children: list[subprocess.Popen[bytes]] = []
        self.stopping: bool = False
        self.signal_number: int | None = None
        self._process_factory: ProcessFactory = process_factory
        self._monotonic: Callable[[], float] = monotonic
        self._sleep: Callable[[float], None] = sleep
        self._handlers: dict[
            signal.Signals, Callable[[int, FrameType | None], object] | int | None
        ] = {}

    def signal(self, number: int, frame: FrameType | None) -> None:
        """Record a termination request for the normal owned-child cleanup."""
        del frame
        if not self.stopping:
            self.signal_number = number
        self.stopping = True

    def install_signals(self) -> None:
        """Temporarily handle TERM/INT, retaining the caller's handlers."""
        for number in (signal.SIGTERM, signal.SIGINT):
            if number not in self._handlers:
                self._handlers[number] = signal.getsignal(number)
            signal.signal(number, self.signal)

    def spawn(
        self,
        command: Sequence[str],
        env: Mapping[str, str] | None = None,
        *,
        stdout: TextIO | int | None = None,
        stderr: int | None = None,
        pass_fds: Sequence[int] = (),
    ) -> subprocess.Popen[bytes]:
        """Start and own one process group; supplied file objects stay borrowed."""
        self.check(())
        child = self._process_factory(
            command,
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.children.append(child)
        return child

    def check(self, children: Sequence[subprocess.Popen[bytes]]) -> None:
        """Refuse cancellation or an exited required session dependency."""
        if self.stopping:
            raise InterruptedError(128 + (self.signal_number or signal.SIGTERM))
        for child in children:
            if child.poll() is not None:
                message = "required process exited: " + str(child.args)
                raise RuntimeError(message)

    def close(self, grace: float = 3) -> None:
        """Stop every owned group, reap it and restore borrowed signal handlers.

        Cleanup continues across individual process failures. Only container PID
        one reaps adopted descendants; ordinary callers retain unrelated children.
        """
        errors: list[Exception] = []
        try:
            self._signal_groups(self.signal_number or signal.SIGTERM, errors)
            deadline = self._monotonic() + grace
            while self._monotonic() < deadline:
                if all(child.poll() is not None for child in self.children):
                    break
                self._sleep(0.05)
            self._signal_groups(signal.SIGKILL, errors)
            self._wait_owned(errors)
            self._reap_adopted()
        finally:
            for number, handler in self._handlers.items():
                signal.signal(number, handler)
            self._handlers.clear()
        if errors:
            message = "owned process cleanup failed"
            raise ExceptionGroup(message, errors)

    def _signal_groups(self, number: int, errors: list[Exception]) -> None:
        """Attempt every owned group even if one signal operation fails."""
        for child in self.children:
            try:
                os.killpg(child.pid, number)
            except ProcessLookupError:
                pass
            except OSError as error:
                errors.append(error)

    def _wait_owned(self, errors: list[Exception]) -> None:
        """Reap owned leaders without abandoning siblings after a wait failure."""
        for child in self.children:
            try:
                child.wait()
            except (OSError, subprocess.SubprocessError) as error:
                errors.append(error)
        self.children.clear()

    @staticmethod
    def _reap_adopted() -> None:
        """Reap adopted descendants only when acting as container PID one."""
        if os.getpid() != 1:
            return
        while True:
            try:
                pid, _ = os.waitpid(-1, os.WNOHANG)
                if pid == 0:
                    break
            except ChildProcessError:
                break

    def wait_child(
        self, child: subprocess.Popen[bytes], *, timeout: float | None = None
    ) -> int:
        """Wait for an owned child with cancellation and one original deadline.

        Args:
            child: A child returned by this supervisor's spawn.
            timeout: Optional seconds from entry, never reset while polling.

        Raises:
            InterruptedError: If TERM/INT was requested, even at child completion.
            subprocess.TimeoutExpired: If the original wait deadline expires.
            ValueError: If this supervisor does not own the child.
        """
        if child not in self.children:
            message = "Cannot wait for an unowned child"
            raise ValueError(message)
        if timeout is not None and (not math.isfinite(timeout) or timeout < 0):
            message = "Owned child timeout must be finite and nonnegative"
            raise ValueError(message)
        deadline = None if timeout is None else self._monotonic() + timeout
        while True:
            self.check(())
            status = child.poll()
            if status is not None:
                self.check(())
                return status
            remaining = None if deadline is None else deadline - self._monotonic()
            if timeout is not None and remaining is not None and remaining <= 0:
                raise subprocess.TimeoutExpired(child.args, timeout)
            self._sleep(0.05 if remaining is None else min(0.05, remaining))

    def run_child(
        self, command: Sequence[str], env: Mapping[str, str] | None = None
    ) -> int:
        """Wait for one owned child while honoring termination requests."""
        return self.wait_child(self.spawn(command, env))
