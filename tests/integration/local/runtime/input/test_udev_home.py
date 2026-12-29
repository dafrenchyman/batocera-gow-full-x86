"""Exercise Wolf's real bind-envelope admission in a private mount namespace."""

import fcntl
import os
import shutil
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest

from batocera_gow.runtime.input.udev_home import WolfUdevHome
from batocera_gow.runtime.session.labwc_services import prepare_private_udev_directory
from tests.integration.local.processes.privileged_coverage import fixture_command


def alter_control(
    control: Path, state: str, uid: int, gid: int, unrelated: Path
) -> socket.socket | None:
    """Arrange actual endpoint shapes; never replace the admission implementation."""
    if state == "nonempty":
        control.write_bytes(b"not a Wolf sentinel")
    elif state == "wrong-mode":
        control.chmod(0o666)
    elif state == "wrong-owner":
        os.chown(control, uid, 0)
    elif state == "wrong-group":
        os.chown(control, 0, gid)
    elif state == "hardlink":
        os.link(control, control.with_name("hardlink"))
    elif state == "symlink":
        control.unlink()
        control.symlink_to(unrelated)
    elif state == "socket":
        control.unlink()
        endpoint = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        endpoint.bind(str(control))
        return endpoint
    return None


def prepare_envelope(
    base: Path, state: str, mount: str, uid: int, gid: int
) -> tuple[Path, Path, Path, socket.socket | None]:
    """Create only this disposable state and bind it inside the private namespace."""
    source = base / "state"
    home, udev = base / "home", base / "udev"
    source.mkdir()
    (source / "udev").mkdir(mode=0o755)
    (source / "udev/data").mkdir(mode=0o755)
    control = source / "udev/control"
    control.touch()
    control.chmod(0o777)
    os.chown(source, uid, gid)
    for path in (home, udev, base / "unrelated"):
        path.mkdir()
    (base / "unrelated/control").write_bytes(b"unrelated endpoint")
    endpoint = alter_control(control, state, uid, gid, base / "unrelated/control")
    if state == "unsafe-parent":
        (source / "udev").chmod(0o777)
    elif state == "wrong-parent-owner":
        os.chown(source / "udev", uid, gid)
    elif state == "unsafe-data":
        (source / "udev/data").chmod(0o777)
    elif state == "symlink-data":
        (source / "udev/data").rmdir()
        (source / "udev/data").symlink_to(base / "unrelated", target_is_directory=True)
    subprocess.run(  # noqa: S603 - exact test-owned paths inside the private mount namespace.
        [mount, "--bind", str(source), str(home)], check=True
    )
    bind = base / "unrelated" if state == "wrong-bind" else source / "udev"
    subprocess.run(  # noqa: S603 - exact test-owned paths inside the private mount namespace.
        [mount, "--bind", str(bind), str(udev)], check=True
    )
    if state == "unbound":
        udev = source / "udev"
    return home, udev, control, endpoint


def snapshot(base: Path) -> dict[str, list[object]]:
    """Pin fixture bytes/metadata except read-atime, which observations may update."""
    observed: dict[str, list[object]] = {}
    for path in sorted(base.rglob("*")):
        info = path.lstat()
        value: list[object] = [
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        ]
        if path.is_symlink():
            value.append(str(path.readlink()))
        elif path.is_file():
            value.append(path.read_bytes().hex())
        observed[str(path.relative_to(base))] = value
    return observed


def exercise_envelope(base: Path, state: str, mount: str, uid: int, gid: int) -> None:
    """Exercise the real public admission interface, lease and unchanged refusals."""
    home, udev, control, endpoint = prepare_envelope(base, state, mount, uid, gid)
    owner = WolfUdevHome(home=home, directory=udev)
    with ExitStack() as resources, ExitStack() as competing:
        resources.callback(owner.close)
        if endpoint is not None:
            resources.callback(endpoint.close)
        if state == "leased":
            held = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            competing.callback(os.close, held)
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = snapshot(base)
        if state != "safe":
            with pytest.raises((OSError, RuntimeError)):
                owner.acquire()
            assert snapshot(base) == before, "refusal mutated state"
            competing.close()
        else:
            with pytest.raises(RuntimeError, match="existing udev control endpoint"):
                prepare_private_udev_directory(udev)
            assert snapshot(base) == before
            receipt = owner.acquire()
            assert receipt["sentinel_removed"]
            assert receipt["home_lease_held"]
            assert not control.exists()
            prepare_private_udev_directory(udev)
            probe = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            resources.callback(os.close, probe)
            with pytest.raises(BlockingIOError):
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Real pathname bindability, not stock-daemon startup qualification.
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as private:
                private.bind(str(udev / "control"))
            (udev / "control").unlink()
            owner.close()
            assert (base / "unrelated/control").read_bytes() == b"unrelated endpoint"
        unlocked = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        resources.callback(os.close, unlocked)
        fcntl.flock(unlocked, fcntl.LOCK_EX | fcntl.LOCK_NB)


@pytest.mark.parametrize(
    "state",
    [
        "safe",
        "nonempty",
        "wrong-mode",
        "wrong-owner",
        "wrong-group",
        "hardlink",
        "symlink",
        "socket",
        "unsafe-parent",
        "wrong-parent-owner",
        "unsafe-data",
        "symlink-data",
        "wrong-bind",
        "unbound",
        "leased",
    ],
)
def test_wolf_sentinel_requires_exact_owned_bind_and_exclusive_lease(
    tmp_path_factory: pytest.TempPathFactory, state: str
) -> None:
    """Use actual mounts, files and flock; private namespace exit unmounts all binds."""
    sudo, unshare, mount = (
        shutil.which(name) or pytest.fail(f"requires {name}")
        for name in ("sudo", "unshare", "mount")
    )
    # Keep Unix endpoints below the fresh pytest root, not its long case name.
    base = tmp_path_factory.mktemp("we")
    target = str(base / "udev")
    before_mounts = [
        line
        for line in Path("/proc/self/mountinfo").read_text().splitlines()
        if target in line
    ]
    assert not before_mounts
    try:
        completed = subprocess.run(  # noqa: S603 - private owned namespace, explicit interpreter and fixture paths.
            fixture_command(
                sudo,
                unshare,
                "--mount",
                "--propagation",
                "private",
                "--",
                sys.executable,
                "-m",
                "tests.integration.local.runtime.input.test_udev_home",
                str(base),
                state,
                mount,
                str(os.getuid()),
                str(os.getgid()),
                application_uid=0,
            ),
            cwd=Path(__file__).resolve().parents[5],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert not any(
            target in line
            for line in Path("/proc/self/mountinfo").read_text().splitlines()
        )
    finally:
        subprocess.run(  # noqa: S603 - restore only this fixture after its mount namespace has exited.
            [sudo, "-n", "chown", "-hR", f"{os.getuid()}:{os.getgid()}", str(base)],
            check=True,
            timeout=5,
        )


if __name__ == "__main__":
    exercise_envelope(
        Path(sys.argv[1]),
        sys.argv[2],
        sys.argv[3],
        int(sys.argv[4]),
        int(sys.argv[5]),
    )
