"""Exercise the setup-leaf private boundary under stock Python without pytest."""

import base64
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.input.process_pins import process_stat


@contextmanager
def watch_command_reads(
    command: Path,
    *,
    before: Callable[[], None] | None = None,
    after: Callable[[], None] | None = None,
) -> Iterator[None]:
    """Run a fixture action before opening or after reading an actual cmdline."""
    real_open = Path.open

    @contextmanager
    def watch(  # noqa: PLR0913, PLR0917 - Match the Path.open signature.
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> Iterator[IO[str] | IO[bytes]]:
        selected = path == command
        if selected and before is not None:
            before()
        with real_open(
            path,
            mode=mode,
            buffering=buffering,
            encoding=encoding,
            errors=errors,
            newline=newline,
        ) as stream:
            yield stream
        if selected and after is not None:
            after()

    with patch.object(Path, "open", watch):
        yield


def _retention(
    *, directory: Path, result: dict[str, object], child: int, mode: str
) -> bool:
    """Assert the private-file contract and untouched collision operands."""
    artifact = directory / "xenia-failure-setup-leaf-private.json"
    expected = mode in {"normal", "cache-stdin"}
    assert result["raw_argv_retained"] is expected
    assert "private-" not in json.dumps(result)
    assert "base64" not in json.dumps(result)
    if expected:
        leaf = result["setup_leaf"]
        assert isinstance(leaf, dict)
        assert leaf["status"] == "observed"
        assert leaf["pid"] == child
        assert leaf["before"] == leaf["after"]
        if mode == "cache-stdin":
            assert leaf["stdin_cache_matches"] == ["vc_redist.x86.exe"]
        retained = json.loads(artifact.read_bytes())
        argv = base64.b64decode(retained["argv_nul_base64"])
        executable = base64.b64decode(retained["executable_base64"])
        assert argv.endswith(b"\0")
        assert b"vc_redist.x86.exe\0" in argv
        assert b"private-launcher-title" not in argv
        assert len(argv) + len(executable) <= 4096
        assert artifact.stat().st_mode & 0o777 == 0o600
    else:
        assert result["status"] == "partial"
        if mode in {"no-setup", "multiple", "collision", "symlink"}:
            assert result["tree_status"] == "complete"
        if mode in {"collision", "symlink"}:
            assert artifact.read_bytes() == b"preserve prior evidence"
            assert (directory / "protected").read_bytes() == b"preserve prior evidence"
        else:
            assert not artifact.exists()
    return expected


def run_case(directory: Path, mode: str) -> dict[str, object]:
    """Own a real tree and assert private retention or a precise refusal boundary."""
    cache = directory / "system/.cache/winetricks/vcrun2022"
    cache.mkdir(mode=0o700, parents=True)
    stdin = cache / "vc_redist.x86.exe"
    stdin.write_bytes(b"private installer bytes must never be consumed")
    (cache / "vc_redist.x64.exe").write_bytes(b"other fixed cache")
    log = directory / "system/wine-bottles/xbox360/xenia-canary/xenia.log"
    log.parent.mkdir(mode=0o700, parents=True)
    log.write_bytes(b"private independent log")
    artifact = directory / "xenia-failure-setup-leaf-private.json"
    fixture_mode = "normal" if mode in {"collision", "symlink", "stale"} else mode
    if mode in {"collision", "symlink"}:
        protected = directory / "protected"
        protected.write_bytes(b"preserve prior evidence")
        if mode == "symlink":
            artifact.symlink_to(protected)
        else:
            artifact.write_bytes(b"preserve prior evidence")
    command = [
        sys.executable,
        "-S",
        str(Path(__file__).with_name("bootstrap_process.py")),
        fixture_mode,
        "private-launcher-title",
        "not-setup" if mode == "no-setup" else "winetricks",
        *([str(stdin)] if mode == "cache-stdin" else []),
    ]
    launcher = subprocess.Popen(  # noqa: S603 - Fixed maintained inert child fixture.
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    try:
        assert launcher.stdout is not None
        child = int(launcher.stdout.readline())
        command_path = Path(f"/proc/{child}/cmdline")
        reads = 0

        def replace_command() -> None:
            nonlocal reads
            if mode == "leaf-exec":
                reads += 1
                if reads == 2:
                    assert launcher.stdin is not None
                    launcher.stdin.write(b"x")
                    launcher.stdin.flush()
                    assert launcher.stdout is not None
                    assert launcher.stdout.readline() == b"changed\n"

        with watch_command_reads(command_path, after=replace_command):
            result = xenia_bootstrap.snapshot(
                launcher=(
                    launcher.pid,
                    process_stat(launcher.pid)[1] + (1 if mode == "stale" else 0),
                ),
                owner_pid=os.getpid(),
                directory=directory,
                userdata=directory,
            )
        expected = _retention(
            directory=directory, result=result, child=child, mode=mode
        )
        if mode == "leaf-exec":
            assert reads == 3
            assert result["tree_status"] == "partial"
            assert b"private-replaced-argv\0" in command_path.read_bytes()
        assert launcher.poll() is None
        return {"mode": mode, "raw_retained": expected, "passed": True}
    finally:
        if launcher.stdin is not None:
            launcher.stdin.close()
        assert launcher.wait(timeout=5) == 0
        if launcher.stdout is not None:
            launcher.stdout.close()


def main() -> None:
    """Verify actual cgroup limits and exercise only owned device-free processes."""
    cgroup = Path("/sys/fs/cgroup")
    assert (cgroup / "memory.max").read_text().strip() == "4294967296"
    assert (cgroup / "memory.swap.max").read_text().strip() == "0"
    assert (cgroup / "cpu.max").read_text().strip() == "200000 100000"
    assert (cgroup / "pids.max").read_text().strip() == "512"
    os.setgroups([])
    os.setgid(1000)
    os.setuid(1000)
    results = []
    with tempfile.TemporaryDirectory() as name:
        for mode in (
            "normal",
            "no-setup",
            "multiple",
            "leaf-overflow",
            "leaf-permission",
            "cache-stdin",
            "leaf-exec",
            "collision",
            "symlink",
            "stale",
        ):
            directory = Path(name) / mode
            directory.mkdir(mode=0o700)
            results.append(run_case(directory, mode))
    sys.stdout.write(
        json.dumps(
            {
                "python": sys.version,
                "uid": os.getuid(),
                "cases": results,
                "kernel_caps_verified": True,
                "installed_or_native_acceptance": False,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
