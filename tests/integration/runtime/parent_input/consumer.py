"""Own the installed consumer startup, resource admission and full teardown."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.host.common import docker_command
from batocera_gow.host.qualification.parent.contracts import (
    PARENT_PRODUCER_IMAGE,
    strings,
)
from batocera_gow.host.qualification.parent.native import (
    parent_development_arguments,
    validate_parent_development,
)
from batocera_gow.host.qualification.parent.resources import (
    admit_resources,
    resource_arguments,
)
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION

from .evidence import capture_parent_case
from .producer import absent, docker, native_arguments, producer
from .receiver import Receiver, object_record


def selected_candidate() -> tuple[str, object]:
    """Admit only the explicitly authorized immutable native44 candidate."""
    image = os.environ.get("GOW_PARENT_INPUT_IMAGE")
    if os.environ.get("GOW_AUTHORIZE_PARENT_INPUT") != "1" or not image:
        pytest.skip("requires GOW_AUTHORIZE_PARENT_INPUT=1 and GOW_PARENT_INPUT_IMAGE")
    assert image.startswith("sha256:"), "select an immutable local stock44 image"
    inspection = object_record(
        json.loads(docker(["image", "inspect", image]).stdout)[0]
    )
    configuration = object_record(inspection["Config"])
    labels = object_record(configuration["Labels"])
    build_id = labels["io.gow.full-x86.build-id"]
    assert inspection["Id"] == image, (
        "selected image differs from inspected immutable ID"
    )
    assert labels["org.opencontainers.image.version"] == "44"
    assert labels["io.gow.full-x86.cpu-variant"] == "v3"
    assert labels["io.gow.full-x86.display-backend"] == "stock-labwc"
    expected_build = os.environ.get("GOW_PARENT_INPUT_BUILD_ID")
    if expected_build:
        assert build_id == expected_build, "selected image build label differs"
    docker(["image", "inspect", PARENT_PRODUCER_IMAGE])
    return image, build_id


def admit_receiver(receiver: Receiver, name: str, *, deadline: float) -> None:
    """Hold input until effective resources and the actual app identity are proven."""
    child = receiver.consumer
    assert child is not None
    deadline_left = deadline - time.monotonic()
    while not (receiver.root / "parent-ready.json").exists():
        assert child.poll() is None, (
            "Installed parent dispatcher exited before readiness"
        )
        assert time.monotonic() < deadline, "Normal parent initialization deadline"
        time.sleep(min(0.05, deadline_left))
    inspection = object_record(json.loads(docker(["inspect", name]).stdout)[0])
    validate_parent_development(inspection, os.environ)
    configuration = object_record(inspection["Config"])
    assert configuration["Entrypoint"] == [
        "/usr/bin/python3",
        "/opt/gow-full-x86/startup.py",
        "--",
        "/opt/gow-full-x86/entrypoint.sh",
    ]
    assert "/opt/gow-full-x86/integration.py" in strings(configuration["Cmd"])
    proof = admit_resources(
        docker=docker_command(os.environ),
        name=name,
        image=receiver.image,
        gate=receiver.root / "resource-admitted",
        deadline=deadline,
    )
    proof["execution_mode"] = os.environ.get("GOW_PARENT_INPUT_MODE", "packaged")
    proof["development_snapshot"] = (
        os.environ.get("GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT") or None
    )
    proof["development_mounts"] = json.loads(
        os.environ.get("GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS", "[]")
    )
    actual_mounts = inspection.get("Mounts")
    assert isinstance(actual_mounts, list)
    proof["actual_development_mounts"] = [
        object_record(value)
        for value in actual_mounts
        if str(object_record(value).get("Destination", "")).startswith(
            "/opt/gow-full-x86"
        )
    ]
    proof["normal_entrypoint"] = configuration["Entrypoint"]
    proof["installed_command"] = configuration["Cmd"]
    (receiver.root / "consumer-resources.json").write_text(
        json.dumps(proof), encoding="utf-8"
    )
    state = receiver.observed(
        lambda value: value.get("backend") == receiver.backend,
        seconds=max(0, deadline - time.monotonic()),
    )
    assert state["uid"] == state["gid"] == 1000


@pytest.fixture(params=["wayland", "x11"])
def parent_receiver(
    request: pytest.FixtureRequest, tmp_path: Path
) -> Iterator[Receiver]:
    """Exercise installed consumers through unchanged startup with short sockets."""
    image, build_id = selected_candidate()
    stock = request.node.name.startswith("test_parent_and_stock_gamepad_")
    backend = str(request.param)
    identifier = "parent-input/" + request.node.name
    with tempfile.TemporaryDirectory(
        prefix="gp-",
        dir=os.environ.get("GOW_PARENT_INPUT_SHORT_ROOT"),
    ) as temporary:
        root = Path(temporary) / "s"
        root.mkdir(mode=0o777)
        root.chmod(0o777)
        if len(os.fsencode(root / "held-source" / "wayland-parent")) >= 108:
            message = "Parent fixture UNIX socket path exceeds its public bound"
            raise ValueError(message)
        evidence = root / "stock-evidence"
        evidence.mkdir(mode=0o700)
        os.chown(evidence, 1000, 1000)
        (root / "candidate.json").write_text(
            json.dumps(
                {
                    "schema": 1,
                    "nodeid": request.node.nodeid,
                    "image": image,
                    "build_id": build_id,
                    "mode": os.environ.get("GOW_PARENT_INPUT_MODE", "packaged"),
                    "development_snapshot": os.environ.get(
                        "GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT"
                    )
                    or None,
                    "source_overlay": os.environ.get(
                        "GOW_PARENT_INPUT_MODE", "packaged"
                    )
                    == "development",
                    "helper_overlay": False,
                    "helper_path": (
                        "/opt/gow-full-x86/native-parent-input/parent-pointer.so"
                    ),
                    "installed_receiver": (
                        "/opt/gow-full-x86/parent-input/native-receiver"
                    ),
                }
            ),
            encoding="utf-8",
        )
        name = "gow-parent-consumer-" + uuid.uuid4().hex
        with (
            capture_parent_case(root, tmp_path, stock=stock),
            producer(root, stock=True) as (parent, display),
        ):
            deadline = time.monotonic() + 60
            # Fixed Docker argv uses the admitted exact image and owned mounts.
            child = subprocess.Popen(  # noqa: S603
                [
                    *docker_command(os.environ),
                    "run",
                    *resource_arguments("consumer"),
                    "--rm",
                    "-i",
                    "--name",
                    name,
                    "--label",
                    "io.gow.parent-input.owner=" + name,
                    "--device",
                    "/dev/uinput",
                    "--cap-add",
                    "NET_ADMIN",
                    "--cap-add",
                    "SYS_NICE",
                    "--cap-add",
                    "SYS_PTRACE",
                    "--device-cgroup-rule",
                    "c 13:* rwm",
                    *native_arguments(),
                    *parent_development_arguments(os.environ),
                    "--network",
                    "none",
                    "--mount",
                    f"type=bind,src={root},dst=/shared",
                    "--mount",
                    f"type=bind,src={evidence},dst=/home/retro/.native-evidence",
                    "-e",
                    "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
                    "-e",
                    "GOW_DEBUG=" + os.environ.get("GOW_PARENT_INPUT_DEBUG", "1"),
                    "-e",
                    "XDG_RUNTIME_DIR=/shared",
                    "-e",
                    "WAYLAND_DISPLAY=" + display,
                    "-e",
                    "GAMESCOPE_WIDTH=640",
                    "-e",
                    "GAMESCOPE_HEIGHT=480",
                    "-e",
                    "GAMESCOPE_REFRESH=30",
                    "-e",
                    "PULSE_SERVER=unix:/shared/pulse-server",
                    "-e",
                    "PULSE_SINK=parent_fixture",
                    "-e",
                    "PULSE_SOURCE=parent_fixture.monitor",
                    image,
                    "/usr/bin/python3",
                    "/opt/gow-full-x86/integration.py",
                    "run",
                    identifier,
                    "--manifest-version",
                    str(MANIFEST_VERSION),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                umask=0o022,
            )
            try:
                receiver = Receiver(
                    root=root,
                    parent=parent,
                    backend=backend,
                    consumer=child,
                    image=image,
                    display=display,
                )
                admit_receiver(receiver=receiver, name=name, deadline=deadline)
                yield receiver
            finally:
                (root / "stop").touch()
                try:
                    stdout, stderr = child.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    docker(["stop", "--time", "2", name])
                    stdout, stderr = child.communicate(timeout=5)
                (root / "consumer.stdout").write_text(stdout, encoding="utf-8")
                (root / "consumer.stderr").write_text(stderr, encoding="utf-8")
                if (root / "receiver.json").exists():
                    shutil.copyfile(root / "receiver.json", root / "outcome.json")
                absent(name)
                (root / "consumer-cleanup.json").write_text(
                    json.dumps(
                        {
                            "name": name,
                            "returncode": child.returncode,
                            "absent": True,
                        }
                    ),
                    encoding="utf-8",
                )
                assert child.returncode == 0, stderr
