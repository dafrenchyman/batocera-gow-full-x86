#!/usr/bin/env -S python3 -S
"""Provide strict Docker/sudo transcripts and owned open-reference children."""

import json
import mmap
import os
import subprocess
import sys
import time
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


def hold_reference() -> int:
    """Hold a path supplied over stdin, leaving it absent from child cmdline."""
    request = json.loads(sys.stdin.readline())
    path = Path(request["path"])
    kind = request["kind"]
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
