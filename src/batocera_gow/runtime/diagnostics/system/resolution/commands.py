"""Own bounded resolution children and retain their original completed streams."""

import base64
import json
import os
import subprocess
import time
from collections.abc import Mapping, Sequence

from batocera_gow.runtime.diagnostics.system.observations import failure
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.session.process import (
    ProcessSupervisor,
    launch_process,
    unreaped_child_identity,
)

from .evidence import command_text, output_state, remaining_seconds, require_resolution


class ResolutionCommands:
    """Borrow one original phase deadline and own only these bounded children."""

    def __init__(self, environment: Mapping[str, str], deadline: float) -> None:
        """Snapshot the child environment and borrow the original phase deadline."""
        self.environment: dict[str, str] = dict(environment)
        self.deadline: float = deadline
        self.owner: ProcessSupervisor = ProcessSupervisor(
            process_factory=launch_process,
            monotonic=time.monotonic,
            sleep=time.sleep,
        )
        self.observed: list[dict[str, object]] = []

    def run(self, argv: Sequence[str]) -> dict[str, object]:
        """Retain one child's original identity, exit, streams and settlement."""
        remaining = remaining_seconds(self.deadline)
        stdout, writer = PrivateOutput.open_pipe()
        stderr, error_writer = PrivateOutput.open_pipe()
        observation: dict[str, object] = {
            "argv": list(argv),
            "status": "entered",
            "deadline": self.deadline,
            "started_monotonic": time.monotonic(),
            "remaining_seconds": remaining,
        }
        self.observed.append(observation)
        child: subprocess.Popen[bytes] | None = None
        original: BaseException | None = None
        try:
            try:
                child = self.owner.spawn(
                    command=argv,
                    env=self.environment,
                    stdout=writer,
                    stderr=error_writer,
                )
            finally:
                os.close(writer)
                os.close(error_writer)
            parent, start = unreaped_child_identity(child)
            observation.update(pid=child.pid, parent=parent, start=start)
            observation["returncode"] = child.wait(
                timeout=min(8, remaining_seconds(self.deadline))
            )
            for sink in (stdout, stderr):
                complete = sink.read_complete(
                    timeout=min(1, remaining_seconds(self.deadline))
                )
                require_resolution(
                    complete is not None,
                    "Resolution child did not reach complete bounded EOF",
                )
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            original = error
            observation.update(status="failed", original_failure=failure(error))
            # The writer must stop before receipt admission or reader closure.
            # Cleanup borrows the original remaining budget, never a fresh grace.
            try:
                self.owner.close(grace=min(3, max(0, self.deadline - time.monotonic())))
                observation["settled"] = True
                observation["returncode"] = (
                    child.returncode if child is not None else None
                )
            except (OSError, RuntimeError, ExceptionGroup) as cleanup_error:
                observation["settlement_failure"] = failure(cleanup_error)
                error.add_note(
                    "Resolution owned settlement also failed: " + str(cleanup_error)
                )
            for sink in (stdout, stderr):
                remaining = self.deadline - time.monotonic()
                if remaining > 0:
                    sink.read_complete(timeout=min(1, remaining))
            raise
        else:
            observation["status"] = "completed"
            return observation
        finally:
            for name, sink in (("stdout", stdout), ("stderr", stderr)):
                payload, state = sink.snapshot_original()
                observation[name] = {
                    **state,
                    "bytes_base64": base64.b64encode(payload).decode("ascii"),
                }
                try:
                    sink.close()
                except (OSError, RuntimeError) as close_error:
                    observation[name + "_close_failure"] = failure(close_error)
                    if original is None:
                        raise
                    original.add_note(
                        "Resolution output closure also failed: " + str(close_error)
                    )

    def raw(self, mode: ProducerMode) -> list[dict[str, object]]:
        """Read the real backend independently of adapter query translation."""
        command = self.run(("/usr/bin/wlr-randr", "--json"))
        require_resolution(
            command["returncode"] == 0, "Independent real backend query failed"
        )
        outputs, _ = output_state(json.loads(command_text(command)), mode)
        return outputs

    def close(self) -> None:
        """Settle only this resolution phase's originally owned children."""
        self.owner.close()
