"""Verify fixed legacy metadata using owned real sockets and filesystem operands."""

import json
import os
import socket
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.legacy import (
    metadata as legacy_hotkey_metadata,
)
from batocera_gow.runtime.diagnostics.emulators.legacy.reader import (
    observe_legacy_daemon_reader,
)
from batocera_gow.runtime.input.process_pins import process_stat
from tests.integration.local.runtime.diagnostics.emulators.probe_helpers import (
    legacy_hotkey_metadata_smoke as metadata_fixture,
)


@pytest.mark.parametrize("mode", metadata_fixture.NETLINK_CASES)
def test_fixed_netlink_metadata_preserves_privacy_and_refuses_churn(
    tmp_path: Path, mode: str
) -> None:
    """Kernel socket joins refuse zero/multiple/replaced/overflowing observations."""
    metadata_fixture.netlink_case(tmp_path, mode, fixture_table=True)


@pytest.mark.parametrize("mode", metadata_fixture.OPERAND_CASES)
def test_fixed_helper_mapping_metadata_refuses_unsafe_or_changed_operands(
    tmp_path: Path, mode: str
) -> None:
    """No extra input reader or raw private mapping may accompany fixed metadata."""
    metadata_fixture.operand_case(tmp_path, mode)


@pytest.mark.parametrize("mode", ["missing", "socket", "symlink", "changed"])
def test_fixed_control_metadata_never_claims_constructor_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Later path presence, absence and replacement never become historical proof."""
    helper = tmp_path / "helper"
    helper.write_bytes(b"private input must never be consumed")
    private = tmp_path / "private"
    private.write_bytes(b"private control target must never be read")
    control = tmp_path / "control"
    original_path = Path
    visits = 0
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as owned:
        if mode in ("socket", "changed"):
            owned.bind(str(control))
        elif mode == "symlink":
            control.symlink_to(private)

        def boundary(value: str) -> Path:
            nonlocal visits
            if value == f"/proc/{os.getpid()}/root/run/udev/control":
                visits += 1
                if mode == "changed" and visits == 2:
                    control.unlink()
                    control.write_bytes(b"private replacement")
                return control
            return original_path(value)

        monkeypatch.setattr(legacy_hotkey_metadata, "Path", boundary)
        pidfd = os.pidfd_open(os.getpid())
        try:
            observed = observe_legacy_daemon_reader(
                os.getpid(), process_stat(os.getpid())[1], pidfd, helper
            )
        finally:
            os.close(pidfd)
    metadata = observed["udev_control"]
    assert isinstance(metadata, dict)
    assert observed["status"] == "complete"
    assert metadata["status"] == (
        "unknown"
        if mode == "changed"
        else "missing"
        if mode == "missing"
        else "observed"
    )
    if mode != "changed":
        assert metadata["constructor_state_known"] is False
    if mode in ("socket", "symlink"):
        assert metadata["kind"] == ("socket" if mode == "socket" else "other")
    assert "private" not in json.dumps(observed)
    assert private.read_bytes() == b"private control target must never be read"
