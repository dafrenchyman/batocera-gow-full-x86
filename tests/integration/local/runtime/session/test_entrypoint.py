"""Retain startup failure causes and reclaim only owned transients."""

import socket
import stat

import pytest

from .startup_fixtures import StartupBoundary
from .state_fixtures import ApplianceFiles


@pytest.mark.parametrize(
    "failure", ["metadata", "transient", "wayland", "exec", "replacement"]
)
@pytest.mark.parametrize("debug", ["0", "1"])
def test_entrypoint_failure_reclaims_only_owned_private_transients(
    failure: str, files: ApplianceFiles, monkeypatch: pytest.MonkeyPatch, debug: str
) -> None:
    """Revoke startup allocations without touching Wolf or replacement inodes."""
    boundary = StartupBoundary(files, failure, monkeypatch)
    boundary.environment["GOW_DEBUG"] = debug
    shared = boundary.shared
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.settimeout(1)
        if failure in {"exec", "replacement"}:
            server.bind(str(shared / "wayland-fixture"))
            server.listen(1)
        shared_identity = shared.stat().st_ino, stat.S_IMODE(shared.stat().st_mode)
        boundary.invoke_failure()
        if failure in {"exec", "replacement"}:
            accepted, _ = server.accept()
            with accepted:
                accepted.settimeout(1)
                assert accepted.recv(1) == b""
        assert (
            shared.stat().st_ino,
            stat.S_IMODE(shared.stat().st_mode),
        ) == shared_identity
    assert (
        files("/boot/batocera-boot.conf").read_text(encoding="utf-8")
        == "es.resolution=1280x720\n"
    )
    assert (
        files("/initialized").read_text(encoding="utf-8")
        == "state initializer completed\n"
    )
    boundary.assert_transient_cleanup()
    boundary.assert_exec_cleanup()
