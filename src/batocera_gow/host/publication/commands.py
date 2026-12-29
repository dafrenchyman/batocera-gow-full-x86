"""Frozen command execution and bounded publication client settlement."""

import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.qualification.process import OwnedCommand, ProcessBoundaryError
from batocera_gow.host.remote_payload.json_data import Json

PUSH_TIMEOUT_SECONDS = 600
# Leave the existing two TERM and two KILL seconds, plus launcher/reaping time.
_PUSH_SETTLEMENT_SECONDS = 5


class DeliveryError(RuntimeError):
    """Report a nonsecret delivery failure without relaying external stderr."""


class _PushError(DeliveryError):
    """Preserve the local result without claiming daemon or registry settlement."""

    def __init__(self, reason: str, *, settled: bool = False) -> None:
        """Store only the fixed diagnosis and observed client-settlement flag."""
        detail = "owned clients settled" if settled else "client settlement unproved"
        super().__init__(f"{reason}; {detail}; daemon and registry effects unknown")
        self.evidence: dict[str, Json] = {
            "detail": reason,
            "client_cleanup_complete": settled,
        }


def push_failure(error: BaseException) -> dict[str, Json] | None:
    """Return bounded push evidence without exposing the private exception type."""
    return error.evidence if isinstance(error, _PushError) else None


class CommandRunner(Protocol):
    """Run argv at the external process boundary, retaining captured output."""

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Return a completed command or raise a sanitized delivery failure."""
        ...


class SystemRunner:
    """Run commands within explicitly configured project-owned paths."""

    def __init__(self, paths: ProjectPaths, environment: Mapping[str, str]) -> None:
        """Freeze process configuration against later ambient environment edits."""
        self.paths: ProjectPaths = paths
        self.environment: dict[str, str] = isolated_environment(paths, environment)
        self.docker: list[str] = docker_command(environment)

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Capture query output and bound pushes without retaining raw progress."""
        command = [*self.docker, *args[1:]] if args[0] == "docker" else list(args)
        if args[0] == "docker" and len(args) > 1 and args[1] == "push":
            if stdin is not None:
                message = "Registry upload does not accept input"
                raise _PushError(message)
            result = self._push(command)
        else:
            result = subprocess.run(  # noqa: S603 - configured argv without a shell.
                command,
                cwd=self.paths.root,
                input=stdin,
                text=True,
                capture_output=True,
                env=self.environment,
                check=False,
            )
        if check and result.returncode:
            message = f"{args[0]} operation failed (exit {result.returncode})"
            raise DeliveryError(message)
        return result

    def bounded(self, clock: RunClock) -> CommandRunner:
        """Keep auth and immutable readback on the opted-in attempt's clock."""

        def run(
            args: Sequence[str], *, stdin: str | None = None, check: bool = True
        ) -> subprocess.CompletedProcess[str]:
            if stdin is not None or list(args[:2]) == ["docker", "push"]:
                message = "Resumable readback does not accept stdin or Docker push"
                raise ResumeError(message)
            command = [*self.docker, *args[1:]] if args[0] == "docker" else list(args)
            sudo = None
            if Path(command[0]).name == "sudo":
                if command[1] != "-n":
                    message = (
                        "Resumable readback requires direct Docker or sudo -n Docker"
                    )
                    raise ResumeError(message)
                sudo, command = command[0], command[2:]
            before = time.monotonic() + clock.request_timeout()
            owned = OwnedCommand(
                command=command,
                input_pipe=False,
                environment=self.environment,
                cwd=self.paths.root,
                sudo=sudo,
                stop_before=before,
            )
            facts: dict[str, object] = {}
            try:
                try:
                    stdout, stderr = owned.process.communicate(
                        timeout=max(0, before - time.monotonic())
                    )
                    code = owned.wait(timeout=0)
                finally:
                    try:
                        allowance = min(5, clock.request_timeout(settle=True))
                    except WireError:
                        allowance = 0
                    facts = owned.settle(timeout=allowance)
            except (subprocess.SubprocessError, OSError, KeyboardInterrupt) as error:
                message = "Bounded stock publication command failed or did not settle"
                raise WireError(
                    message, settled=facts.get("cleanup_complete") is True
                ) from error
            clock.check_settled()
            if check and code:
                message = f"Bounded {args[0]} operation failed (exit {code})"
                raise ResumeError(message)
            return subprocess.CompletedProcess(
                command, code, stdout.decode("utf-8"), stderr.decode("utf-8")
            )

        return run

    def _push(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        """Give the private subreaper the client's privilege before starting it."""
        deadline = time.monotonic() + PUSH_TIMEOUT_SECONDS
        work_deadline = deadline - _PUSH_SETTLEMENT_SECONDS
        sudo = None
        target = command
        if Path(command[0]).name == "sudo":
            match self.docker:
                case [_, "-n", executable, *_] if not executable.startswith("-"):
                    sudo = command[0]
                    target = command[2:]
                case _:
                    message = "Registry upload requires direct Docker or sudo -n Docker"
                    raise _PushError(message)
        try:
            owned = OwnedCommand(
                command=target,
                input_pipe=False,
                environment=self.environment,
                cwd=self.paths.root,
                sudo=sudo,
                capture_output=False,
                # Independent cutoff if the publisher goes away or its control
                # closes late. Keep the same deadline even through sudo startup.
                stop_before=work_deadline + 0.25,
            )
        except OSError as error:
            message = "Registry upload supervisor could not start"
            raise _PushError(message) from error
        facts: dict[str, object] = {}
        try:
            try:
                code = owned.wait(timeout=max(0, work_deadline - time.monotonic()))
            finally:
                facts = owned.settle(
                    timeout=min(
                        _PUSH_SETTLEMENT_SECONDS, max(0, deadline - time.monotonic())
                    )
                )
        except (
            subprocess.TimeoutExpired,
            KeyboardInterrupt,
            OSError,
            ProcessBoundaryError,
        ) as error:
            if isinstance(error, subprocess.TimeoutExpired):
                message = "Registry upload deadline reached"
            elif isinstance(error, KeyboardInterrupt):
                message = "Registry upload cancelled"
            elif isinstance(error, OSError):
                message = "Registry upload client could not start"
            else:
                message = "Registry upload supervisor did not report a settled client"
            raise _PushError(
                reason=message, settled=facts.get("cleanup_complete") is True
            ) from error
        return subprocess.CompletedProcess(command, code, "", "")
