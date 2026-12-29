"""System timing sequencing across the original bounded app subprocess."""

import json
import stat
import subprocess
from collections.abc import Callable

from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.diagnostics.system.state import initialize
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.session.identity import HOME

from .contracts import MAX_RESPONSE_BYTES, timing_steps
from .evidence import TimingObservationError, require_timing
from .validation import validate_timing_observation


def timing_cases(
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
    identifier: str,
) -> None:
    """Reuse actual system initialization, bounded app exec and shared reporting."""
    setup.evidence.run("timing-home-prerequisite", lambda: initialize(setup))
    for name in timing_steps(identifier):

        def action(name: str = name) -> dict[str, object]:
            response = HOME / f".system-timing-{name}.json"
            require_timing(
                not response.exists() and not response.is_symlink(),
                "Timing response destination already exists",
            )
            original: BaseException | None = None
            observed: dict[str, object] = {}
            try:
                child = setup.command(
                    [
                        "/usr/bin/python3",
                        "-m",
                        "batocera_gow.runtime.diagnostics.system.timing.entrypoint",
                        name,
                    ],
                    app=True,
                    timeout=30,
                    environment={
                        **setup.environment,
                        "GOW_SYSTEM_TIMING_RESULT": str(response),
                    },
                )
                require_timing(
                    child.returncode == 0,
                    "Installed timing control child failed: " + name,
                )
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                original = error
            finally:
                # A nonzero child may have acquired the only remaining operands.
                # Publish independently before deleting its response or fixtures.
                try:
                    info = response.lstat()
                    require_timing(
                        stat.S_ISREG(info.st_mode)
                        and info.st_uid == setup.uid
                        and not info.st_mode & 0o077
                        and info.st_size <= MAX_RESPONSE_BYTES,
                        "Unsafe or oversized timing response",
                    )
                    observed = object_record(json.loads(response.read_bytes()))
                    publish_json(
                        setup.evidence.directory / f"system-timing-{name}.json",
                        observed,
                    )
                    response.unlink()
                except (OSError, RuntimeError, ValueError, TypeError) as evidence_error:
                    if original is None:
                        raise
                    original.add_note(
                        "Timing response retention also failed: " + str(evidence_error)
                    )
            if original is not None:
                if observed:
                    raise TimingObservationError(observed, original) from original
                raise original
            validate_timing_observation(name, observed)
            return observed

        step(name, action)
