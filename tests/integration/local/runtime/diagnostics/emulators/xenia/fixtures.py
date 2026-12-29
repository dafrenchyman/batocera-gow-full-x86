"""Own the inert launcher/descendant tree shared by bootstrap scenarios."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HELPER = Path(__file__).with_name("executable_fixtures") / "bootstrap_process.py"
CACHE = Path("system/.cache/winetricks/vcrun2022")
LOG = Path("system/wine-bottles/xbox360/xenia-canary/xenia.log")


@pytest.fixture
def bootstrap_tree(
    request: pytest.FixtureRequest,
    tmp_path: Path,
) -> Iterator[tuple[subprocess.Popen[bytes], int]]:
    """Own and reap both launcher and descendant using explicit readiness."""
    mode = str(getattr(request, "param", "normal"))
    log = tmp_path / LOG
    log.parent.mkdir(mode=0o700, parents=True)
    log.write_bytes(b"i> 00000001 fixture producer initialized\n")
    stdin_path = tmp_path / CACHE / "vc_redist.x86.exe"
    if mode == "cache-stdin":
        stdin_path.parent.mkdir(mode=0o700, parents=True)
        stdin_path.write_bytes(b"private fixed installer input")
    launcher = subprocess.Popen(  # noqa: S603 - Maintained inert process/stdio fixture.
        [
            sys.executable,
            "-S",
            str(HELPER),
            mode,
            "private-launcher-title",
            "x" * 5000
            if mode == "overflow"
            else "not-setup"
            if mode == "no-setup"
            else "winetricks",
            *([str(stdin_path)] if mode == "cache-stdin" else []),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={**os.environ, "PRIVATE_BOOTSTRAP_SENTINEL": "private-environment-value"},
    )
    try:
        assert launcher.stdout is not None
        child = int(launcher.stdout.readline())
        yield launcher, child
    finally:
        if launcher.stdin is not None:
            launcher.stdin.close()
        assert launcher.wait(timeout=5) == 0
        if launcher.stdout is not None:
            launcher.stdout.close()
