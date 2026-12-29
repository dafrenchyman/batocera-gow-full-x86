"""Test admission."""

import errno
import importlib.machinery
import importlib.util
import os
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .global_patches import patch_original_global


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize(
    "package", ["missing", "not-package", "ambiguous", "wrong-origin"]
)
def test_probe_run_refuses_untrusted_stock_package_before_selecting_media_or_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, package: str, release: str
) -> None:
    """Reject missing, ambiguous or shadowed selected stock before media/input."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    module_name = "configgen" if release == "43.1" else "batocera_launch"
    package_root = tmp_path / module_name
    package_root.mkdir()
    launcher = package_root / (
        "emulatorlauncher.py" if release == "43.1" else "launch.py"
    )
    launcher.write_bytes(b"changed stock source with private path")
    specification = importlib.machinery.ModuleSpec(
        module_name, loader=None, is_package=True
    )
    specification.submodule_search_locations = {
        "missing": [],
        "not-package": None,
        "ambiguous": [str(package_root), str(tmp_path / "other")],
        "wrong-origin": [str(package_root)],
    }[package]
    lease_observations: list[str] = []

    def permit() -> None:
        lease_observations.append("valid")

    def find(name: str) -> importlib.machinery.ModuleSpec | None:
        assert name == module_name
        return None if package == "missing" else specification

    patch_original_global(monkeypatch=monkeypatch, name="input_permitted", value=permit)
    monkeypatch.setattr(importlib.util, "find_spec", find)
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        catalog_path=tmp_path / "absent-private-catalog",
        image_selection=selection,
    )
    expected = "Selected stock launcher package origin differs"
    with pytest.raises(ProbeError, match=expected) as rejected:
        probe.run()
    assert str(rejected.value) == expected
    assert lease_observations == ["valid"]
    assert probe.pad is None
    assert probe.launcher is None
    assert probe.desktop is None
    assert probe.result["native_device_consumption"] == {"status": "untested"}
    assert "media" not in probe.result
    assert not (tmp_path / "selection.json").exists()
    assert launcher.read_bytes() == b"changed stock source with private path"


@pytest.mark.parametrize(
    "fault",
    ["not-ready", "foreign-uid", "malformed-approval", "unapproved", "ordinary-file"],
)
def test_final_source_requires_owned_transport_approval_and_native_event_node(
    tmp_path: Path, fault: str
) -> None:
    """A real current PID or ordinary readable file does not grant native ownership."""
    ordinary = tmp_path / "private-file"
    ordinary.write_bytes(b"unrelated content")
    report: dict[str, object] = {
        "app_uid": os.getuid(),
        "approved_process_ids": [os.getpid()],
        "final": {
            "source_pid": os.getpid(),
            "node": str(ordinary),
            "sysname": "fixture",
        },
    }
    if fault == "foreign-uid":
        report["app_uid"] = os.getuid() + 1
    elif fault == "malformed-approval":
        report["approved_process_ids"] = "private approval text"
    elif fault == "unapproved":
        report["approved_process_ids"] = []
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    with pytest.raises(ProbeError) as rejected:
        probe.input_route.pin_final(None if fault == "not-ready" else report)
    assert "private" not in str(rejected.value)
    assert probe.final_fd is None
    assert probe.final_identity is None
    assert ordinary.read_bytes() == b"unrelated content"


def test_changed_pinned_start_identity_records_numeric_failure_without_private_text(
    tmp_path: Path,
) -> None:
    """A live pidfd cannot excuse a different process-start identity."""
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    start = process_stat(os.getpid())[1]
    probe.emulator_identity = ProcessIdentity(os.getpid(), start + 1)
    probe.emulator_fd = os.pidfd_open(os.getpid())
    descriptor = probe.emulator_fd
    try:
        with pytest.raises(ProbeError, match="start identity changed"):
            probe.observation.observe_pinned_lifetime(probe.emulator_identity)
        failure = probe.process_observation_failure
        assert failure is not None
        assert failure["pid"] == os.getpid()
        assert failure["expected_start"] == start + 1
        assert failure["current_start"] == start
        assert failure["pidfd_live"] is True
        assert failure["errno"] is None
        assert set(failure) == {
            "role",
            "pid",
            "expected_start",
            "pidfd_live",
            "proc_state",
            "current_start",
            "errno",
        }
        assert "cmdline" not in failure
        assert "environment" not in failure
    finally:
        probe.cleanup.close_process_observers([])
    with pytest.raises(OSError, match=r"\[Errno 9\] Bad file descriptor") as closed:
        os.fstat(descriptor)
    assert closed.value.errno == errno.EBADF
