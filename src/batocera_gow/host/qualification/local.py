"""Behavioral qualification of the configured local test selection."""

import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.qualification.commands import ProcessCleanupError
from batocera_gow.host.qualification.contracts import Processes


class LocalChecks:
    """Run behavioral tests without optional coverage instrumentation or receipts."""

    def __init__(
        self, root: Path, processes: Processes, environment: Mapping[str, str]
    ) -> None:
        """Borrow one settings snapshot and process boundary, never synchronize uv."""
        self.root: Path = root
        self.processes: Processes = processes
        self.environment: dict[str, str] = dict(environment)

    def run(self, artifacts: Artifacts) -> dict[str, object]:  # noqa: ARG002 - shared check interface.
        """Run the configured behavioral selection under owned process supervision."""
        # A parent coverage session must not inject historical/root measurement.
        environment = {
            key: value
            for key, value in self.environment.items()
            if not key.startswith(("COVERAGE_", "COV_CORE_"))
        }
        environment["UV_PYTHON_DOWNLOADS"] = "never"
        environment.pop("PYTEST_ADDOPTS", None)
        result: dict[str, object] = {
            "status": "failed",
            "cleanup_complete": True,
            "pytest": {"status": "not-run"},
        }
        active = "pytest"
        result[active] = {"status": "running"}
        try:
            suite = self.processes.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                ],
                cwd=self.root,
                environment=environment,
                timeout=1800,
            )
            result["pytest"] = {
                "status": "passed" if suite.returncode == 0 else "failed",
                "exit_code": suite.returncode,
            }
            if suite.returncode:
                return result
            result["status"] = "passed"
        except ProcessCleanupError as error:
            result[active] = {"status": "failed", "failure": "cleanup-unresolved"}
            result.update(
                failure="owned-local-process-cleanup-unresolved",
                cleanup_complete=False,
                owned_process_group=error.group,
            )
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result[active] = {"status": "failed", "failure": type(error).__name__}
            result["failure"] = "bounded-local-check-failed"
        return result
