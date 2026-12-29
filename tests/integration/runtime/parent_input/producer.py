"""Own the private parent compositor process and its resource gate."""

import json
import os
import re
import select
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from batocera_gow.host.common import docker_command
from batocera_gow.host.qualification.parent.contracts import PARENT_PRODUCER_IMAGE
from batocera_gow.host.qualification.parent.resources import (
    RESOURCE_GATE,
    admit_resources,
    await_resource_gate,
    resource_arguments,
)

FIXTURES = Path(__file__).with_name("executable_fixtures").resolve()

COMPILE = (
    "gcc /fixtures/parent_input_producer.c -o /shared/producer "
    "$(pkg-config --cflags --libs gstreamer-1.0) && exec /shared/producer"
)


def native_arguments() -> list[str]:
    """Admit only explicit GPU devices and readonly installed utility/driver binds."""
    value: object = json.loads(os.environ.get("GOW_PARENT_INPUT_NATIVE_ARGS", "[]"))
    assert isinstance(value, list)
    assert all(isinstance(item, str) for item in value)
    arguments = [str(item) for item in value]
    assert len(arguments) % 2 == 0, "native prerequisites require option/value pairs"
    seen: set[tuple[str, str]] = set()
    for option, argument in zip(arguments[::2], arguments[1::2], strict=True):
        assert (option, argument) not in seen, "duplicate native prerequisite"
        seen.add((option, argument))
        if option == "--device":
            assert re.fullmatch(
                r"/dev/(?:dri/(?:card[0-9]+|renderD[0-9]+)|"
                r"nvidia(?:[0-9]+|ctl|-modeset|-uvm|-uvm-tools))",
                argument,
            ), "only GPU device prerequisites are admitted"
        else:
            assert option == "--mount", "native Docker option is not admitted"
            fields = argument.split(",")
            assert len(fields) == 4
            assert fields[0] == "type=bind"
            assert fields[3] == "readonly"
            assert fields[1].startswith("src=")
            assert fields[2].startswith("dst=")
            source = Path(fields[1][4:])
            assert source.is_absolute()
            assert ".." not in source.parts
            assert fields[2][4:] in ("/usr/nvidia", "/usr/bin/fake-udev"), (
                "only installed driver/fake-udev destinations are admitted"
            )
    return arguments


def docker(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Use the explicitly authorized Docker daemon with bounded operations."""
    return subprocess.run(  # noqa: S603 - fixed Docker prefix and owned arguments.
        [*docker_command(os.environ), *command],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )


def absent(name: str) -> None:
    """Independently check this exact container identity after auto-removal."""
    assert not docker(["ps", "-aq", "--filter", "name=^/" + name + "$"]).stdout.strip()


@contextmanager
def producer(
    root: Path, *, stock: bool = False
) -> Iterator[tuple[subprocess.Popen[str], str]]:
    """Own a private Wolf compositor, without live-Wolf API mutations."""
    name = "gow-parent-source-" + uuid.uuid4().hex
    audio = (
        "pulseaudio --start --exit-idle-time=-1 --log-target=file:/shared/pulse.log -n "
        "--load='module-native-protocol-unix "
        "socket=/shared/pulse-server auth-anonymous=1' "
        "--load='module-null-sink sink_name=parent_fixture' && "
        if stock
        else ""
    )
    # Reuse the selected Wolf image's installed driver initialization, not a
    # second graphics-loader implementation in the parent-input fixture.
    driver = ". /etc/cont-init.d/30-nvidia.sh && " if stock else ""
    deadline = time.monotonic() + 25
    process = subprocess.Popen(  # noqa: S603 - fixed image and owned isolated mounts.
        [
            *docker_command(os.environ),
            "run",
            *resource_arguments("producer"),
            "--rm",
            "-i",
            "--name",
            name,
            "--label",
            "io.gow.parent-input.owner=" + name,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--mount",
            f"type=bind,src={root},dst=/shared",
            "--mount",
            f"type=bind,src={FIXTURES},dst=/fixtures,readonly",
            "-e",
            "XDG_RUNTIME_DIR=/shared",
            "-e",
            "HOME=/shared",
            *(
                [
                    *native_arguments(),
                    "-e",
                    "GOW_PARENT_PRODUCER_RENDER_NODE="
                    + os.environ.get(
                        "GOW_PARENT_INPUT_RENDER_NODE", "/dev/dri/renderD128"
                    ),
                    "-e",
                    "GBM_BACKEND=nvidia-drm",
                    "-e",
                    "GBM_BACKENDS_PATH=/usr/lib64/gbm",
                ]
                if stock
                else [
                    "-e",
                    "LIBGL_ALWAYS_SOFTWARE=true",
                    "-e",
                    "GALLIUM_DRIVER=llvmpipe",
                ]
            ),
            "--entrypoint",
            "/bin/sh",
            PARENT_PRODUCER_IMAGE,
            "-c",
            RESOURCE_GATE,
            "parent-resource-gate",
            "/bin/sh",
            "-c",
            audio + driver + COMPILE,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    try:
        assert process.stdin is not None
        assert process.stdout is not None
        await_resource_gate(process.stdout, deadline=deadline)
        proof = admit_resources(
            docker=docker_command(os.environ),
            name=name,
            image=PARENT_PRODUCER_IMAGE,
            gate=process.stdin,
            deadline=deadline,
        )
        (root / "producer-resources.json").write_text(
            json.dumps(proof), encoding="utf-8"
        )
        assert process.stdout is not None
        lines: list[str] = []
        while time.monotonic() < deadline:
            ready, _, _ = select.select(
                [process.stdout], [], [], max(0, deadline - time.monotonic())
            )
            assert ready, "actual parent compositor did not announce its socket"
            line = process.stdout.readline()
            assert line, "parent compositor exited: " + "".join(lines)
            lines.append(line)
            if line.startswith("DISPLAY "):
                yield process, line.split()[1]
                break
        else:
            pytest.fail("actual parent compositor readiness deadline")
    finally:
        if process.poll() is None:
            assert process.stdin is not None
            process.stdin.write("quit\n")
            process.stdin.flush()
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            docker(["stop", "--time", "2", name])
            stdout, stderr = process.communicate(timeout=5)
        (root / "producer.stdout").write_text(stdout, encoding="utf-8")
        (root / "producer.stderr").write_text(stderr, encoding="utf-8")
        assert process.returncode == 0, stderr
        absent(name)
        (root / "producer-cleanup.json").write_text(
            json.dumps(
                {"name": name, "returncode": process.returncode, "absent": True}
            ),
            encoding="utf-8",
        )
