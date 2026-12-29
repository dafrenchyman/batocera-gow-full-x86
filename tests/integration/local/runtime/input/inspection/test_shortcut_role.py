"""Test shortcut role."""

import json
import os
import stat
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.input.inspection import reader as native_checks
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.inspection import stock_shortcut_inspection
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)
from tests.integration.local.runtime.input.inspection.shortcut_fixtures import (
    prepare_shortcut_runtime,
)


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "empty-action-only",
        "empty-inactive-no-output",
        "linked",
        "inheritable",
        "capability-growth",
        "wrong-alias",
        "wrong-parent",
        "wrong-start",
        "unknown-key",
        "bounding-capability",
        "unknown-root-creator",
        "unknown-app-creator",
        "inactive-creator",
        "stopped-creator",
        "raw-authority",
        "child-exit",
        "wrong-command",
        "state-owner",
        "state-mode",
        "constructing",
        "unknown-other-root-creator",
        "creator-growth-during-inspection",
        "extra-link",
        "route-missing",
        "route-generation",
        "route-final-identity",
        "final-capability-loss",
        "stock-missing-source",
        "stock-active-diff",
        "stock-wrong-daemon",
    ],
)
def test_shortcut_role_uses_independent_process_alias_and_kernel_observations(  # noqa: C901, PLR0912, PLR0915 - one independent baseline checks every closed-set mutation without weakening assertions.
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """Real child lifetime/deleted FD, modeled kernel boundary, never UInput proof."""
    prepare_native_runtime(runtime_files, monkeypatch)
    original_descriptors = {path.name for path in Path("/proc/self/fd").iterdir()}
    state = prepare_shortcut_runtime(runtime_files, monkeypatch, damage)
    runtime = runtime_files.root / "run/gow-full-x86-native"
    publication = runtime / "shortcut-state.json"
    original_status = (
        runtime_files.root / "run/gow-full-x86-input-transport.json"
    ).read_bytes()
    if damage == "wrong-alias":
        state["grant_identity"] = [1, 999999, os.makedev(10, 223)]
    elif damage in ("wrong-parent", "wrong-start"):
        child_identity = record(state["child"])
        child_identity["parent" if damage == "wrong-parent" else "start"] = 999
        state["child"] = child_identity
    elif damage == "unknown-key":
        state["app_provided_creator"] = True
    elif damage == "constructing":
        state = {
            "schema": 1,
            "generation": 1,
            "phase": "constructing",
            "uid": 1000,
            "gid": 1000,
        }
    elif damage in ("state-owner", "state-mode"):
        values = list(runtime_files.devices[publication])
        if damage == "state-owner":
            values[4] = 1000
        else:
            values[0] = stat.S_IFREG | 0o666
        runtime_files.devices[publication] = os.stat_result(values)
    elif damage == "bounding-capability":
        status = runtime_files.root / "proc/42/status"
        status.write_text(
            status.read_text(encoding="utf-8").replace(
                "CapBnd:\t0000000000000000", "CapBnd:\t0000000000000001"
            ),
            encoding="utf-8",
        )
    elif damage in ("unknown-root-creator", "unknown-app-creator"):
        pid = 1 if damage == "unknown-root-creator" else 24
        extra = runtime_files.root / f"proc/{pid}/fd/77"
        extra.touch()
        runtime_files.devices[extra] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    elif damage == "unknown-other-root-creator":
        runtime_files.process(
            70,
            1,
            [],
            "/usr/bin/unrelated",
            fields={"Uid": "0\t0\t0\t0", "Gid": "0\t0\t0\t0"},
        )
        extra = runtime_files.root / "proc/70/fd/77"
        extra.parent.mkdir()
        extra.touch()
        runtime_files.devices[extra] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    elif damage in ("inactive-creator", "stopped-creator"):
        state = {
            "schema": 1,
            "generation": 1,
            "uid": 1000,
            "gid": 1000,
            "phase": damage.removesuffix("-creator"),
        }
    elif damage == "raw-authority":
        node = runtime_files.root / "dev/uinput"
        info = runtime_files.devices[node]
        values = list(info)
        values[0] = info.st_mode | 0o006
        runtime_files.devices[node] = os.stat_result(values, {"st_rdev": info.st_rdev})
    elif damage == "child-exit":
        child = runtime_files.children[42]
        child.terminate()
        child.wait(timeout=5)
    elif damage == "wrong-command":
        (runtime_files.root / "proc/42/cmdline").write_bytes(b"python3\0untrusted.py\0")
    publication.write_text(json.dumps(state), encoding="utf-8")
    if damage in ("none", "empty-action-only", "empty-inactive-no-output"):
        observed = runtime_files.inspect({"shortcut_input": {"creator": 99999}})
        assert record(observed["shortcut_input"]) == state
        assert [
            record(item)["pid"] for item in sequence(observed["uinput_actors"])
        ] == [22]
        assert record(observed["native_input"]) == runtime_files.status
    elif damage == "route-missing":
        with pytest.raises(FileNotFoundError):
            runtime_files.inspect({"shortcut_input": {"creator": 99999}})
    else:
        with pytest.raises((DiagnosticError, ProcessLookupError)):
            runtime_files.inspect({"shortcut_input": {"creator": 99999}})
    assert (
        runtime_files.root / "run/gow-full-x86-input-transport.json"
    ).read_bytes() == original_status
    runtime_files.close()
    assert {
        path.name for path in Path("/proc/self/fd").iterdir()
    } == original_descriptors


def test_shortcut_transition_lock_precedes_the_complete_inspection_snapshot(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A constructor transition cannot expose a partial role as a ready snapshot."""
    prepare_native_runtime(runtime_files, monkeypatch)
    prepare_shortcut_runtime(runtime_files, monkeypatch, "none")
    monkeypatch.setattr(
        "batocera_gow.runtime.input.inspection.KEYBOARD_LOCK_TIMEOUT", 0.0
    )
    with (
        stock_shortcut_inspection(),
        pytest.raises(DiagnosticError, match="shortcut creator observation refused"),
    ):
        runtime_files.inspect()
    assert record(runtime_files.inspect()["shortcut_input"])["phase"] == "running"


def test_shortcut_schema_failure_has_a_bounded_nonprivate_reader_error(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A root publication error never copies arbitrary state into the envelope."""
    prepare_native_runtime(runtime_files, monkeypatch)
    state = prepare_shortcut_runtime(runtime_files, monkeypatch, "none")
    state["private-invalid-key"] = "private-untrusted-state-value"
    publication = runtime_files.root / "run/gow-full-x86-native/shortcut-state.json"
    publication.write_text(json.dumps(state), encoding="utf-8")
    result = native_checks.inspection(
        {
            "uid": 1000,
            "gid": 1000,
            "inventory": runtime_files.inventory,
            "native_init": runtime_files.init_identity,
        }
    )
    assert result == {
        "ok": False,
        "inspection_failure": {"code": "native-shortcut-creator"},
    }
