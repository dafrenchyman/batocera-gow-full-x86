"""Exercise the production frontend's real child and observer settlement."""

import shutil
import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

from batocera_gow.runtime.session.frontend import NativeFrontend
from batocera_gow.runtime.session.process import launch_process


def test_frontend_exit_reaps_its_live_observer(tmp_path: Path) -> None:
    """A failed real frontend child cannot leave the owned observer running."""
    sleeper = shutil.which("sleep")
    failed = shutil.which("false")
    assert sleeper is not None
    assert failed is not None
    children: list[subprocess.Popen[bytes]] = []

    def processes(
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        argv = [sleeper, "60"] if "native_frontend.py" in command[-1] else [failed]
        child = launch_process(
            command=argv, env=env, stdout=stdout, stderr=stderr, pass_fds=pass_fds
        )
        children.append(child)
        return child

    owner = NativeFrontend(processes, time.monotonic, time.sleep)
    assert owner.run({"GOW_NATIVE_RESULTS": str(tmp_path)}) == 1
    assert len(children) == 2
    assert children[0].returncode is not None
    assert children[1].returncode == 1
    assert not owner.children
