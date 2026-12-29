"""Source supervision fixtures."""

import os
import select
import sys
import time
from collections.abc import (
    Iterator,
)
from contextlib import (
    contextmanager,
)
from pathlib import (
    Path,
)

from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.emulators import (
    source_logs as integration_logs,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
    process_stat,
)

from .resources import HELPERS


@contextmanager
def supervised_source(
    source: Path, mode: str
) -> Iterator[tuple[SourceLogLauncher, OwnedProcess, int, int]]:
    """Run a real launcher, emulator and optional orphan on private test pipes."""
    child_stdin, release = os.pipe()
    output, child_stdout = os.pipe()
    try:
        with os.fdopen(child_stdout, "wb") as stdout:
            launcher = SourceLogLauncher.start(
                command=[
                    sys.executable,
                    str(HELPERS / "runtime_evidence_child.py"),
                    "source-tree",
                    str(source),
                    mode,
                ],
                stdin=child_stdin,
                stdout=stdout,
                env=None,
            )
        try:
            assert select.select([output], [], [], 2)[0]
            ready = os.read(output, 128).split()
            assert ready[0] == b"ready"
            assert select.select([launcher.channel], [], [], 2)[0]
            launcher.poll()
            actor = OwnedProcess(int(ready[1]))
            try:
                assert process_stat(actor.pid)[0] == launcher.pid
                assert process_stat(launcher.pid)[0] == launcher.owner.pid
                yield launcher, actor, release, output
            finally:
                actor.close()
        finally:
            try:
                launcher.stop()
            finally:
                launcher.close()
    finally:
        for descriptor in (child_stdin, release, output):
            os.close(descriptor)


def sample_source(
    *,
    descriptor: int,
    launcher: SourceLogLauncher,
    actor: OwnedProcess,
    directory: Path,
) -> tuple[bytes, dict[str, object]]:
    """Feed both original writer pins and real supervisor observations to admission."""
    assert launcher.identity is not None
    assert launcher.pidfd is not None
    return integration_logs.settled_source_log(
        descriptor=descriptor,
        directory=directory,
        writers=(
            (ProcessIdentity(actor.pid, actor.start), actor.fd),
            (launcher.identity, launcher.pidfd),
        ),
        supervisor=launcher.observation(),
    )


def wait_for_stock_status(launcher: SourceLogLauncher) -> int:
    """Observe the child status independently of any live helper or EOF."""
    deadline = time.monotonic() + 2
    while (code := launcher.poll()) is None:
        assert time.monotonic() < deadline
        select.select([launcher.channel], [], [], 0.01)
    return code


def wait_for_adopted_exit_sample(launcher: SourceLogLauncher) -> None:
    """Keep the fixture child alive until the separate live sample arrives."""
    deadline = time.monotonic() + 2
    while launcher.exit_evidence()["at_exit"] is None:
        assert time.monotonic() < deadline
        select.select([launcher.channel], [], [], 0.01)
