"""Own a detached branch and leaf with the original pipe release protocol."""

import os
import subprocess
import sys
from pathlib import Path


def branch() -> None:
    """Publish both descendant identities and release the leaf after parent input."""
    leaf = Path(__file__).with_name("wait_for_byte.py")
    with subprocess.Popen(  # noqa: S603 - fixed maintained fixture and interpreter.
        [sys.executable, str(leaf)], stdin=subprocess.PIPE
    ) as child:
        sys.stdout.write(f"{os.getpid()} {child.pid}\n")
        sys.stdout.flush()
        sys.stdin.buffer.read(1)
        child.communicate(input=b"x", timeout=5)


def suite_session(mode: str, probe: str) -> None:
    """Launch the fixture probe directly, or behind an unrelated helper."""
    command = ["/usr/bin/python3", probe]
    if mode == "wrong-command":
        command.append("unexpected")
    elif mode == "nested":
        command = [sys.executable, __file__, "suite-session", "direct", probe]
    with subprocess.Popen(  # noqa: S603 - fixed interpreter and staged fixture.
        command, executable=sys.executable, stdin=subprocess.PIPE
    ) as child:
        sys.stdin.buffer.read(1)
        child.communicate(input=b"x", timeout=5)


def main() -> None:
    """Forward branch readiness and release its owned process subtree in order."""
    if Path(__file__).name == "emulator_probe.py":
        with Path(os.devnull).open("rb") as creator:
            sys.stdout.write(f"{os.getpid()} {creator.fileno()}\n")
            sys.stdout.flush()
            sys.stdin.buffer.read(1)
        return
    if len(sys.argv) == 4 and sys.argv[1] == "suite-session":
        suite_session(sys.argv[2], sys.argv[3])
        return
    if sys.argv[1:] == ["branch"]:
        branch()
        return
    with subprocess.Popen(  # noqa: S603 - fixed maintained fixture and interpreter.
        [sys.executable, __file__, "branch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
    ) as child:
        output = child.stdout
        if output is None:
            message = "Process branch has no readiness pipe."
            raise RuntimeError(message)
        sys.stdout.write(output.readline().decode().strip() + "\n")
        sys.stdout.flush()
        sys.stdin.buffer.read(1)
        child.communicate(input=b"x", timeout=5)


if __name__ == "__main__":
    main()
