"""Own idle native-inspection fixture children and their original pipes."""

import contextlib
import subprocess


def close_child(child: subprocess.Popen[bytes]) -> None:
    """Close pipe objects even when child termination or waiting fails."""
    with contextlib.ExitStack() as streams:
        for stream in (child.stdin, child.stdout, child.stderr):
            if stream is not None:
                streams.callback(stream.close)
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
