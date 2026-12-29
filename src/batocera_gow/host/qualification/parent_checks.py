"""One parent-input request and private artifact lifetime."""

import base64
import importlib.util
import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError, number, record
from batocera_gow.host.common import docker_command
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native_request import SAMPLE_BYTES, Exchange, RequestError
from batocera_gow.host.qualification.commands import ProcessCleanupError
from batocera_gow.host.qualification.contracts import (
    ParentInputTarget,
    ParentInputTransport,
    Processes,
)
from batocera_gow.host.qualification.execution_context import qualify_host_context
from batocera_gow.host.qualification.parent.cases import (
    PARENT_TEST_ROOT,
    parent_case_node,
)
from batocera_gow.host.qualification.parent_evidence import parent_input_evidence
from batocera_gow.runtime.integration_cases import PARENT_INPUT_CASES

MAX_PARENT_FILES = 10000


@dataclass
class ParentInputChecks:
    """Run the maintained real producer/consumer suite against one normal image."""

    root: Path
    image: str
    build_id: str
    processes: Processes
    environment: Mapping[str, str]
    remote: ParentInputTransport | None = None
    native: ParentInputTarget | None = None
    required_cases: tuple[str, ...] = PARENT_INPUT_CASES
    debug: str = "1"
    host_deadline: float | None = None

    def __post_init__(self) -> None:
        """Snapshot borrowed process settings before any fixture allocation."""
        self.environment = dict(self.environment)
        if self.host_deadline is not None:
            number(self.host_deadline)
        if self.debug not in ("0", "1"):
            message = "Parent integration debug requires literal 0 or 1"
            raise NativeError(message)
        if (
            not self.required_cases
            or len(self.required_cases) != len(set(self.required_cases))
            or not set(self.required_cases).issubset(PARENT_INPUT_CASES)
        ):
            message = "Unknown or duplicate parent-input recipe"
            raise NativeError(message)

    def _timeout(self, maximum: float) -> float:
        """Keep one host-clock invocation bound without resetting child phases."""
        if self.host_deadline is None:
            return maximum
        remaining = self.host_deadline - time.monotonic()
        if remaining <= 0:
            message = "Foreground invocation expired before parent driver launch"
            raise NativeError(message)
        return min(maximum, remaining)

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Execute only the exact maintained installed case selection."""
        environment = {
            key: value
            for key, value in self.environment.items()
            if not key.startswith(("COVERAGE_", "COV_CORE_"))
            and key
            not in (
                "GOW_PARENT_INPUT_SOURCE",
                "GOW_PARENT_INPUT_SHIM",
                "PYTEST_ADDOPTS",
                "PYTEST_XDIST_WORKER",
            )
        }
        environment.update(
            GOW_AUTHORIZE_PARENT_INPUT="1",
            GOW_PARENT_INPUT_IMAGE=self.image,
            GOW_PARENT_INPUT_BUILD_ID=self.build_id,
            GOW_PARENT_INPUT_DEBUG=self.debug,
            GOW_PARENT_INPUT_MODE=self.native.execution_mode
            if self.native is not None
            else "packaged",
            GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT=(
                self.native.development_snapshot or ""
            )
            if self.native is not None
            else "",
            GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS=json.dumps(
                list(self.native.development_mounts) if self.native is not None else []
            ),
        )
        result: dict[str, object] = {
            "schema": 1,
            "status": "failed",
            "image": self.image,
            "build_id": self.build_id,
            "normal_candidate": False,
            "evidence_complete": False,
            "cleanup_complete": False,
        }
        payload_observed = False
        try:
            qualified = qualify_host_context(cwd=self.root, environment=environment)
            artifacts.put(
                "parent-input-execution-context.json",
                json.dumps(qualified, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError, RuntimeError) as error:
            result["failure"] = failure_record("qualify-parent-driver", error)
            artifacts.put(
                "parent-input-report.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
            return result
        try:
            if self.remote is None:
                process = self.processes.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "--no-cov",
                        "-q",
                        "-o",
                        "addopts=",
                        "-o",
                        "junit_family=xunit2",
                        "--junitxml=" + str(artifacts.path / "parent-input.xml"),
                        "--basetemp=" + str(artifacts.path / "cases"),
                        *(parent_case_node(name) for name in self.required_cases),
                    ],
                    cwd=self.root,
                    environment=environment,
                    timeout=self._timeout(600),
                )
                code = process.returncode
            else:
                code = self._remote_run(artifacts)
            self._privatize(artifacts.path)
            result = parent_input_evidence(
                artifacts.path,
                image=self.image,
                build_id=self.build_id,
                exit_code=code,
                required_cases=self.required_cases,
                execution_mode=self.native.execution_mode
                if self.native is not None
                else "packaged",
                development_snapshot=self.native.development_snapshot
                if self.native is not None
                else None,
                development_mounts=self.native.development_mounts
                if self.native is not None
                else (),
            )
            payload_observed = True
        except ProcessCleanupError as error:
            result.update(
                failure=failure_record("settle-parent-driver", error),
                owned_process_group=error.group,
            )
        except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
            result["failure"] = failure_record("parent-input", error)
        finally:
            self._privatize(artifacts.path)
            observed = getattr(
                self.processes if self.remote is None else self.remote,
                "last_exchange",
                None,
            )
            if isinstance(observed, Exchange):
                artifacts.put_relative("parent-transport.stdout", observed.stdout)
                artifacts.put_relative("parent-transport.stderr", observed.stderr)
                settlement = dict(observed.facts)
                if self.remote is None:
                    settlement["payload_received"] = payload_observed
                artifacts.put(
                    "parent-transport-settlement.json"
                    if self.remote is not None
                    else "parent-driver-settlement.json",
                    json.dumps(settlement, sort_keys=True).encode() + b"\n",
                )
            artifacts.put(
                "parent-input-report.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
        return {key: value for key, value in result.items() if key != "raw_evidence"}

    def _driver_files(self) -> dict[str, str]:
        """Stage diagnostic Python support without overlaying application consumers."""
        paths = [
            *sorted((self.root / PARENT_TEST_ROOT).rglob("*")),
            # Strict retained-proof validators share the maintained package's
            # transitive imports. Keep that package together in the driver only;
            # consumer containers mount fixtures, not this diagnostic src tree.
            *sorted((self.root / "src/batocera_gow").rglob("*.py")),
        ]
        bundle: dict[str, str] = {}
        for path in paths:
            if (
                path.is_file()
                and not path.is_symlink()
                and path.suffix in (".py", ".c", ".h", ".json")
            ):
                bundle[path.relative_to(self.root).as_posix()] = base64.b64encode(
                    path.read_bytes()
                ).decode()
        for name in (
            "pytest",
            "_pytest",
            "pluggy",
            "iniconfig",
            "packaging",
            "pygments",
            "py",
        ):
            spec = importlib.util.find_spec(name)
            if spec is None or spec.origin is None:
                message = "Maintained pytest dependency unavailable"
                raise NativeError(message)
            origin = Path(spec.origin)
            sources = (
                sorted(origin.parent.rglob("*.py"))
                if spec.submodule_search_locations
                else [origin]
            )
            for source in sources:
                if source.is_symlink():
                    message = "Invalid maintained pytest dependency"
                    raise NativeError(message)
                relative = (
                    source.relative_to(origin.parent.parent)
                    if spec.submodule_search_locations
                    else Path(source.name)
                )
                bundle["deps/" + relative.as_posix()] = base64.b64encode(
                    source.read_bytes()
                ).decode()
        return bundle

    def _remote_run(self, artifacts: Artifacts) -> int:  # noqa: C901, PLR0912, PLR0915 - one owned remote-driver exchange retains failures and cleanup.
        """Reuse authorized SSH and the remote Docker daemon, never local GPU state."""
        if self.remote is None or self.native is None:
            message = "Parent-input remote configuration missing"
            raise NativeError(message)
        render_node = self.native.render_node
        wolf_container = self.native.wolf_container
        if render_node is None or wolf_container is None:
            message = "Parent-input execution requires real render and Wolf settings"
            raise NativeError(message)
        docker = docker_command(self.environment)
        prefix = docker[2:] if docker[:2] == ["sudo", "-n"] else docker
        if (
            len(prefix) != 1
            or Path(prefix[0]).name != "docker"
            or any(
                self.environment.get(key)
                for key in (
                    "DOCKER_HOST",
                    "DOCKER_CONTEXT",
                    "DOCKER_TLS_VERIFY",
                    "DOCKER_CERT_PATH",
                )
            )
        ):
            message = "Parent-input remote Docker endpoint override unsupported"
            raise NativeError(message)
        owner = uuid.uuid4().hex
        artifacts.put(
            "parent-input-launch.json",
            json.dumps(
                {
                    "owner": owner,
                    "image": self.image,
                    "build_id": self.build_id,
                    "remote_root_prefix": (
                        "/tmp/gp-"  # noqa: S108 - exclusive remote mkdtemp prefix, not a shared evidence directory.
                    ),
                    "runner_name": "gow-parent-pytest-" + owner,
                }
            ).encode()
            + b"\n",
        )
        try:
            response = self.remote.request(
                {
                    "owner": owner,
                    "image": self.image,
                    "build_id": self.build_id,
                    "required_cases": len(self.required_cases),
                    "selected_cases": list(self.required_cases),
                    "debug": self.debug,
                    "scenario_seconds": self._timeout(600),
                    "render_node": render_node,
                    "host_root": self.native.host_root,
                    "wolf_container": wolf_container,
                    "execution_mode": self.native.execution_mode,
                    "development_snapshot": self.native.development_snapshot,
                    "development_mounts": list(self.native.development_mounts),
                    "files": self._driver_files(),
                },
                timeout=self._timeout(900),
            )
        except RequestError as error:
            original = error.facts.get("original_failure")
            if isinstance(original, dict):
                try:
                    self.retain_remote_response(artifacts, original)
                except (NativeError, OSError, ValueError) as secondary:
                    error.add_note(
                        "Parent remote file retention also failed: " + str(secondary)
                    )
                try:
                    artifacts.put(
                        "parent-remote-failure-private.json",
                        json.dumps(
                            failure_record("parent-remote", error),
                            sort_keys=True,
                        ).encode()
                        + b"\n",
                    )
                    private = original.get("private_output")
                    if isinstance(private, dict):
                        for role in ("stdout", "stderr"):
                            encoded = private.get(role)
                            name = "pytest." + role
                            if (
                                isinstance(encoded, str)
                                and not (artifacts.path / name).exists()
                            ):
                                if len(encoded) > 4 * ((SAMPLE_BYTES + 2) // 3):
                                    message = (
                                        "Parent private stream exceeds "
                                        "its retained bound"
                                    )
                                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal inside its owned cleanup boundary.
                                data = base64.b64decode(encoded, validate=True)
                                if len(data) > SAMPLE_BYTES:
                                    message = (
                                        "Parent private stream exceeds "
                                        "its retained bound"
                                    )
                                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal inside its owned cleanup boundary.
                                artifacts.put_relative(name, data)
                    settlement = original.get("process_settlement")
                    if (
                        isinstance(settlement, dict)
                        and not (
                            artifacts.path / "parent-driver-settlement.json"
                        ).exists()
                    ):
                        artifacts.put(
                            "parent-driver-settlement.json",
                            json.dumps(settlement, sort_keys=True).encode() + b"\n",
                        )
                except (NativeError, OSError, ValueError) as secondary:
                    error.add_note(
                        "Parent private refusal retention also failed: "
                        + str(secondary)
                    )
            raise
        self.retain_remote_response(artifacts, response)
        code = response.get("exit_code")
        if type(code) is not int or not isinstance(code, int):
            message = "Remote parent-input process outcome missing"
            raise NativeError(message)
        return code

    @staticmethod
    def retain_remote_response(
        artifacts: Artifacts, response: dict[str, object]
    ) -> None:
        """Retain the inner process receipt and exact bytes before reducing status."""
        files = record(response.get("files", {}))
        if len(files) > MAX_PARENT_FILES:
            message = "Parent-input evidence exceeds bound"
            raise NativeError(message)
        total = 0
        failures: list[Exception] = []
        for name, encoded in files.items():
            try:
                relative = Path(name)
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or not relative.parts
                    or relative.as_posix() != name
                    or not isinstance(encoded, str)
                ):
                    message = "Invalid remote parent-input evidence path"
                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal, continue other files and publish the runner receipt.
                if len(encoded) > 4 * ((16 * 1024**2 + 2) // 3):
                    message = "Parent-input artifact exceeds bound"
                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal, continue other files and publish the runner receipt.
                data = base64.b64decode(encoded, validate=True)
                total += len(data)
                if total > 64 * 1024**2:
                    message = "Parent-input evidence exceeds bound"
                    raise NativeError(message)  # noqa: TRY301 - preserve the cumulative budget while collecting refusals and the runner receipt.
                artifacts.put_relative(name, data)
            except (NativeError, OSError, ValueError) as error:
                failures.append(error)
        artifacts.put(
            "remote-runner.json",
            json.dumps(
                {
                    key: response.get(key)
                    for key in ("runner", "cleanup_complete", "retained_remote_root")
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        if failures:
            for secondary in failures[1:]:
                failures[0].add_note(
                    "Additional parent artifact refusal: " + str(secondary)
                )
            raise failures[0]

    @staticmethod
    def _privatize(directory: Path) -> None:
        """Restore private evidence permissions without traversing symbolic links."""
        cases = directory / "cases"
        if cases.is_dir() and not cases.is_symlink():
            for alias in cases.glob("*current"):
                if not alias.is_symlink():
                    continue
                target = alias.readlink()
                if not target.is_absolute():
                    target = cases / target
                before = alias.lstat()
                if (
                    target.parent == cases
                    and target.is_dir()
                    and not target.is_symlink()
                    and target.name.startswith(alias.name.removesuffix("current"))
                    and before.st_uid == os.getuid()
                    and (alias.lstat().st_dev, alias.lstat().st_ino)
                    == (before.st_dev, before.st_ino)
                ):
                    # Pytest's settled tmp_path aliases are not evidence. Never
                    # remove arbitrary symlinks or follow an outside target.
                    alias.unlink()
        for path in directory.rglob("*"):
            if not path.is_symlink():
                if path.is_file():
                    path.chmod(0o600)
                elif path.is_dir():
                    path.chmod(0o700)
