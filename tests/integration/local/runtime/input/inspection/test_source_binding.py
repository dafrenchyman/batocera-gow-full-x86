"""Test source binding."""

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.input.inspection import reader as native_checks
from batocera_gow.runtime.input.admission import DiagnosticError
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)


def test_native_inspection_does_not_trust_unbound_application_source_copy(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither a root-path lookalike nor an app report opts into source authority."""
    prepare_native_runtime(runtime_files, monkeypatch)
    receipt = runtime_files.root / "run/gow-full-x86-native/keyboard.json"
    receipt.parent.mkdir()
    receipt.write_bytes(b"invalid unbound receipt, must not be read")
    observed = runtime_files.inspect(
        {"source_report": {"phase": "live", "source_live": True}}
    )
    assert "keyboard_source" not in observed
    assert [record(item)["pid"] for item in sequence(observed["uinput_actors"])] == [22]
    assert receipt.read_bytes() == b"invalid unbound receipt, must not be read"


def test_native_inspection_requires_explicit_valid_source_binding(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An explicit malformed binding refuses rather than dropping source inspection."""
    prepare_native_runtime(runtime_files, monkeypatch)
    runtime_files.keyboard_lock(monkeypatch)
    with pytest.raises(
        DiagnosticError, match="Native keyboard source observation refused"
    ):
        runtime_files.inspect({"keyboard_source": None})
    result = native_checks.inspection(
        {
            "uid": 1000,
            "gid": 1000,
            "inventory": runtime_files.inventory,
            "native_init": runtime_files.init_identity,
            "keyboard_source": None,
        }
    )
    assert result == {
        "ok": False,
        "inspection_failure": {"code": "native-keyboard-source"},
    }


@pytest.mark.parametrize("gate", ["credentials", "native-init", "lifetime"])
def test_keyboard_opt_in_cannot_bypass_native_application_or_init_lifetime_gates(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    gate: str,
) -> None:
    """Strict app/init refusal precedes any added diagnostic source authority."""
    prepare_native_runtime(runtime_files, monkeypatch)
    runtime_files.keyboard_lock(monkeypatch)
    if gate == "credentials":
        runtime_files.process(
            24,
            23,
            [1000],
            "/usr/bin/emulationstation",
            fields={"CapBnd": "0000000000000001"},
        )
        message = "Capability-free non-root app ancestry not observed"
    elif gate == "native-init":
        runtime_files.init_identity = {"start_time_ticks": 100}
        message = "Native owned init identity is not established"
    else:
        child = runtime_files.child(22)

        def exit_required_actor(pid: int) -> None:
            if pid == 22:
                runtime_files.before_pin = None
                child.terminate()
                child.wait(timeout=5)

        runtime_files.before_pin = exit_required_actor
        message = "Native display/input roots are no longer live"
    with pytest.raises(DiagnosticError, match=message):
        runtime_files.inspect({"keyboard_source": None})
