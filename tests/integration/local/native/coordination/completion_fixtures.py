"""Completion fixtures."""

import base64
import json
import subprocess
import sys
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, text
from tests.integration.local.native.coordination.cleanup_fixtures import (
    DeliveredCleanupWorld,
)


class CompletedLeaseWorld(DeliveredCleanupWorld):
    """Join a real child's normal exit to modeled exact-container withdrawal."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Bind the public helper to one observable child and exact lease model."""
        super().__init__(root, monkeypatch, race="none")
        self.lease_count = 0
        self.completed = False
        self.withhold_report = True
        self.exit_code: int | None = None
        self.completed_renewal: dict[str, object] = {}
        self.child_pid: int | None = None
        self.child_start: int | None = None
        self.child_reaped: bool = False

    def complete_child(self) -> None:
        """Observe a real ready PID/start and reap its ordinary zero exit."""
        fixture = (
            Path(__file__).parents[1]
            / "operations/executable_fixtures/completed_child.py"
        )
        with subprocess.Popen(  # noqa: S603 - fixed sibling fixture under the selected Python; no shell.
            [sys.executable, str(fixture)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as child:
            assert child.stdin is not None
            assert child.stdout is not None
            assert child.stdout.readline() == "ready\n"
            self.child_pid = child.pid
            self.child_start = int(
                Path(f"/proc/{child.pid}/stat")
                .read_text(encoding="utf-8")
                .rsplit(") ", 1)[1]
                .split()[19]
            )
            assert child.poll() is None
            child.communicate("complete\n", timeout=2)
            self.exit_code = child.returncode
        self.child_reaped = not Path(f"/proc/{child.pid}").exists()
        assert self.exit_code == 0
        assert self.child_reaped

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "lease":
            self.lease_count += 1
            if self.lease_count == 2:
                # External Docker/probe observations remain modeled.
                self.complete_child()
                model = self.saved_model()
                containers = record(model["containers"])
                containers.pop("e" * 64)
                model["race"] = "completed-lease"
                model["containers"] = containers
                self.model.write_text(json.dumps(model), encoding="utf-8")
                self.container = self.running = False
                self.completed = True
                self.withhold_report = self.fault == "lease-missing-report"
                self.bad_report = self.fault == "lease-bad-report"
                lease = (
                    self.root
                    / "test-runs"
                    / text(value["case_id"])
                    / ".native-control/lease"
                )
                lease.write_text('{"expires":9999999999}', encoding="utf-8")
                request = dict(value)
                if self.fault == "lease-startup-unresolved":
                    request["startup_resolved"] = False
                elif self.fault == "lease-changed-pin":
                    pin = dict(record(value["pin"]))
                    pin["home"] = [0, 0]
                    request["pin"] = pin
                result: dict[str, object] = self.delivered(request, timeout)
                self.completed_renewal = result
                assert not (
                    self.root
                    / "test-runs"
                    / text(value["case_id"])
                    / ".native-control/lease"
                ).exists()
                if self.fault == "lease-integer-completion":
                    result = {"confirmed": True, "completed": 1}
                elif self.fault == "lease-ambiguous-authority":
                    result = {"confirmed": True, "completed": True}
                return result
        return super().request(value, timeout)

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Keep valid failed application reports distinct from missing reports."""
        result = super().evidence(request)
        files = record(result["files"])
        if self.fault == "lease-failed-report" and "frontend-probe.json" in files:
            report = record(
                json.loads(base64.b64decode(text(files["frontend-probe.json"])))
            )
            report["status"] = "failed"
            files["frontend-probe.json"] = base64.b64encode(
                json.dumps(report).encode()
            ).decode()
        result["files"] = files
        return result
