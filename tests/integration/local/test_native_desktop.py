"""Exercise Desktop against an authenticated, exclusively owned Xvfb server."""

import ctypes
import ctypes.util
import os
import secrets
import select
import shutil
import struct
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

FIXTURES = Path(__file__).with_name("native_executable_fixtures")


def authority_record(number: bytes, cookie: bytes) -> bytes:
    """Encode one MIT cookie for only the fixture's private authority file."""
    fields = [b"", number, b"MIT-MAGIC-COOKIE-1", cookie]
    return struct.pack("!H", 65535) + b"".join(
        struct.pack("!H", len(field)) + field for field in fields
    )


@pytest.fixture
def owned_x11(tmp_path: Path) -> Iterator[tuple[str, str, Path]]:
    """Start only an authenticated dynamic display and reap its exact process."""
    if os.getuid() == 0:
        pytest.skip("Desktop requires non-root execution")
    executable = shutil.which("Xvfb")
    if executable is None:
        pytest.skip("Xvfb is unavailable")
    library = os.environ.get("GOW_TEST_LIBX11") or ctypes.util.find_library("X11")
    if not library:
        pytest.skip("Host libX11 is unavailable; supply GOW_TEST_LIBX11")
    try:
        ctypes.CDLL(library)
    except OSError:
        if "GOW_TEST_LIBX11" in os.environ:
            raise
        pytest.skip("Host libX11 cannot load; supply GOW_TEST_LIBX11")
    authority = tmp_path / "authority"
    cookie = secrets.token_bytes(16)
    authority.write_bytes(authority_record(b"", cookie))
    authority.chmod(0o600)
    reader, writer = os.pipe()
    try:
        server = subprocess.Popen(  # noqa: S603 - Xvfb is resolved explicitly and owns only fixture state.
            [
                executable,
                "-displayfd",
                str(writer),
                "-screen",
                "0",
                "64x64x24",
                "-screen",
                "1",
                "64x64x24",
                "-nolisten",
                "tcp",
                "-auth",
                str(authority),
            ],
            pass_fds=(writer,),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, ValueError):
        os.close(reader)
        authority.unlink()
        raise
    finally:
        os.close(writer)
    try:
        if not select.select([reader], [], [], 5)[0]:
            pytest.fail("Owned Xvfb did not publish its display within five seconds")
        number = os.read(reader, 64).strip()
        assert number.isdigit(), "Owned Xvfb did not publish a numeric display"
        authority.write_bytes(authority_record(number, cookie))
        yield library, ":" + number.decode("ascii"), authority
    finally:
        os.close(reader)
        try:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        finally:
            authority.unlink()


def run_desktop(
    fixture: tuple[str, str, Path], mode: str, authority: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Contain Xlib default-handler exits and enforce a finite child lifetime."""
    library, display, auth = fixture
    return subprocess.run(  # noqa: S603 - Execute only the controlled Xlib fixture program.
        [
            sys.executable,
            str(FIXTURES / "desktop_observation.py"),
            library,
            display,
            mode,
        ],
        env={
            **os.environ,
            "DISPLAY": ":0",
            "XAUTHORITY": str(authority or auth),
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


@pytest.mark.parametrize("mode", ["destroyed", "malformed", "foreign-errors", "render"])
def test_actual_x11_observation_survives_only_expected_window_loss(
    owned_x11: tuple[str, str, Path], mode: str
) -> None:
    """Keep real Xlib observations usable after expected resource loss."""
    completed = run_desktop(owned_x11, mode)
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize(
    "mode", ["pending-default", "restored-default", "foreign-default"]
)
def test_unrelated_x11_errors_keep_fatal_default_policy(
    owned_x11: tuple[str, str, Path], mode: str
) -> None:
    """Preserve Xlib's fatal policy for errors outside the scoped request."""
    completed = run_desktop(owned_x11, mode)
    assert completed.returncode == 1, completed.stderr
    assert "BadWindow" in completed.stderr


def test_owned_server_refuses_a_different_cookie(
    owned_x11: tuple[str, str, Path], tmp_path: Path
) -> None:
    """Refuse a genuine X11 connection using a different authentication cookie."""
    wrong = tmp_path / "wrong-authority"
    cookie = owned_x11[2].read_bytes()[-16:]
    different_cookie = bytes([cookie[0] ^ 1]) + cookie[1:]
    wrong.write_bytes(
        authority_record(owned_x11[1][1:].encode("ascii"), different_cookie)
    )
    wrong.chmod(0o600)
    try:
        completed = run_desktop(owned_x11, "unauthenticated", wrong)
        assert completed.returncode == 0, completed.stderr
    finally:
        wrong.unlink()


def test_visual_validation_uses_the_actual_connection_screen(
    owned_x11: tuple[str, str, Path],
) -> None:
    """Real two-screen Xlib rejects a valid visual belonging to another screen."""
    library, display, authority = owned_x11
    completed = subprocess.run(  # noqa: S603 - Execute the controlled two-screen Xlib program.
        [sys.executable, str(FIXTURES / "visual_screen.py"), library, display],
        env={
            **os.environ,
            "XAUTHORITY": str(authority),
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
