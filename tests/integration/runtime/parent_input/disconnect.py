"""Observe held-source loss and actual parent display terminal completion."""

import json
import os
import shutil
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from batocera_gow.host.common import docker_command
from batocera_gow.host.qualification.parent.native import parent_development_arguments
from batocera_gow.host.qualification.parent.resources import resource_arguments
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION

from .consumer import admit_receiver
from .producer import absent, docker, native_arguments
from .receiver import Receiver, object_record


@contextmanager
def held_source_receiver(original: Receiver) -> Iterator[Receiver]:
    """Repeat the compound's explicit owner-loss substep through normal startup."""
    root = original.root / "held-source"
    root.mkdir(mode=0o777)
    root.chmod(0o777)
    evidence = root / "stock-evidence"
    evidence.mkdir(mode=0o700)
    os.chown(evidence, 1000, 1000)
    name = "gow-parent-consumer-" + uuid.uuid4().hex
    identifier = (
        "parent-input/test_parent_and_stock_gamepad_menu_exit_without_reflection["
        + original.backend
        + "]"
    )
    deadline = time.monotonic() + 60
    # Fixed Docker argv repeats the admitted compound consumer recipe.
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
            "--network",
            "none",
            *parent_development_arguments(os.environ),
            "--mount",
            f"type=bind,src={root},dst=/shared",
            "--mount",
            f"type=bind,src={original.root},dst=/parent,readonly",
            "--mount",
            f"type=bind,src={evidence},dst=/home/retro/.native-evidence",
            "-e",
            "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
            "-e",
            "GOW_DEBUG=" + os.environ.get("GOW_PARENT_INPUT_DEBUG", "1"),
            "-e",
            "XDG_RUNTIME_DIR=/parent",
            "-e",
            "WAYLAND_DISPLAY=" + original.display,
            "-e",
            "GAMESCOPE_WIDTH=640",
            "-e",
            "GAMESCOPE_HEIGHT=480",
            "-e",
            "GAMESCOPE_REFRESH=30",
            "-e",
            "GOW_PARENT_INPUT_DISCONNECT=1",
            "-e",
            "PULSE_SERVER=unix:/parent/pulse-server",
            "-e",
            "PULSE_SINK=parent_fixture",
            "-e",
            "PULSE_SOURCE=parent_fixture.monitor",
            original.image,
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
            parent=original.parent,
            backend=original.backend,
            consumer=child,
            image=original.image,
            display=original.display,
        )
        admit_receiver(receiver=receiver, name=name, deadline=deadline)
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
