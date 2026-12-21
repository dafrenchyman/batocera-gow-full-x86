"""Exercise root-owned stderr across an actual application-identity transition."""

import errno
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def application() -> None:
    """Report inherited authority, then enter the maintained DuckStation wrapper."""
    from batocera_gow.runtime import duckstation_wrapper as wrapper  # noqa: PLC0415 - app import occurs after the real UID transition.

    capability = int(sys.argv[3])
    try:
        inherited = os.fstat(capability)
        capability_present = inherited.st_ino == os.fstat(2).st_ino
    except OSError as error:
        if error.errno != errno.EBADF:
            raise
        capability_present = False
    try:
        reopened = os.open("/proc/self/fd/2", os.O_WRONLY | os.O_NONBLOCK)
    except OSError as error:
        reopen_errno = error.errno
    else:
        os.close(reopened)
        reopen_errno = None
    status = Path("/proc/self/status").read_text(encoding="utf-8")
    capabilities = {
        name: int(value.strip(), 16)
        for line in status.splitlines()
        if line.startswith(("CapPrm:", "CapEff:", "CapAmb:"))
        for name, value in (line.split(":", 1),)
    }
    sys.stdout.write(
        json.dumps(
            {
                "uid": os.geteuid(),
                "gid": os.getegid(),
                "groups": os.getgroups(),
                "uids": os.getresuid(),
                "gids": os.getresgid(),
                "capabilities": capabilities,
                "stderr_flags": fcntl.fcntl(2, fcntl.F_GETFL),
                "reopen_errno": reopen_errno,
                "capability_present": capability_present,
                "descriptors": sorted(
                    path.name for path in Path("/proc/self/fd").iterdir()
                ),
            }
        )
        + "\n"
    )
    sys.stdout.flush()
    wrapper.SETTINGS = Path(sys.argv[2])
    wrapper.STOCK_EXECUTABLE = str(Path(__file__).with_name("stock_consumer.py"))
    sys.argv = [sys.argv[0], "-batch", "-nogui", "--", "private disc.chd"]
    raise SystemExit(wrapper.main())


def stock_launcher() -> int:
    """Use the untouched stock launcher's ordinary Popen descriptor policy."""
    return subprocess.run(  # noqa: S603 - maintained fixture and explicit data arguments.
        [sys.executable, __file__, "application", *sys.argv[2:]], check=False, timeout=3
    ).returncode


def root() -> None:
    """Own one restricted pipe, drop child credentials and collect after exit."""
    if os.geteuid() != 0:
        message = "restricted-pipe fixture requires its authorized root subprocess"
        raise RuntimeError(message)
    debug, fullness, route = sys.argv[2:]
    with tempfile.TemporaryDirectory(prefix="gow-debug-drop-") as directory:
        root_path = Path(directory)
        root_path.chmod(0o755)
        # The dropped UID may not be able to traverse the checkout. Stage the
        # runtime package together so new wrapper imports resolve in the child.
        source = Path(__file__).resolve().parents[4] / "src" / "batocera_gow"
        package = root_path / "batocera_gow"
        shutil.copytree(
            src=source,
            dst=package,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "host", "builder"),
            copy_function=shutil.copyfile,
        )
        package.chmod(0o755)
        for path in package.rglob("*"):
            path.chmod(0o755 if path.is_dir() else 0o644)
        for origin, target in (
            (Path(__file__), root_path / Path(__file__).name),
            (
                Path(__file__).with_name("stock_consumer.py"),
                root_path / "stock_consumer.py",
            ),
        ):
            shutil.copyfile(origin, target)
            target.chmod(0o755 if target.name == "stock_consumer.py" else 0o644)
        settings = root_path / "settings.ini"
        settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
        settings.chmod(0o644)
        environment = {
            **os.environ,
            "PYTHONPATH": str(root_path),
            "GOW_DEBUG": debug,
            "QT_QPA_PLATFORM": "wayland",
        }
        environment.pop("GOW_NATIVE_RESULTS", None)
        read_fd, write_fd = os.pipe()
        with (
            os.fdopen(read_fd, "rb") as reader,
            os.fdopen(write_fd, "wb", buffering=0) as writer,
        ):
            before = os.fstat(write_fd)
            before_flags = fcntl.fcntl(write_fd, fcntl.F_GETFL)
            capability = os.open(
                f"/proc/self/fd/{write_fd}", os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC
            )
            try:
                filler = (
                    b"F" * fcntl.fcntl(write_fd, fcntl.F_GETPIPE_SZ)
                    if fullness == "full"
                    else b""
                )
                if filler:
                    writer.write(filler)
                result = subprocess.run(  # noqa: S603 - actual isolated identity drop, no host identity mutation.
                    [
                        str(Path(sys.executable).resolve()),
                        str(root_path / Path(__file__).name),
                        "stock" if route == "stock" else "application",
                        str(settings),
                        str(capability),
                    ],
                    env=environment,
                    cwd=root_path,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=writer,
                    pass_fds=(capability,),
                    user=1000,
                    group=1000,
                    extra_groups=(),
                    timeout=3,
                    check=False,
                    text=True,
                )
                after_flags = fcntl.fcntl(write_fd, fcntl.F_GETFL)
                after = os.fstat(write_fd)
            finally:
                os.close(capability)
            writer.close()
            output = reader.read()
        sys.stdout.write(
            json.dumps(
                {
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": output.decode("utf-8"),
                    "pipe_uid": before.st_uid,
                    "pipe_mode": before.st_mode & 0o777,
                    "before_flags": before_flags,
                    "after_flags": after_flags,
                    "unchanged_identity": (
                        before.st_dev,
                        before.st_ino,
                        before.st_uid,
                        before.st_gid,
                        before.st_mode,
                    )
                    == (
                        after.st_dev,
                        after.st_ino,
                        after.st_uid,
                        after.st_gid,
                        after.st_mode,
                    ),
                    "full_bytes": len(filler),
                }
            )
            + "\n"
        )
        sys.stdout.flush()


if __name__ == "__main__":
    if sys.argv[1] == "root":
        root()
    elif sys.argv[1] == "stock":
        raise SystemExit(stock_launcher())
    else:
        application()
