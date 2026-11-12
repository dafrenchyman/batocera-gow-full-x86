"""Own handshake-controlled child processes for descriptor-lifetime regressions."""

import subprocess
import sys
from contextlib import ExitStack


def finish(child: subprocess.Popen[bytes]) -> None:
    """Release a waiting child and reap it, including timeout cleanup."""
    try:
        if child.poll() is None:
            child.communicate(input=b"x", timeout=5)
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)
        if child.stdin is not None:
            child.stdin.close()


def family() -> None:
    """Create and finish children only after the caller acknowledges each stage."""
    children: dict[int, subprocess.Popen[bytes]] = {}
    with ExitStack() as cleanup:
        for command in sys.stdin:
            match command.split():
                case ["spawn"]:
                    # This stdlib-only child must not inherit coverage site hooks.
                    child = subprocess.Popen(  # noqa: S603 - fixed checked fixture argv.
                        [sys.executable, "-I", "-S", __file__, "leaf"],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                    )
                    cleanup.callback(finish, child)
                    children[child.pid] = child
                    sys.stdout.write(str(child.pid) + "\n")
                    sys.stdout.flush()
                case ["finish", number]:
                    finish(children.pop(int(number)))
                    sys.stdout.write("exited\n")
                    sys.stdout.flush()
                case ["stop"]:
                    break
                case _:
                    message = "Unknown process-family command."
                    raise ValueError(message)


if __name__ == "__main__":
    if sys.argv[1:] == ["leaf"]:
        sys.stdin.buffer.read(1)
    else:
        family()
