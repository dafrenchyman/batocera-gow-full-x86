"""Borrow parent Wayland socket policy without taking its lifetime."""

import socket
from pathlib import Path

import pytest

from batocera_gow.runtime.session import entrypoint as runtime


def test_wayland_connection_borrows_socket_permissions_and_owns_only_connection(
    tmp_path: Path,
) -> None:
    """Connect locally without relaxing the server's directory or socket mode."""
    path = tmp_path / "wayland-fixture"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(path))
        server.listen(1)
        path.chmod(0o600)
        before = path.stat().st_mode, tmp_path.stat().st_mode
        with runtime.connect_wayland(
            {"XDG_RUNTIME_DIR": str(tmp_path), "WAYLAND_DISPLAY": path.name}
        ) as connection:
            accepted, _ = server.accept()
            with accepted:
                connection.sendall(b"owned-session")
                assert accepted.recv(32) == b"owned-session"
                assert connection.gettimeout() is None
        assert path.exists()
        assert (path.stat().st_mode, tmp_path.stat().st_mode) == before
    with pytest.raises(RuntimeError, match="WAYLAND_DISPLAY is missing"):
        runtime.connect_wayland({})
