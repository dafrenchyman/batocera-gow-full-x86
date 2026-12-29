#!/usr/bin/env -S python3 -S
"""Provide strict Docker/sudo transcripts and owned open-reference children."""

import json
import mmap
import os
import select
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def record(command: list[str]) -> None:
    """Retain only fixture command argv for read-only operation assertions."""
    destination = os.environ.get("REFERENCE_COMMAND_LOG")
    if destination:
        with Path(destination).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(command) + "\n")


def emit(value: str) -> None:
    """Write one immediately visible fixture protocol line."""
    sys.stdout.write(value + "\n")
    sys.stdout.flush()


def docker(arguments: list[str]) -> int:
    """Implement only all-container listing and explicit container inspection."""
    record(arguments)
    mode = os.environ.get("REFERENCE_DOCKER_MODE", "normal")
    if mode == "hang":
        time.sleep(60)
    if mode == "failed":
        sys.stderr.write("fixture private diagnostic\n")
        return 8
    if mode == "invalid":
        emit("not JSON or an identifier")
        return 0
    records = json.loads(
        Path(os.environ["REFERENCE_CONTAINERS"]).read_text(encoding="utf-8")
    )
    if arguments == ["container", "ls", "--all", "--quiet", "--no-trunc"]:
        for entry in records:
            emit(entry["Id"])
        return 0
    if arguments[:2] == ["container", "inspect"]:
        emit(json.dumps([entry for entry in records if entry["Id"] in arguments[2:]]))
        return 0
    return 9


def sudo(arguments: list[str]) -> int:
    """Emulate noninteractive sudo without privilege or mutation."""
    record(["sudo", *arguments])
    mode = os.environ.get("REFERENCE_SUDO_MODE", "delegate")
    if mode == "hang":
        time.sleep(60)
    if mode == "unavailable":
        return 1
    if mode == "malformed":
        emit('{"version": 1, "protected": "private command", "unknown": null}')
        return 0
    if mode == "incomplete":
        emit('{"version": 1, "protected": [], "unknown": "denied"}')
        return 0
    if arguments[:1] != ["-n"]:
        return 9
    child = subprocess.run(  # noqa: S603  # Scanner's read-only helper argv.
        arguments[1:], check=False, timeout=10
    )
    return child.returncode


def hold_thread_reference(path: Path) -> int:
    """Release one real task while keeping its process leader alive."""

    def hold() -> None:
        with path.open("rb") as source:
            emit(json.dumps({"tid": threading.get_native_id(), "fd": source.fileno()}))
            sys.stdin.readline()

    thread = threading.Thread(target=hold)
    thread.start()
    thread.join()
    emit("thread-exited")
    sys.stdin.readline()
    return 0


def hold_proc_reference(path: Path, *, cwd: bool = False) -> int:
    """Keep a real proc directory open after its independently owned task exits."""
    with subprocess.Popen(  # noqa: S603  # Maintained stdlib-only nested fixture.
        [sys.executable, "-S", __file__, "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            if child.stdin is None or child.stdout is None:
                return 9
            child.stdin.write(json.dumps({"kind": "open", "path": str(path)}) + "\n")
            child.stdin.flush()
            if child.stdout.readline() != "ready\n":
                return 9
            descriptor = os.open(
                Path("/proc") / str(child.pid) / "fdinfo", os.O_RDONLY | os.O_DIRECTORY
            )
            if cwd:
                os.fchdir(descriptor)
            try:
                emit(json.dumps({"pid": child.pid, "fd": descriptor}))
                sys.stdin.readline()
                child.communicate(input="\n", timeout=5)
                emit("nested-exited")
                sys.stdin.readline()
            finally:
                os.close(descriptor)
        finally:
            if child.poll() is None:
                child.communicate(input="\n", timeout=5)
    return child.wait(timeout=5)


@contextmanager
def owned_nested_proc_reference(
    proc: Path, data: Path, *, kind: str
) -> Iterator[tuple[subprocess.Popen[str], Path, Path, int]]:
    """Hold a real fdinfo object with a reaped inner task and a live owner."""
    data.write_bytes(b"nested child input")
    with subprocess.Popen(  # noqa: S603  # Maintained stdlib-only fixture.
        [sys.executable, "-S", __file__, "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            assert child.stdin is not None
            assert child.stdout is not None
            child.stdin.write(json.dumps({"kind": kind, "path": str(data)}) + "\n")
            child.stdin.flush()
            assert select.select([child.stdout], [], [], 5)[0]
            ready = json.loads(child.stdout.readline())
            process = proc / str(child.pid)
            process.symlink_to(Path("/proc") / str(child.pid), target_is_directory=True)
            reference = Path("/proc") / str(ready["pid"]) / "fdinfo"
            descriptor = os.open(
                process / "fd" / str(ready["fd"]), os.O_RDONLY | os.O_DIRECTORY
            )
            try:
                child.stdin.write("\n")
                child.stdin.flush()
                assert select.select([child.stdout], [], [], 5)[0]
                assert child.stdout.readline() == "nested-exited\n"
                assert child.poll() is None
                yield child, process, reference, descriptor
            finally:
                os.close(descriptor)
        finally:
            child.communicate(input="\n\n", timeout=5)
    assert child.returncode == 0


def hold_proc_file_reference(path: Path) -> int:
    """Reopen an ordinary source through procfs, retaining only that new handle."""
    original = os.open(path, os.O_RDONLY)
    try:
        descriptor = os.open(Path("/proc/self/fd") / str(original), os.O_RDONLY)
    finally:
        os.close(original)
    try:
        emit("ready")
        sys.stdin.readline()
    finally:
        os.close(descriptor)
    return 0


def hold_reference() -> int:
    """Hold a path supplied over stdin, leaving it absent from child cmdline."""
    request = json.loads(sys.stdin.readline())
    path = Path(request["path"])
    kind = request["kind"]
    if kind == "thread":
        return hold_thread_reference(path)
    if kind in {"proc", "proc-cwd"}:
        return hold_proc_reference(path, cwd=kind == "proc-cwd")
    if kind == "proc-file":
        return hold_proc_file_reference(path)
    if kind == "cwd":
        os.chdir(path)
        emit("ready")
        sys.stdin.readline()
        return 0
    with path.open("rb") as source:
        if kind == "mmap":
            with mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ):
                source.close()
                emit("ready")
                sys.stdin.readline()
        else:
            emit("ready")
            sys.stdin.readline()
    return 0


def main() -> int:
    """Dispatch installed sudo alias or explicit subprocess-fixture modes."""
    if Path(sys.argv[0]).name == "sudo":
        return sudo(sys.argv[1:])
    mode = sys.argv[1]
    if mode == "docker":
        return docker(sys.argv[2:])
    if mode == "hold":
        return hold_reference()
    return 9


if __name__ == "__main__":
    raise SystemExit(main())
