"""Independent parent-input fixture authorities and real pytest transport."""

import json
import os
import shutil
import sys
import uuid
from pathlib import Path

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native_request import Exchange, RequestError, exchange, sample
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.parent.cases import (
    PARENT_TEST_ROOT,
    parent_case_node,
)
from batocera_gow.host.qualification.parent_checks import ParentInputChecks
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.integration_cases import manifest_record
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.native.reports.mrboom.model_fixtures import mrboom_probe

FIXTURES = Path(__file__).resolve().parent / "executable_fixtures"
IMAGE = "sha256:" + "a" * 64
BUILD_ID = "f" * 32


# Exact image/build and manifest inputs are independent fixture authorities.
def parent_gate_checks(  # noqa: PLR0913
    directory: Path,
    *,
    image: str = IMAGE,
    build_id: str = BUILD_ID,
    fault: str = "none",
    required_cases: tuple[str, ...] | None = None,
    manifest: dict[str, object] | None = None,
) -> ParentInputChecks:
    """Execute maintained pytest fixtures around independent modeled image input."""
    root = directory / "checkout"
    cases = (
        integration_cases.PARENT_INPUT_CASES
        if required_cases is None
        else required_cases
    )
    suites = {parent_case_node(name).partition("::")[0] for name in cases}
    suite_directory = root / PARENT_TEST_ROOT
    suite_directory.mkdir(parents=True)
    for filename in suites:
        shutil.copyfile(FIXTURES / "parent_cases.py", root / filename)
    (root / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\naddopts=[]\n", encoding="utf-8"
    )
    executable = suite_directory / "executable_fixtures"
    executable.mkdir()
    probe, receipt = mrboom_probe()
    (executable / "stock-input.json").write_text(
        json.dumps({"probe": probe, "receipt": receipt}),
        encoding="utf-8",
    )
    (executable / "integration-manifest.json").write_text(
        json.dumps(
            manifest
            if manifest is not None
            else manifest_record(profile_selection("batocera-v44-v3"))
        ),
        encoding="utf-8",
    )
    inspection = directory / "image-inspect.json"
    inspection.write_text(
        json.dumps(
            {
                "Id": "sha256:" + "b" * 64 if fault == "wrong-image" else image,
                "Config": {
                    "Labels": {
                        "io.gow.full-x86.build-id": "e" * 32
                        if fault == "wrong-build"
                        else build_id
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    environment = dict(
        os.environ,
        PARENT_GATE_INSPECTION=str(inspection),
        PARENT_GATE_FAULT=fault,
        GOW_PARENT_INPUT_SOURCE="must-remove",
        GOW_PARENT_INPUT_SHIM="must-remove",
        PYTEST_ADDOPTS="--collect-only",
    )
    return ParentInputChecks(
        root=root,
        image=image,
        build_id=build_id,
        processes=SystemProcesses(),
        environment=environment,
        required_cases=integration_cases.PARENT_INPUT_CASES
        if required_cases is None
        else required_cases,
    )


def completed_parent_gate(
    directory: Path,
    *,
    image: str = IMAGE,
    build_id: str = BUILD_ID,
    fault: str = "none",
) -> tuple[dict[str, object], Path]:
    """Retain actual process evidence for aggregate and strict-review consumers."""
    check = parent_gate_checks(directory, image=image, build_id=build_id, fault=fault)
    artifacts = Artifacts(directory / "results", uuid.uuid4().hex)
    try:
        return check.run(artifacts), artifacts.path / "parent-input-report.json"
    finally:
        artifacts.close()


class ParentProcessTransport:
    """Run a finite external transport fixture instead of echoing gate requests."""

    def __init__(
        self,
        root: Path,
        fault: str,
        *,
        manifest: dict[str, object] | None = None,
    ) -> None:
        """Retain independently selected process inputs, not fabricated report rows."""
        self.root = root
        self.fault = fault
        self.manifest = manifest
        self.last_exchange: Exchange | None = None

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return actual pytest XML/candidates produced beyond the transport seam."""
        self.last_exchange = None
        request = dict(value)
        if self.manifest is not None:
            request["fixture_manifest"] = self.manifest
        try:
            observed = exchange(
                command=[
                    sys.executable,
                    str(FIXTURES / "parent_transport.py"),
                    self.fault,
                ],
                payload=json.dumps(request).encode(),
                cwd=self.root,
                environment=os.environ,
                timeout=timeout,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            raise
        try:
            envelope = record(json.loads(observed.stdout))
        except (NativeError, ValueError) as error:
            self.last_exchange = Exchange(
                stdout=sample(observed.stdout),
                stderr=observed.stderr,
                facts={**observed.facts, "control_lost": True},
            )
            message = "Malformed parent fixture control response"
            raise RequestError(message, self.last_exchange) from error
        self.last_exchange = Exchange(
            stdout=sample(observed.stdout),
            stderr=observed.stderr,
            facts={
                **observed.facts,
                "payload_received": True,
                "stdout_truncated": len(observed.stdout) > 65536,
            },
        )
        if observed.facts.get("returncode") != 0 or envelope.get("ok") is not True:
            message = "Parent fixture operation failed"
            raise RequestError(
                message,
                self.last_exchange,
                record(envelope.get("private_failure", {})),
            )
        return record(envelope.get("result"))
