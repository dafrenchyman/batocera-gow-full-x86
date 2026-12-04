"""Opt-in actual Wolf parent, stock LabWC and native/Xwayland input regressions."""

import json
import os
import re
import select
import shutil
import stat
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest

from batocera_gow.host import qualification_checks
from batocera_gow.host.common import docker_command
from batocera_gow.host.parent_input_remote import (
    PARENT_PRODUCER_IMAGE,
    RESOURCE_GATE,
    admit_resources,
    await_resource_gate,
    resource_arguments,
)

FIXTURES = Path(__file__).with_name("executable_fixtures").resolve()
COMPILE = (
    "wayland-scanner client-header "
    "/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml "
    "/shared/xdg-shell-client-protocol.h && "
    "wayland-scanner private-code "
    "/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml "
    "/shared/xdg-shell-protocol.c && "
    "for name in relative-pointer pointer-constraints; do "
    "xml=/usr/share/wayland-protocols/unstable/$name/$name-unstable-v1.xml; "
    "wayland-scanner client-header $xml /shared/$name-client-protocol.h && "
    "wayland-scanner private-code $xml /shared/$name-protocol.c || exit; done && "
    "gcc -I/shared /fixtures/parent_input_receiver.c "
    "/shared/xdg-shell-protocol.c /shared/relative-pointer-protocol.c "
    "/shared/pointer-constraints-protocol.c -o /shared/native-receiver "
    "$(pkg-config --cflags --libs wayland-client) && "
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


def object_record(raw: object) -> dict[str, object]:
    """Require a real JSON object at the consumer observation boundary."""
    assert isinstance(raw, dict)
    assert all(isinstance(key, str) for key in raw)
    return {str(key): value for key, value in raw.items()}


def events(state: dict[str, object], kind: int) -> list[dict[str, object]]:
    """Select receiver events without reconstructing them from requests."""
    raw = state.get("events", [])
    assert isinstance(raw, list)
    return [object_record(item) for item in raw if object_record(item)["type"] == kind]


@dataclass
class Receiver:
    """Borrow the real producer and observe only this owned consumer."""

    root: Path
    parent: subprocess.Popen[str]
    backend: str
    image: str = ""
    display: str = ""
    consumer: subprocess.Popen[str] | None = None

    def send(self, command: str) -> None:
        """Submit a native compositor command, not a final-device event."""
        assert self.parent.stdin is not None
        self.parent.stdin.write(command + "\n")
        self.parent.stdin.flush()

    def snapshot(self) -> dict[str, object]:
        """Read an atomically published snapshot of actual application input."""
        path = self.root / "receiver.json"
        if not path.exists():
            return {}
        return object_record(json.loads(path.read_text(encoding="utf-8")))

    def observed(
        self, predicate: Callable[[dict[str, object]], bool], *, seconds: float = 8
    ) -> dict[str, object]:
        """Bound a real outcome; missing observations fail instead of skipping."""
        deadline = time.monotonic() + seconds
        state: dict[str, object] = {}
        while time.monotonic() < deadline:
            if self.consumer is not None and self.consumer.poll() is not None:
                pytest.fail(f"actual consumer exited with {self.consumer.returncode}")
            state = self.snapshot()
            if predicate(state):
                return state
            time.sleep(0.02)
        pytest.fail("actual consumer input outcome missing: " + json.dumps(state))

    def quiet(self, state: dict[str, object]) -> None:
        """Reject repeated delivery after the requested transitions have settled."""
        time.sleep(0.2)
        assert self.snapshot()["events"] == state["events"]

    def position(self) -> None:
        """Establish parent pointer focus before testing an ordinary movement.

        The parent's first motion may establish wl_pointer.enter. The second
        identical absolute command has zero delta and establishes a numeric
        baseline independently of relative motion or initial cursor placement.
        """
        kind = 0x404 if self.backend == "wayland" else 0x400
        prefix = len(events(self.snapshot(), kind))
        self.send("absolute 240 200")
        self.observed(lambda state: len(events(state, kind)) > prefix)
        self.send("absolute 240 200")
        self.observed(lambda state: state.get("pointer") == [240, 200])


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


def _admit_receiver(receiver: Receiver, name: str, *, deadline: float) -> None:
    """Hold input until effective resources and the actual app identity are proven."""
    child = receiver.consumer
    assert child is not None
    assert child.stdin is not None
    assert child.stdout is not None
    await_resource_gate(child.stdout, deadline=deadline)
    proof = admit_resources(
        docker=docker_command(os.environ),
        name=name,
        image=receiver.image,
        gate=child.stdin,
        deadline=deadline,
    )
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
    """Own the actual stock display boundary, real receiver and finite cleanup."""
    image, build_id = selected_candidate()
    stock = request.node.name.startswith("test_parent_and_stock_gamepad_")
    stock_arguments = (
        [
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
        ]
        if stock
        else []
    )
    backend = str(request.param)
    # Only owned producer/consumer containers share this child bind. Stock cases
    # explicitly admit uinput/GPU resources, never host event nodes or session sockets.
    tmp_path.chmod(0o777)
    source = os.environ.get("GOW_PARENT_INPUT_SOURCE")
    stock_evidence: list[str] = []
    if stock:
        evidence = tmp_path / "stock-evidence"
        evidence.mkdir(mode=0o700)
        os.chown(evidence, 1000, 1000)
        stock_evidence = [
            "--mount",
            f"type=bind,src={evidence},dst=/home/retro/.native-evidence",
        ]
    source_mount: list[str] = []
    if source:
        package = Path(source).resolve(strict=True)
        assert package.is_dir()
        source_mount = [
            "--mount",
            f"type=bind,src={package},dst=/opt/gow-full-x86/batocera_gow,readonly",
        ]
    name = "gow-parent-consumer-" + uuid.uuid4().hex
    shim = os.environ.get("GOW_PARENT_INPUT_SHIM")
    shim_mount: list[str] = []
    if shim:
        artifact = Path(shim).resolve(strict=True)
        assert artifact.is_file()
        shim_mount = [
            "--mount",
            (
                f"type=bind,src={artifact},"
                "dst=/opt/gow-full-x86/native-parent-input/parent-pointer.so,readonly"
            ),
        ]
    (tmp_path / "candidate.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "nodeid": request.node.nodeid,
                "image": image,
                "build_id": build_id,
                "source_overlay": bool(source),
                "helper_overlay": bool(shim),
                "helper_path": (
                    "/opt/gow-full-x86/native-parent-input/parent-pointer.so"
                ),
            }
        ),
        encoding="utf-8",
    )
    with producer(tmp_path, stock=stock) as (parent, display):
        deadline = time.monotonic() + (60 if stock else 8)
        child = subprocess.Popen(  # noqa: S603 - authorized image and project-only overlay.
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
                *stock_arguments,
                "--network",
                "none",
                *stock_evidence,
                *shim_mount,
                "--mount",
                f"type=bind,src={tmp_path},dst=/shared",
                "--mount",
                f"type=bind,src={FIXTURES},dst=/fixtures,readonly",
                *source_mount,
                "-e",
                "PYTHONPATH=/opt/gow-full-x86",
                *(
                    [
                        "-e",
                        "PULSE_SERVER=unix:/shared/pulse-server",
                        "-e",
                        "PULSE_SINK=parent_fixture",
                        "-e",
                        "PULSE_SOURCE=parent_fixture.monitor",
                    ]
                    if stock
                    else []
                ),
                *(
                    []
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
                image,
                "-c",
                RESOURCE_GATE,
                "parent-resource-gate",
                "/usr/bin/python3",
                "/fixtures/parent_input.py",
                "display",
                "--backend",
                backend,
                "--display",
                display,
                *(["--stock"] if stock else []),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            receiver = Receiver(
                root=tmp_path,
                parent=parent,
                backend=backend,
                consumer=child,
                image=image,
                display=display,
            )
            _admit_receiver(receiver=receiver, name=name, deadline=deadline)
            yield receiver
        finally:
            (tmp_path / "stop").touch()
            try:
                stdout, stderr = child.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                docker(["stop", "--time", "2", name])
                stdout, stderr = child.communicate(timeout=5)
            (tmp_path / "consumer.stdout").write_text(stdout, encoding="utf-8")
            (tmp_path / "consumer.stderr").write_text(stderr, encoding="utf-8")
            if (tmp_path / "receiver.json").exists():
                shutil.copyfile(tmp_path / "receiver.json", tmp_path / "outcome.json")
            # Retain independent resource cleanup even when the owned child failed.
            absent(name)
            (tmp_path / "consumer-cleanup.json").write_text(
                json.dumps(
                    {"name": name, "returncode": child.returncode, "absent": True}
                ),
                encoding="utf-8",
            )
            assert child.returncode == 0, stderr
    retain_private_case(tmp_path, stock=stock)


def retain_private_case(root: Path, *, stock: bool) -> None:
    """Privatize observed JSON only after every owned consumer has retired."""
    assert not root.is_symlink()
    root.chmod(0o700)
    directories = {root}
    for path in root.rglob("*.json"):
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(descriptor)
            assert stat.S_ISREG(info.st_mode)
            assert info.st_nlink == 1
            assert info.st_uid in (os.getuid(), 1000)
            os.fchown(descriptor, os.getuid(), os.getgid())
            os.fchmod(descriptor, 0o600)
        finally:
            os.close(descriptor)
        directories.add(path.parent)
    for directory in directories:
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fchown(descriptor, os.getuid(), os.getgid())
            os.fchmod(descriptor, 0o700)
        finally:
            os.close(descriptor)
    if stock:
        qualification_checks.validate_parent_combined(root)


@contextmanager
def held_source_receiver(original: Receiver) -> Iterator[Receiver]:
    """Use a second existing stock probe for an explicit source-owner-loss control."""
    root = original.root / "held-source"
    root.mkdir(mode=0o777)
    root.chmod(0o777)
    evidence = root / "stock-evidence"
    evidence.mkdir(mode=0o700)
    os.chown(evidence, 1000, 1000)
    shutil.copyfile(original.root / "native-receiver", root / "native-receiver")
    (root / "native-receiver").chmod(0o755)
    mounts: list[str] = []
    for variable, target in (
        ("GOW_PARENT_INPUT_SOURCE", "/opt/gow-full-x86/batocera_gow"),
        (
            "GOW_PARENT_INPUT_SHIM",
            "/opt/gow-full-x86/native-parent-input/parent-pointer.so",
        ),
    ):
        value = os.environ.get(variable)
        if value:
            mounts.extend(
                [
                    "--mount",
                    (
                        f"type=bind,src={Path(value).resolve(strict=True)},"
                        f"dst={target},readonly"
                    ),
                ]
            )
    name = "gow-parent-consumer-" + uuid.uuid4().hex
    deadline = time.monotonic() + 60
    child = subprocess.Popen(  # noqa: S603 - same exact candidate and owned mounts.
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
            "--network",
            "none",
            "--mount",
            f"type=bind,src={root},dst=/shared",
            "--mount",
            f"type=bind,src={original.root},dst=/parent,readonly",
            "--mount",
            f"type=bind,src={evidence},dst=/home/retro/.native-evidence",
            "--mount",
            f"type=bind,src={FIXTURES},dst=/fixtures,readonly",
            *mounts,
            "-e",
            "PYTHONPATH=/opt/gow-full-x86",
            "-e",
            "PULSE_SERVER=unix:/parent/pulse-server",
            "-e",
            "PULSE_SINK=parent_fixture",
            "-e",
            "PULSE_SOURCE=parent_fixture.monitor",
            "--entrypoint",
            "/bin/sh",
            original.image,
            "-c",
            RESOURCE_GATE,
            "parent-resource-gate",
            "/usr/bin/python3",
            "/fixtures/parent_input.py",
            "display",
            "--backend",
            original.backend,
            "--display",
            "/parent/" + original.display,
            "--stock",
            "--disconnect",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdin is not None
        assert child.stdout is not None
        await_resource_gate(child.stdout, deadline=deadline)
        proof = admit_resources(
            docker=docker_command(os.environ),
            name=name,
            image=original.image,
            gate=child.stdin,
            deadline=deadline,
        )
        (root / "consumer-resources.json").write_text(
            json.dumps(proof), encoding="utf-8"
        )
        receiver = Receiver(
            root=root,
            parent=original.parent,
            backend=original.backend,
            consumer=child,
            image=original.image,
            display=original.display,
        )
        receiver.observed(
            lambda value: value.get("backend") == original.backend,
            seconds=max(0, deadline - time.monotonic()),
        )
        yield receiver
    finally:
        forced = child.poll() is None
        if forced:
            docker(["stop", "--time", "2", name])
        stdout, stderr = child.communicate(timeout=10)
        (root / "consumer.stdout").write_text(stdout, encoding="utf-8")
        (root / "consumer.stderr").write_text(stderr, encoding="utf-8")
        absent(name)
        (root / "consumer-cleanup.json").write_text(
            json.dumps(
                {
                    "name": name,
                    "returncode": child.returncode,
                    "absent": True,
                    "forced_stop": forced,
                }
            ),
            encoding="utf-8",
        )
        assert not forced, (
            "held-source control did not complete its own backend teardown"
        )
        assert child.returncode in (0, 1), stderr


def observe_record(
    root: Path, name: str, predicate: Callable[[dict[str, object]], bool]
) -> dict[str, object]:
    """Bound independent kernel/service receipts, never fill missing observations."""
    deadline = time.monotonic() + 15
    path = root / name
    value: dict[str, object] = {}
    while time.monotonic() < deadline:
        if path.exists():
            value = object_record(json.loads(path.read_text(encoding="utf-8")))
            if predicate(value):
                return value
        time.sleep(0.02)
    pytest.fail("owned observation missing: " + name + ": " + json.dumps(value))


def held_source_and_parent_teardown(original: Receiver) -> dict[str, object]:
    """Observe automatic held-source cleanup without sending any release edge."""
    assert original.consumer is not None
    assert original.consumer.wait(timeout=15) == 0
    with held_source_receiver(original) as receiver:
        code = 30 if receiver.backend == "wayland" else 4
        receiver.position()
        receiver.send("key 30 1")
        receiver.send("button 272 1")
        before = receiver.observed(
            lambda value: value.get("held") == [code] and value.get("buttons") == 1,
        )
        (receiver.root / "hold-guide").touch()
        observe_record(
            receiver.root,
            "source-observation.json",
            lambda value: value.get("held_guide") is True,
        )
        observe_record(
            receiver.root,
            "final-observation.json",
            lambda value: value.get("events") == [[1, 42, 1], [1, 59, 1]],
        )
        (receiver.root / "disconnect-held-source").touch()
        source = observe_record(
            receiver.root,
            "source-withdrawal.json",
            lambda value: value.get("status") == "passed",
        )
        after = receiver.observed(
            lambda value: value.get("held") == [code] and value.get("buttons") == 1,
        )
        receiver.quiet(after)
        final = observe_record(
            receiver.root,
            "final-observation.json",
            lambda value: (
                value.get("events") == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
            ),
        )
        assert final["events"] == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
        lost = observe_record(
            receiver.root,
            "probe-owner-loss.json",
            lambda value: value.get("returncode") == -9,
        )
        assert lost["returncode"] == -9
        assert lost["release_sent_by_fixture"] is False
        source.update(
            parent_keys_preserved=True, parent_before=before, parent_after=after
        )
        (receiver.root / "source-withdrawal.json").write_text(
            json.dumps(source),
            encoding="utf-8",
        )
        (receiver.root / "parent-terminal-request.json").write_text(
            json.dumps({"held": after["held"], "buttons": after["buttons"]}),
            encoding="utf-8",
        )
        receiver.send("quit")
        assert receiver.parent.wait(timeout=10) == 0
        assert receiver.consumer is not None
        code = receiver.consumer.wait(timeout=15)
        session = object_record(
            json.loads(
                (receiver.root / "session-exit.json").read_text(encoding="utf-8")
            )
        )
        assert session["returncode"] == code
        assert session["parent_terminal_requested"] is True
        terminal = object_record(
            json.loads(
                (receiver.root / "final-withdrawal.json").read_text(encoding="utf-8")
            )
        )
        assert terminal["status"] == "passed"
        assert (
            terminal["scope"]
            == "terminal parent display teardown after successful stock lifecycle"
        )
        assert terminal["held_parent"] == {
            "held": after["held"],
            "buttons": after["buttons"],
        }
        assert all(
            terminal[key] is True
            for key in ("reader_enodev", "node_absent", "sysfs_absent")
        )
    shutil.copyfile(
        original.root / "final-withdrawal.json",
        original.root / "stock-final-withdrawal.json",
    )
    (original.root / "source-withdrawal.json").write_text(
        json.dumps(source), encoding="utf-8"
    )
    (original.root / "final-withdrawal.json").write_text(
        json.dumps(terminal), encoding="utf-8"
    )
    return source


@pytest.mark.runtime
def test_parent_keyboard_press_release_and_modifiers_once(
    parent_receiver: Receiver,
) -> None:
    """An ordinary modified letter reaches the actual focused app exactly once."""
    receiver = parent_receiver
    for command in ("key 42 1", "key 30 1", "key 30 0", "key 42 0"):
        receiver.send(command)
    state = receiver.observed(lambda value: len(events(value, 0x301)) >= 2)
    if receiver.backend == "wayland":
        assert [(item["code"], item["mod"]) for item in events(state, 0x300)] == [
            (42, 0),
            (30, 1),
        ]
        assert [item["code"] for item in events(state, 0x301)] == [30, 42]
    else:
        assert [(item["scancode"], item["mod"]) for item in events(state, 0x300)] == [
            (225, 1),
            (4, 1),
        ]
        assert [item["scancode"] for item in events(state, 0x301)] == [4, 225]
    assert state["held"] == []
    assert state["focused"] is True
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_pointer_button_and_scroll_once(parent_receiver: Receiver) -> None:
    """Actual pointer button and one v120 wheel detent reach native/X11 apps."""
    receiver = parent_receiver
    receiver.position()
    receiver.send("button 272 1")
    receiver.observed(lambda value: value.get("buttons") == 1)
    receiver.send("button 272 0")
    receiver.send("axis 0 120")
    state = receiver.observed(
        lambda value: bool(events(value, 0x403)) and value.get("buttons") == 0
    )
    expected_button = 272 if receiver.backend == "wayland" else 1
    assert [item["button"] for item in events(state, 0x401)] == [expected_button]
    assert [item["button"] for item in events(state, 0x402)] == [expected_button]
    assert len(events(state, 0x403)) == 1
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_absolute_and_relative_pointer_coordinates_once(
    parent_receiver: Receiver,
) -> None:
    """One native relative command must move the cursor once, not twice."""
    receiver = parent_receiver
    receiver.position()
    receiver.send("relative 15 10")
    state = receiver.observed(lambda value: value.get("pointer") == [255, 210])
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_held_key_is_neutral_after_focus_return(
    parent_receiver: Receiver,
) -> None:
    """Release while an owned sibling has focus must not stick on return."""
    receiver = parent_receiver
    code = 48 if receiver.backend == "wayland" else 5
    receiver.send("key 48 1")
    receiver.observed(lambda value: value.get("held") == [code])
    sibling = receiver.root / "unfocus"
    sibling.touch()
    receiver.observed(lambda value: value.get("focused") is False)
    receiver.send("key 48 0")
    # Wayland reports the real release at the sibling. SDL/Xwayland releases
    # held keys on focus loss; the subsequent fresh down/up below establishes
    # that the parent release was processed before focus returned.
    receiver.observed(
        lambda value: (
            value.get("held") == []
            and any(
                item.get("code" if receiver.backend == "wayland" else "scancode")
                == code
                for item in events(value, 0x301)
            )
        )
    )
    sibling.unlink()
    state = receiver.observed(lambda value: value.get("focused") is True)
    assert state["held"] == []
    prefix = len(events(state, 0x300))
    receiver.send("key 48 1")
    receiver.send("key 48 0")
    state = receiver.observed(lambda value: len(events(value, 0x300)) > prefix)
    assert state["held"] == []
    assert len(events(state, 0x300)) == prefix + 1
    assert events(state, 0x300)[-1]["mod"] == 0
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_locked_relative_motion_and_absolute_return(
    parent_receiver: Receiver,
) -> None:
    """Real child locks retain raw deltas and do not poison later absolute input."""
    receiver = parent_receiver
    receiver.position()
    lock = receiver.root / "relative"
    lock.touch()
    state = receiver.observed(lambda value: value.get("relative") is True)
    kind = 0x404 if receiver.backend == "wayland" else 0x400
    prefix = len(events(state, kind))
    receiver.send("relative 15 10")
    state = receiver.observed(lambda value: len(events(value, kind)) > prefix)
    assert [(item["xrel"], item["yrel"]) for item in events(state, kind)[prefix:]] == [
        (15, 10)
    ]
    receiver.quiet(state)
    lock.unlink()
    receiver.observed(lambda value: value.get("relative") is False)
    receiver.send("absolute 300 240")
    state = receiver.observed(lambda value: value.get("pointer") == [300, 240])
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_and_stock_gamepad_menu_exit_without_reflection(
    parent_receiver: Receiver,
) -> None:
    """Keep real stock gamepad/Guide actions alive alongside native parent input."""
    receiver = parent_receiver
    checkpoint = object_record(
        json.loads(
            (receiver.root / "stock-checkpoint.json").read_text(encoding="utf-8")
        )
    )
    assert checkpoint["status"] == "waiting"
    receiver.position()
    receiver.send("key 30 1")
    receiver.send("key 30 0")
    state = receiver.observed(lambda value: bool(events(value, 0x301)))
    assert len(events(state, 0x300)) == len(events(state, 0x301)) == 1
    receiver.send("relative 15 10")
    state = receiver.observed(lambda value: value.get("pointer") == [255, 210])
    receiver.quiet(state)
    observed = object_record(
        json.loads(
            (receiver.root / "final-observation.json").read_text(encoding="utf-8")
        )
    )
    assert observed["events"] == [], (
        "native parent input must not be mirrored into the final"
    )
    admission = object_record(
        json.loads(
            (receiver.root / "source-admission.json").read_text(encoding="utf-8")
        )
    )
    assert admission["input_fds"] == []
    assert admission["configured_evdev"] is False
    prefix = len(events(state, 0x400))
    (receiver.root / "final-motion").touch()
    state = receiver.observed(lambda value: len(events(value, 0x400)) > prefix)
    assert len(events(state, 0x400)) == prefix + 1
    pointer = state["pointer"]
    assert isinstance(pointer, list)
    # This path retains native libinput acceleration. Only parent-Wayland input
    # requires an exact unaccelerated delta; do not impose that on real evdev.
    assert pointer[0] > 255
    assert pointer[1] < 210
    receiver.quiet(state)
    final = object_record(
        json.loads(
            (receiver.root / "final-observation.json").read_text(encoding="utf-8")
        )
    )
    assert final["events"] == [[2, 0, 7], [2, 1, -4]]
    (receiver.root / "receiver-complete").touch()
    result_path = receiver.root / "stock-evidence/emulator-probe.json"
    receipt_path = receiver.root / "stock-evidence/stock-game-stop-receipt.json"
    deadline = time.monotonic() + 60
    while (
        not result_path.exists() or not receipt_path.exists()
    ) and time.monotonic() < deadline:
        time.sleep(0.02)
    result = object_record(json.loads(result_path.read_text(encoding="utf-8")))
    assert result["status"] == "passed", result
    assert object_record(result["parent_input_checkpoint"])["status"] == "passed"
    menus = result["menu_chords"]
    assert isinstance(menus, list)
    assert len(menus) == 2
    for raw in menus:
        menu = object_record(raw)
        assert menu["events"] == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
        assert menu["shortcut_api_used"] is False
        assert menu["neutral"] is True
    transition = object_record(result["transition"])
    assert transition["same_emulator_exited"] is True
    assert transition["launcher_code"] == 0
    assert transition["forced_teardown"] is False
    source = held_source_and_parent_teardown(receiver)
    (receiver.root / "combined-outcome.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "status": "passed",
                "checkpoint": checkpoint,
                "parent_final_events": observed["events"],
                "producer_admission": admission,
                "final_pointer_events": final["events"],
                "stock_result": "stock-evidence/emulator-probe.json",
                "source_withdrawal": source,
                "terminal_parent_disconnect": True,
            }
        ),
        encoding="utf-8",
    )
