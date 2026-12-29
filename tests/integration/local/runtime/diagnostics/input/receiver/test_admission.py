"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    native_pointer,
    pointer,
    polling,
    preparation,
    x11_receiver,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)


@pytest.mark.parametrize("payload", ["[]", '{"sources":{}}', '{"sources":[1]}'])
def test_status_rejects_malformed_record_arrays_without_allocating_resources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: str
) -> None:
    """Malformed supervisor JSON must fail before any device or child allocation."""
    status = tmp_path / "status.json"
    status.write_text(payload, encoding="utf-8")
    status.chmod(0o600)
    monkeypatch.setattr(preparation, "STATUS", status)
    # The file owner is the only simulated credential; JSON and mode checks are real.
    original_lstat = Path.lstat

    def owned_stat(path: Path) -> os.stat_result:
        info = original_lstat(path)
        if path == status:
            values = list(info)
            values[4] = 0
            return type(info)(values)
        return info

    monkeypatch.setattr(Path, "lstat", owned_stat)
    probe = probe_owner.Probe()
    with pytest.raises(evidence.ProbeError, match="diagnostic JSON"):
        probe.status()
    assert probe.pad is None
    assert probe.evmapy is None


@pytest.mark.parametrize("gate_kind", ["regular", "symlink", "directory", "outside"])
def test_operator_gate_requires_owned_non_symlink_location_before_input(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gate_kind: str,
) -> None:
    """Filesystem presence cannot authorize an escaped or symlinked native gate."""
    directory = tmp_path / "results"
    directory.mkdir()
    gate = directory / "allow-input"
    if gate_kind == "directory":
        gate.mkdir()
    elif gate_kind == "symlink":
        target = tmp_path / "target"
        target.write_bytes(b"operator")
        gate.symlink_to(target)
    elif gate_kind == "outside":
        gate = tmp_path / "outside"
        gate.write_bytes(b"operator")
    else:
        gate.write_bytes(b"operator")
    calls: list[str] = []
    monkeypatch.setenv("GOW_INPUT_TRIAL_GATE", str(gate))
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    monkeypatch.setattr(probe_owner, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(x11_receiver, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(polling, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(preparation, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(
        native_pointer, "input_permitted", lambda: calls.append("lease")
    )
    monkeypatch.setattr(pointer, "input_permitted", lambda: calls.append("lease"))
    probe = probe_owner.Probe()
    if gate_kind == "regular":
        probe.wait_operator_gate(directory)
        assert calls == ["lease"]
        assert probe.result["operator_gate_observed"] is True
    else:
        with pytest.raises(evidence.ProbeError, match="operator gate"):
            probe.wait_operator_gate(directory)
        assert calls == []
        assert "operator_gate_observed" not in probe.result


@pytest.mark.parametrize("kind", ["missing", "symlink", "writable"])
def test_supervisor_status_refuses_unsafe_file_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Do not adopt status from a symlink or a group-writable directory entry."""
    status = tmp_path / "status.json"
    monkeypatch.setattr(preparation, "STATUS", status)
    if kind == "symlink":
        target = tmp_path / "foreign-status"
        target.write_text('{"sources":[]}', encoding="utf-8")
        status.symlink_to(target)
    elif kind == "writable":
        status.write_text('{"sources":[]}', encoding="utf-8")
        status.chmod(0o666)
    probe = probe_owner.Probe()
    if kind == "missing":
        assert probe.status() == {}
    else:
        with pytest.raises(evidence.ProbeError, match="unsafe supervisor status"):
            probe.status()
    assert probe.pad is None
    assert probe.work is None


@pytest.mark.parametrize("timeout", [-1, float("inf"), float("nan")])
def test_unbounded_polling_is_refused_before_observation_or_lease(
    monkeypatch: pytest.MonkeyPatch, timeout: float
) -> None:
    """Bad timing configuration cannot create an unbounded native observation."""
    calls: list[str] = []
    monkeypatch.setattr(probe_owner, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(x11_receiver, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(polling, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(preparation, "input_permitted", lambda: calls.append("lease"))
    monkeypatch.setattr(
        native_pointer, "input_permitted", lambda: calls.append("lease")
    )
    monkeypatch.setattr(pointer, "input_permitted", lambda: calls.append("lease"))

    def observe() -> bool:
        calls.append("observe")
        return True

    with pytest.raises(evidence.ProbeError, match="finite and nonnegative"):
        polling.wait_for("fixture", observe, timeout)
    assert calls == []
