"""Exercise Desktop against an authenticated, exclusively owned Xvfb server."""

import ctypes
import ctypes.util
import os
import secrets
import select
import shutil
import signal
import struct
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest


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
            "-m",
            "tests.integration.local.runtime.frontend.desktop_observation",
            library,
            display,
            mode,
        ],
        cwd=Path(__file__).resolve().parents[5],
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


@pytest.mark.parametrize(
    "mode",
    [
        "destroyed",
        "malformed",
        "foreign-errors",
        "render",
        "menu-window",
        "native-listener",
    ],
)
def test_actual_x11_observation_survives_only_expected_window_loss(
    owned_x11: tuple[str, str, Path], mode: str
) -> None:
    """Keep real Xlib observations usable after expected resource loss."""
    completed = run_desktop(owned_x11, mode)
    assert completed.returncode == 0, completed.stderr


def test_native_pointer_query_distinguishes_target_from_keyboard_focus(
    owned_x11: tuple[str, str, Path],
) -> None:
    """A covering window changes the real X11 target without moving key focus."""
    completed = run_desktop(owned_x11, "native-pointer-target")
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


def test_managed_receiver_waits_for_actual_mapping_before_focusing(
    owned_x11: tuple[str, str, Path],
) -> None:
    """A delayed external manager must not kill or prematurely ready the consumer."""
    completed = run_desktop(owned_x11, "receiver-managed")
    assert completed.returncode == 0, completed.stderr


def test_managed_receiver_refuses_unviewable_window_and_retains_borrowed_display(
    owned_x11: tuple[str, str, Path],
) -> None:
    """Original acquisition expiry destroys the window without closing its caller."""
    completed = run_desktop(owned_x11, "receiver-unviewable")
    assert completed.returncode == 0, completed.stderr


def test_unmanaged_receiver_does_not_require_window_manager_mapping(
    owned_x11: tuple[str, str, Path],
) -> None:
    """The legacy owned connection remains focused without any WM MapRequest."""
    completed = run_desktop(owned_x11, "receiver-legacy")
    assert completed.returncode == 0, completed.stderr


def test_visual_validation_uses_the_actual_connection_screen(
    owned_x11: tuple[str, str, Path],
) -> None:
    """Real two-screen Xlib rejects a valid visual belonging to another screen."""
    library, display, authority = owned_x11
    completed = subprocess.run(  # noqa: S603 - Execute the controlled two-screen Xlib program.
        [
            sys.executable,
            str(Path(__file__).parent / "executable_fixtures/visual_screen.py"),
            library,
            display,
        ],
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


@pytest.mark.parametrize(
    "mode", ["failure-pair", "failure-pair-loss", "failure-pair-stale"]
)
def test_pre_stop_failure_pair_uses_actual_authenticated_ximages(
    owned_x11: tuple[str, str, Path], mode: str
) -> None:
    """Retain real pixels or partial failure without a replacement application."""
    completed = run_desktop(owned_x11, mode)
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("close_before_loss", [True, False])
def test_geometry_connection_lifetime_contains_native_fatal_publication_loss(
    owned_x11: tuple[str, str, Path], *, close_before_loss: bool
) -> None:
    """Real Xlib exit cannot reach Python finally; healthy early close survives."""
    library, display, authority = owned_x11
    candidates = [
        int(child)
        for child in Path(f"/proc/self/task/{os.getpid()}/children").read_text().split()
        if str(authority).encode()
        in Path(f"/proc/{child}/cmdline").read_bytes().split(b"\0")
    ]
    assert len(candidates) == 1
    pid = candidates[0]
    arguments = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    assert str(authority).encode() in arguments
    status = Path(f"/proc/{pid}/status").read_text().splitlines()
    assert f"PPid:\t{os.getpid()}" in status
    mode = (
        "geometry-close-before-loss"
        if close_before_loss
        else "geometry-close-after-loss"
    )
    # Only the owned display/library and fixed fixture enter this subprocess.
    process = subprocess.Popen(  # noqa: S603
        [
            sys.executable,
            "-m",
            "tests.integration.local.runtime.frontend.desktop_observation",
            library,
            display,
            mode,
        ],
        cwd=Path(__file__).resolve().parents[5],
        env=dict(os.environ, DISPLAY=":0", XAUTHORITY=str(authority)),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    descriptor = os.pidfd_open(pid)
    try:
        assert process.stdout is not None
        assert select.select([process.stdout], [], [], 5)[0]
        assert process.stdout.readline() == "ready\n"
        signal.pidfd_send_signal(descriptor, signal.SIGTERM)
        assert select.select([descriptor], [], [], 3)[0]
        stdout, stderr = process.communicate("close\n", timeout=5)
        if close_before_loss:
            assert process.returncode == 0
            assert stdout == "python-finally\npublished\n"
            assert stderr == ""
        else:
            assert process.returncode == 1
            assert stdout == ""
            assert "XIO:  fatal IO error" in stderr
    finally:
        os.close(descriptor)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=3)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()
