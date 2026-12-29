"""Independent Docker state and explicit packaged component outcomes."""

import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.packaged import PackagedChecks
from tests.integration.local.native.delivery.preparation_fixtures import Images


class ContainerBoundary:
    """Model Docker state independently; execute local behavioral children for real."""

    def __init__(self, *, failure: str = "none", drift: Path | None = None) -> None:
        """Choose an external fault, never manufacture application/native outcomes."""
        self.system: SystemProcesses = SystemProcesses()
        self.failure: str = failure
        self.drift: Path | None = drift
        self.images = Images()
        self.created = 0
        self.container: dict[str, object] | None = None
        self.started: int = 0
        self.removed: int = 0
        self.case_identifier = ""
        self.packaged_phase_calls = 0

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Interpret Docker state; execute other commands as real children."""
        if command[0] != "fixture-docker":
            return self.system.run(
                command, cwd=cwd, environment=environment, timeout=timeout, data=data
            )
        arguments = list(command[1:])
        code, output = 0, ""
        if arguments[:2] == ["image", "inspect"]:
            output = json.dumps([self.images.inspect(arguments[2])])
        elif arguments[0] == "create":
            self._create(arguments, command, timeout)
        elif arguments[:2] == ["container", "inspect"]:
            code, output = (
                (0, json.dumps([self.container])) if self.container else (1, "")
            )
        elif arguments[0] == "start":
            assert arguments[-1] == "d" * 64
            assert data is None
            self.started += 1
            if self.drift is not None:
                self.drift.write_text("changed during packaged phase", encoding="utf-8")
            # This is a Docker process response, not evidence of stock compatibility.
            code = 17 if self.failure == "check" else 0
            output = json.dumps({"status": "failed" if code else "passed"})
        elif arguments[0] == "cp":
            code = 19  # Missing installed artifacts are a real consumer failure.
        elif arguments[0] == "rm":
            code = self._remove(arguments)
        elif arguments[:2] == ["container", "ls"]:
            output = "d" * 64 if self.container else ""
        else:
            pytest.fail("Unexpected Docker operation")
        return subprocess.CompletedProcess(
            command, code, output, "private stderr must not persist"
        )

    def _remove(self, arguments: list[str]) -> int:
        """Keep owned Docker state when removal fails."""
        assert arguments[-1] == "d" * 64
        self.removed += 1
        if self.failure == "cleanup":
            return 1
        self.container = None
        return 0

    def _create(
        self, arguments: list[str], command: Sequence[str], timeout: float
    ) -> None:
        """Allocate independent state before a possible lost creation response."""
        self.created += 1
        assert arguments[arguments.index("--network") + 1] == "none"
        assert arguments[arguments.index("--pull") + 1] == "never"
        assert "sha256:" + "a" * 64 in arguments
        assert arguments[arguments.index("--entrypoint") + 1] == "/usr/bin/python3"
        assert "/opt/gow-full-x86/integration.py" in arguments
        assert any(
            arguments[index : index + 2] == ["--cap-add", "KILL"]
            for index in range(len(arguments) - 1)
        )
        self.case_identifier = arguments[arguments.index("run") + 1]
        assert "--mount" not in arguments
        assert "--volume" not in arguments
        owner = arguments[arguments.index("--label") + 1].split("=", 1)[1]
        self.container = {
            "Id": "d" * 64,
            "Image": "sha256:" + "a" * 64,
            "Config": {"Labels": {"io.gow.qualify.owner": owner}, "User": "0:0"},
            "HostConfig": {
                "NetworkMode": "none",
                "CapDrop": ["ALL"],
                "CapAdd": [
                    "CHOWN",
                    "DAC_OVERRIDE",
                    "FOWNER",
                    "SETUID",
                    "SETGID",
                    "KILL",
                ],
                "SecurityOpt": ["no-new-privileges"],
                "IpcMode": "private",
                "Memory": 4294967296,
                "MemorySwap": 4294967296,
                "NanoCpus": 2000000000,
                "PidsLimit": 512,
            },
        }
        if self.failure == "foreign":
            self.container["Config"] = {"Labels": {"io.gow.qualify.owner": "foreign"}}
        if self.failure == "late-create":
            self.container = None
            raise subprocess.TimeoutExpired(command, timeout)
        if self.failure == "lost-create":
            raise subprocess.TimeoutExpired(command, timeout)


def use_packaged_component_result(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the packaged phase only in orchestration/review tests.

    These tests exercise phase barriers, native reduction and review resumption,
    not Docker or installed system acceptance. Consumer tests above retain the
    real PackagedChecks.run and reject missing installed artifacts.
    """

    def run(checks: PackagedChecks, artifacts: Artifacts) -> dict[str, object]:
        boundary = checks.processes
        if not isinstance(boundary, ContainerBoundary):
            message = "Orchestration fixture needs its declared component boundary"
            raise TypeError(message)
        boundary.packaged_phase_calls += 1
        if boundary.drift is not None:
            boundary.drift.write_text("changed during packaged phase", encoding="utf-8")
        result: dict[str, object] = {
            "status": "failed" if boundary.failure == "check" else "passed",
            "image": checks.image,
            "cleanup_complete": True,
            "fixture_only": "packaged-component-result-not-installed-acceptance",
            "evidence": "packaged-check.json",
        }
        artifacts.put(
            "packaged-check.json", json.dumps(result, sort_keys=True).encode() + b"\n"
        )
        return result

    monkeypatch.setattr(PackagedChecks, "run", run)
