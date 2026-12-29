"""Exercise installed policy controls against real owned files, not stock mocks."""

import base64
import copy
import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.diagnostics.system.timing import scenarios as timing_scenarios
from batocera_gow.runtime.diagnostics.system.timing.contracts import (
    OWNERSHIP_STEPS,
    REFUSAL_STEPS,
)
from batocera_gow.runtime.diagnostics.system.timing.policy import run_policy_control
from batocera_gow.runtime.diagnostics.system.timing.validation import (
    validate_timing_observation,
)
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.selection import profile_selection


@pytest.mark.parametrize("name", OWNERSHIP_STEPS)
def test_policy_transitions_retain_journal_and_protected_metadata(
    tmp_path: Path, name: str
) -> None:
    """Real supplier transitions preserve user bytes and relinquished ownership."""
    observed = run_policy_control(name=name, root=tmp_path)
    validate_timing_observation(name, observed)
    assert observed["scope"] == "nominal-policy-fixture"
    assert observed["protected_before"] == observed["protected_after"]


@pytest.mark.parametrize("name", REFUSAL_STEPS)
def test_named_refusals_reach_the_production_boundary_without_writes(
    tmp_path: Path, name: str
) -> None:
    """Damaged files and reader stacks refuse for their intended original cause."""
    observed = run_policy_control(name=name, root=tmp_path)
    validate_timing_observation(name, observed)
    assert observed["before"] == observed["after"]
    if name.startswith("reader-"):
        assert object_record(observed["inspection"])["agrees"] is False
    else:
        assert object_record(observed["original_failure"])["class"] in (
            "RuntimeError",
            "ValueError",
            "OSError",
            "NotADirectoryError",
        )


def test_saved_policy_pass_cannot_hide_changed_protected_bytes(tmp_path: Path) -> None:
    """The consumer compares retained operands instead of trusting a pass flag."""
    observed = run_policy_control(name="ownership-lf", root=tmp_path)
    damaged = copy.deepcopy(observed)
    damaged["protected_after"] = {"fabricated": {"kind": "absent"}}
    with pytest.raises(ValueError, match="protected"):
        validate_timing_observation("ownership-lf", damaged)


def test_saved_refusal_cannot_substitute_an_unrelated_error(tmp_path: Path) -> None:
    """A random failure does not satisfy the interrupted-journal boundary."""
    observed = run_policy_control(name="pending-journal", root=tmp_path)
    observed["original_failure"] = {
        "class": "RuntimeError",
        "message": "unrelated launcher failure",
    }
    with pytest.raises(ValueError, match="boundary"):
        validate_timing_observation("pending-journal", observed)


def test_saved_owned_transition_requires_real_policy_and_journal(
    tmp_path: Path,
) -> None:
    """Correct disposition strings cannot conceal a missing persisted assignment."""
    observed = run_policy_control(name="ownership-crlf", root=tmp_path)
    states = observed["states"]
    assert isinstance(states, list)
    damaged = object_record(states[-1])
    damaged["policy"] = {"kind": "absent"}
    states[-1] = damaged
    with pytest.raises(ValueError, match="policy"):
        validate_timing_observation("ownership-crlf", observed)


def assert_failed_operands(
    evidence: ProbeEvidence, retained: dict[str, object]
) -> None:
    """Original protected bytes and the intended refusal survive shared reporting."""
    failure_record = evidence.operations[0]["original_failure"]
    assert isinstance(failure_record, dict)
    operands = failure_record["operands"]
    assert isinstance(operands, dict)
    assert operands["changed_paths_truncated"] is False
    assert "interrupted timing ownership" in str(operands["expected_refusal"])
    changes = operands["changes"]
    assert isinstance(changes, dict)
    assert changes
    before = object_record(retained["before"])
    after = object_record(retained["after"])
    for path, change in changes.items():
        assert path in operands["changed_paths"]
        assert (
            change["before"]["bytes_base64"]
            == object_record(before[path])["bytes_base64"]
        )
        if object_record(after[path]).get("kind") == "file":
            assert (
                change["after"]["bytes_base64"]
                == object_record(after[path])["bytes_base64"]
            )
        else:
            assert object_record(after[path])["byte_limit"] == 1024 * 1024
            assert "comparison bound" in str(operands["diagnostic_failures"])


@pytest.mark.parametrize("fault", ["mutate", "oversize"])
def test_mutated_refusal_operands_survive_failed_child_and_fixture_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """The parent admits failure evidence independently of a real child's exit."""
    home = tmp_path / "home"
    home.mkdir()
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    monkeypatch.setattr(timing_scenarios, "HOME", home)
    monkeypatch.setenv("PUID", str(os.geteuid()))
    monkeypatch.setenv("PGID", str(os.getegid()))
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(profile_selection("batocera-v43.1-generic"), evidence)
    setup.uid = os.geteuid()
    setup.environment = dict(os.environ)
    fixture = Path(__file__).with_name("refusal_fixture.py")
    command = setup.command

    def fixture_command(
        argv: Sequence[str],
        *,
        app: bool = False,
        environment: Mapping[str, str] | None = None,
        timeout: float = 60,
    ) -> subprocess.CompletedProcess[bytes]:
        del argv, app
        return command(
            [sys.executable, str(fixture), fault, str(home)],
            environment=environment,
            timeout=timeout,
        )

    monkeypatch.setattr(setup, "command", fixture_command)
    monkeypatch.setattr(timing_scenarios, "initialize", lambda _: {})
    monkeypatch.setattr(
        timing_scenarios, "timing_steps", lambda _: ("pending-journal",)
    )

    def step(_name: str, action: Callable[[], dict[str, object]]) -> None:
        action()

    try:
        with pytest.raises(RuntimeError, match="child failed"):
            evidence.run(
                "pending-journal",
                lambda: timing_scenarios.timing_cases(
                    setup, step, "system/timing/refusals"
                ),
            )
        retained = json.loads(
            (directory / "system-timing-pending-journal.json").read_bytes()
        )
        assert retained["status"] == "failed"
        assert "interrupted timing ownership" in retained["original_failure"]["message"]
        assert "protected state" in retained["control_failure"]["message"]
        assert retained["before"] != retained["after"]
        path = next(
            name for name in retained["before"] if name.endswith("batocera.conf")
        )
        before = base64.b64decode(retained["before"][path]["bytes_base64"])
        after_record = retained["after"][path]
        if fault == "mutate":
            after = base64.b64decode(after_record["bytes_base64"])
            assert after == before + b"# unexpected protected mutation\n"
        else:
            assert after_record["kind"] == "unavailable"
            assert after_record["byte_limit"] == 1024 * 1024
            assert "comparison bound" in after_record["diagnostic_failure"]["message"]
        assert not Path(path).exists()
        assert setup.children[-1]["exit"] != 0
        assert not (home / ".system-timing-pending-journal.json").exists()
        with pytest.raises(ValueError, match=r"failed|protected state"):
            validate_timing_observation("pending-journal", retained)
        assert_failed_operands(evidence, retained)
    finally:
        setup.supervisor.close()
        evidence.close()
