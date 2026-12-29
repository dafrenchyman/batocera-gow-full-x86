"""Preserve validation contracts through actual owned boundaries."""

import base64
import json
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.host.qualification.installed import installed_command
from batocera_gow.runtime.diagnostics.system import stock
from batocera_gow.runtime.diagnostics.system.cases import expected_steps
from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.diagnostics.system.validation import validate_system_probe
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection

from .archive import retain_failed_probe
from .fixtures import FIXTURE, V43, V44


def test_bad_duckstation_metadata_raw_facts_reach_mandatory_host_consumer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real malformed helper output survives parse refusal and guest removal."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    native_spawn = subprocess.Popen

    def spawn(
        _arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.Popen[bytes]:
        child = native_spawn(
            [sys.executable, str(FIXTURE), "23"],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        return child

    try:
        with monkeypatch.context() as boundary:
            boundary.setattr(
                "batocera_gow.runtime.diagnostics.emulators.metadata.command.subprocess.Popen",
                spawn,
            )
            with pytest.raises(RuntimeError, match="Actual DuckStation metadata"):
                evidence.run(
                    "stock-api", lambda: stock.stock_duckstation_metadata(setup)
                )
    finally:
        evidence.close()
    retained = retain_failed_probe(directory, tmp_path / "retained")
    operation = json.loads((retained / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    metadata = operation["duckstation_metadata"]
    assert metadata["role"] == "duckstation"
    assert metadata["requested_argv"] == ["/usr/bin/duckstation-qt", "-version"]
    assert metadata["returncode"] == 23
    assert metadata["exit_observed"] is True
    assert metadata["parent"] == os.getpid()
    assert metadata["start"] > 0
    assert metadata["process_coverage"] == "observed"
    assert metadata["stdout_eof"] is True
    assert metadata["stderr_eof"] is True
    assert base64.b64decode(metadata["stdout_base64"]) == b"child stdout\x00\xff\n"
    assert (
        base64.b64decode(metadata["stderr_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert operation["status"] == "failed"
    metadata_path = retained / "system-operations.json"
    missing = json.loads(metadata_path.read_bytes())
    del missing["operations"][0]["duckstation_metadata"]
    metadata_path.write_text(json.dumps(missing), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected a JSON object"):
        validate_system_probe(
            definition=get_case("system/packaged-runtime"),
            row={"selection": V43.record(), "behavior": "failed"},
            probe=json.loads((retained / "system-probe.json").read_bytes()),
            directory=retained,
        )
    missing["operations"][0]["status"] = "passed"
    del missing["operations"][0]["duckstation_metadata_entered"]
    metadata_path.write_text(json.dumps(missing), encoding="utf-8")
    with pytest.raises(ValueError, match="Mandatory original DuckStation metadata"):
        validate_system_probe(
            definition=get_case("system/packaged-runtime"),
            row={"selection": V43.record(), "behavior": "failed"},
            probe=json.loads((retained / "system-probe.json").read_bytes()),
            directory=retained,
        )


def test_typed_original_exception_survives_later_publication(tmp_path: Path) -> None:
    """An original OS cause and bytes are not replaced by a generic failed flag."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)

    def refuse() -> None:
        os.write(2, b"private pre-refusal bytes\x00\xff\n")
        try:
            (tmp_path / "missing-input").read_bytes()
        except FileNotFoundError as error:
            message = "named production refusal"
            raise RuntimeError(message) from error

    try:
        with pytest.raises(RuntimeError, match="named production refusal"):
            evidence.run("production-refusal", refuse)
    finally:
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    assert operation["original_failure"]["message"] == "named production refusal"
    assert operation["original_failure"]["cause"]["class"] == "FileNotFoundError"
    assert operation["original_failure"]["cause"]["errno"] == 2
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"private pre-refusal bytes\x00\xff\n"
    )


@pytest.mark.parametrize("selection", [V43, V44])
def test_startup_leaves_are_independent_system_and_all_members(
    selection: ImageSelection,
) -> None:
    """Exact leaves and mixed groups select the actual declared adapter once."""
    expected = {
        "system/packaged-runtime",
        "system/userdata-lifecycle",
        "system/userdata-refusals",
        "system/configuration-refusals",
    }
    selected = resolve_selectors(("system", "all", "system/userdata-lifecycle"))
    assert expected <= {case.id for case in selected}
    for identifier in expected:
        definition = get_case(identifier)
        assert definition.applicable(selection)
        assert definition.adapter == "device-free-system"
        assert [case.id for case in resolve_selectors((identifier,))] == [identifier]
        assert "system-probe.json" in {
            item.name for item in definition.evidence(selection)
        }
        assert installed_command(identifier)[1:3] == ("run", identifier)
    assert (
        "legacy-session-backend"
        in expected_steps("system/configuration-refusals", selection)
    ) == (selection.release == "44")


def test_success_json_without_original_operations_is_not_admitted(
    tmp_path: Path,
) -> None:
    """A passing envelope cannot replace the child's required original evidence."""
    definition = get_case("system/packaged-runtime")
    probe: dict[str, object] = {
        "schema": 1,
        "case_id": definition.id,
        "selection": V43.record(),
        "status": "passed",
    }
    with pytest.raises(FileNotFoundError):
        validate_system_probe(
            definition=definition,
            row={"selection": V43.record(), "behavior": "passed"},
            probe=probe,
            directory=tmp_path,
        )
    with pytest.raises(ValueError, match="Not an installed startup-system case"):
        installed_command("system/unimplemented")
