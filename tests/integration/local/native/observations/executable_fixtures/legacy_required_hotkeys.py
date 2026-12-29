"""Public integrity exercise with real processes and modeled Docker/proc numbering."""

import io
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path, PosixPath
from typing import TYPE_CHECKING, Self, override

import pytest

import batocera_gow.host.remote_payload.native.request as target_request
from batocera_gow.common.records import record
from batocera_gow.host.remote_payload.native.observations import (
    legacy_process,
    process_identity,
    startup,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.session import inspect_integrity
from batocera_gow.host.remote_payload.native.state import OwnedState

from .legacy_init_seed import (
    ObservedOperations,
    modeled_init_files,
)

if TYPE_CHECKING:
    from collections.abc import Callable

FIXTURE_MODULE = (
    "tests.integration.local.native.observations."
    "executable_fixtures.legacy_required_hotkeys"
)
TOP_LINE_LIMIT = 65
CASE_ID = "transport/lifecycle"
COMMAND = [
    "/usr/bin/python3",
    "/opt/gow-full-x86/integration.py",
    "run",
    CASE_ID,
    "--manifest-version",
    "1",
]


class OwnedPeer:
    """Borrow a descendant pinned by an actual pidfd owned by the fixture."""

    def __init__(self, pid: int, resources: ExitStack) -> None:
        """Register the borrowed descendant descriptor with the fixture owner."""
        self.pid = pid
        self.descriptor = os.pidfd_open(pid)
        resources.callback(os.close, self.descriptor)

    def kill(self) -> None:
        """Kill only this pinned owned descendant."""
        signal.pidfd_send_signal(self.descriptor, signal.SIGKILL)

    def wait(self, timeout: int) -> None:
        """Observe actual death without claiming to reap a grandchild."""
        if not select.select([self.descriptor], [], [], timeout)[0]:
            msg = "owned descendant did not exit"
            raise TimeoutError(msg)


def tree(role: str, root: Path) -> None:
    """Keep real init/session/creator ancestry, reaping each direct child."""
    if role == "init" and (root / "shell-session").exists():
        child = subprocess.Popen(  # noqa: S603 - exact owned shell-commandword fixture.
            [
                "/bin/sh",
                "-c",
                'exec python3 -m "$1" --tree session "$2"',
                "sh",
                FIXTURE_MODULE,
                str(root),
            ],
            env={
                **os.environ,
                "PATH": str(Path(sys.executable).parent)
                + os.pathsep
                + os.environ.get("PATH", ""),
            },
        )
    else:
        child = subprocess.Popen(  # noqa: S603 - fixed fixture child tree.
            [sys.executable, "-m", FIXTURE_MODULE, "--tree", "session", str(root)]
            if role == "init"
            else [
                sys.executable,
                str(Path(__file__).parents[3] / "processes/sleep_child.py"),
            ],
        )

    def stop(_signal: int, _frame: object) -> None:
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        (root / (role + "-child")).write_text(str(child.pid), encoding="utf-8")
        while True:
            time.sleep(1)
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=5)


class RoleOperations(ObservedOperations):
    """Model only external Docker responses, not role or lifetime validation."""

    def __init__(self, state: OwnedState, child: subprocess.Popen[bytes]) -> None:
        """Borrow the actual init and provide bounded external observations."""
        super().__init__(state, child)
        self.candidates: list[int] = []
        self.inspections = 0
        self.top_visible = True
        self.installed: dict[str, object] = {}
        self.after_inspection: Callable[[], None] = lambda: None

    def top_output(
        self, _context: ObservationContext, *args: str, max_lines: int = 64
    ) -> tuple[bytes, str]:
        """Supply bounded PID locators while root proc authenticates roles."""
        assert args == ("top", "b" * 64, "-eo", "pid,ppid,uid,args")
        assert max_lines == TOP_LINE_LIMIT
        # Deliberately misleading argv and PPID. Neither is root-side authority.
        if not self.top_visible:
            return b"", "unavailable"
        rows = "".join(f"{pid} 999 0 decoy-command\n" for pid in self.candidates)
        return ("PID PPID UID COMMAND\n" + rows).encode(), "complete"

    @override
    def command(self, argv: list[str], data: str | None = None) -> str:
        assert argv[:3] == ["docker", "exec", "-i"]
        assert json.loads(data or "{} ")["transport_diagnostic"] is True
        self.inspections += 1
        self.after_inspection()
        return json.dumps({"ok": True, "result": self.installed})


class OwnedTree:
    """Own direct children and borrow pinned descendants until ordered cleanup."""

    def __init__(self, root: Path, resources: ExitStack) -> None:
        """Start a real init/session/creator tree inside the owned fixture."""
        self.children: list[subprocess.Popen[bytes]] = []
        resources.callback(self.reap)
        self.init = self.spawn(
            [sys.executable, "-m", FIXTURE_MODULE, "--tree", "init", str(root)]
        )
        deadline = time.monotonic() + 5
        while not (root / "session-child").exists():
            if time.monotonic() > deadline:
                msg = "owned process tree did not become ready"
                raise TimeoutError(msg)
            time.sleep(0.01)
        self.session = OwnedPeer(int((root / "init-child").read_text()), resources)
        self.creator = OwnedPeer(int((root / "session-child").read_text()), resources)
        self.decoy = self.spawn(
            [
                sys.executable,
                str(Path(__file__).parents[3] / "processes/sleep_child.py"),
            ]
        )

    def spawn(self, command: list[str]) -> subprocess.Popen[bytes]:
        """Register one owned direct child for unconditional cleanup."""
        child = subprocess.Popen(  # noqa: S603 - owned finite fixture process only.
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.children.append(child)
        return child

    def reap(self) -> None:
        """Stop each direct child, allowing it to reap its own descendants."""
        for child in self.children:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)


def role_files(root: Path, owned: OwnedTree, mapping: dict[str, Path]) -> int:
    """Model container numbering/argv but retain kernel host parent and start."""
    expected_start = 0
    for child, pid, role in (
        (owned.init, 1, "init"),
        (owned.session, 22, "session"),
        (owned.creator, 23, "hotkeys"),
        (owned.decoy, 24, "foreign"),
    ):
        process = Path(f"/proc/{child.pid}")
        status = root / f"{role}-status"
        status.write_text(f"NSpid:\t{child.pid}\t{pid}\n", encoding="utf-8")
        mapping[str(process / "status")] = status
        if role == "init":
            continue
        head, tail = (process / "stat").read_text().rsplit(") ", 1)
        fields = tail.split()
        # Only fault cases alter this stat snapshot; ancestry is actual.
        stat_file = root / f"{role}-stat"
        stat_file.write_text(head + ") " + " ".join(fields), encoding="utf-8")
        mapping[str(process / "stat")] = stat_file
        command = root / f"{role}-command"
        arguments = ["/usr/bin/python3", "/opt/gow-full-x86/runtime.py", role]
        if role == "session":
            arguments.extend(COMMAND)
            if (root / "shell-session").exists():
                # Preserve actual shell exec argv0; only unavailable installed paths
                # and container numbering are modeled at this external boundary.
                actual = (process / "cmdline").read_bytes().split(b"\0")
                assert actual[0] == b"python3"
                arguments[0] = os.fsdecode(actual[0])
        command.write_bytes(
            b"\0".join(os.fsencode(value) for value in arguments) + b"\0"
        )
        mapping[str(process / "cmdline")] = command
        if role == "hotkeys":
            expected_start = int(fields[19])
    mapping[f"/proc/{owned.init.pid}/root/usr/bin/python3"] = Path(
        f"/proc/{owned.init.pid}/exe"
    )
    return expected_start


def installed_observation(fault: str, start: int) -> dict[str, object]:
    """Supply independent installed source and uinput actor observations."""
    return {
        "legacy_input": {
            "sources": [
                {
                    "role": "final",
                    "source_pid": 24 if fault == "wrong-source" else 23,
                }
            ],
            "final_source_start": start + 1 if fault == "wrong-start" else start,
        },
        "uinput_actors": [
            {
                "pid": 23,
                "parent_pid": 22,
                "application_root_pid": 99 if fault == "wrong-root" else 22,
                "start_time_ticks": start,
            }
        ],
    }


def file_fault(
    *, root: Path, owned: OwnedTree, mapping: dict[str, Path], fault: str
) -> None:
    """Inject command, namespace, executable, parent or visibility errors."""
    command_faults = {
        "wrong-command": (
            "hotkeys",
            b"/usr/bin/python3\0/opt/gow-full-x86/runtime.py\0frontend\0",
        ),
        "wrong-session": (
            "session",
            b"/usr/bin/python3\0/opt/gow-full-x86/runtime.py\0session\0foreign\0",
        ),
        "shell-wrong-tail": (
            "session",
            b"python3\0/opt/gow-full-x86/runtime.py\0session\0foreign\0",
        ),
        "wrong-session-python": (
            "session",
            b"python3.12\0/opt/gow-full-x86/runtime.py\0session\0"
            + b"\0".join(value.encode() for value in COMMAND)
            + b"\0",
        ),
    }
    if fault in command_faults:
        role, command = command_faults[fault]
        (root / f"{role}-command").write_bytes(command)
    elif fault == "shell-executable":
        mapping[f"/proc/{owned.session.pid}/exe"] = root
    elif fault in ("namespace", "executable", "no-visibility"):
        suffix = {"namespace": "ns/pid", "executable": "exe", "no-visibility": "status"}
        mapping[f"/proc/{owned.creator.pid}/{suffix[fault]}"] = (
            root / "absent" if fault == "no-visibility" else root
        )
    elif fault == "wrong-parent":
        path = root / "hotkeys-stat"
        head, tail = path.read_text(encoding="utf-8").rsplit(") ", 1)
        fields = tail.split()
        fields[1] = str(owned.init.pid)
        path.write_text(head + ") " + " ".join(fields), encoding="utf-8")
    elif fault == "ambiguous":
        mapping[f"/proc/{owned.decoy.pid}/cmdline"] = root / "hotkeys-command"


def lifetime_fault(
    *, root: Path, owned: OwnedTree, operation: RoleOperations, fault: str
) -> None:
    """Kill or mutate a role at the public installed-inspection boundary."""

    def die() -> None:
        owned.creator.kill()
        owned.creator.wait(timeout=5)

    def change() -> None:
        (root / "hotkeys-command").write_bytes(b"foreign\0")

    if fault == "dead":
        die()
    elif fault == "dies-during":
        operation.after_inspection = die
    elif fault == "changed-during":
        operation.after_inspection = change


def capture(
    *,
    operation: RoleOperations,
    owned: OwnedTree,
    mapping: dict[str, Path],
) -> dict[str, object]:
    """Exercise public integrity without invoking private helpers in assertions."""

    class ObservedPath(PosixPath):
        @override
        def __truediv__(self, value: str | os.PathLike[str]) -> Self:
            path = super().__truediv__(value)
            return type(self)(mapping.get(str(path), path))

    with (
        pytest.MonkeyPatch.context() as patch,
        io.TextIOWrapper(io.BufferedReader(io.BytesIO(b'{"timeout":10}'))) as request,
    ):
        patch.setattr(process_identity, "Path", ObservedPath)
        patch.setattr(legacy_process, "Path", ObservedPath)
        patch.setattr(startup, "bounded_startup_output", operation.top_output)

        def inspect() -> dict[str, object]:
            return inspect_integrity(operation)

        output = io.StringIO()
        patch.setattr(operation, "dispatch", inspect)
        patch.setattr(target_request, "Operations", lambda _request: operation)
        patch.setattr(sys, "stdin", request)
        patch.setattr(sys, "stdout", output)
        status = target_request.main()
        response = json.loads(output.getvalue())
        if status:
            return {
                "refused": response["operation_failure"]["category"],
                "failure": response["operation_failure"],
            }
        result = response["result"]
        return {
            "proof": result["legacy_required_hotkeys"],
            "creator_host": owned.creator.pid,
            "session_host": owned.session.pid,
        }


def exercise(root: Path, fault: str) -> dict[str, object]:
    """Own every process/file; model namespace numbering but retain actual pidfds."""
    before = len(list(Path("/proc/self/fd").iterdir()))
    with ExitStack() as resources:
        if fault in {"shell-commandword", "shell-wrong-tail", "shell-executable"}:
            (root / "shell-session").touch()
        owned = OwnedTree(root, resources)
        state = OwnedState(root, "a" * 32 + "-receivers", "owner", 1000, 1000)
        case_id = "frontend/full" if fault == "wrong-init-role" else CASE_ID
        command = [*COMMAND[:3], case_id, *COMMAND[4:]]
        _, _, _, mapping = modeled_init_files(
            root=root, child=owned.init, command=command
        )
        start = role_files(root=root, owned=owned, mapping=mapping)
        operation = RoleOperations(state, owned.init)
        operation.request["canonical_id"] = case_id
        config = record(operation.container["Config"])
        config["Cmd"] = command
        operation.container["Config"] = config
        operation.top_visible = fault != "top-unavailable"
        operation.container["Id"] = "b" * 64
        operation.candidates = [
            owned.init.pid,
            owned.session.pid,
            owned.creator.pid,
            owned.decoy.pid,
        ]
        operation.installed = installed_observation(fault, start)
        file_fault(root=root, owned=owned, mapping=mapping, fault=fault)
        lifetime_fault(root=root, owned=owned, operation=operation, fault=fault)
        observed = capture(operation=operation, owned=owned, mapping=mapping)
        observed["inspections"] = operation.inspections
    observed["descriptor_delta"] = len(list(Path("/proc/self/fd").iterdir())) - before
    observed["descendants_reaped"] = all(
        not Path(f"/proc/{peer.pid}").exists()
        for peer in (owned.session, owned.creator)
    )
    observed["reaped"] = all(child.returncode is not None for child in owned.children)
    return observed


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--tree":
        tree(sys.argv[2], Path(sys.argv[3]))
        raise SystemExit(0)
    if len(sys.argv) != 3:
        message = "usage: legacy_required_hotkeys.py OWNED_TEMP_PARENT FAULT"
        raise SystemExit(message)
    with tempfile.TemporaryDirectory(
        prefix="legacy-role-", dir=sys.argv[1]
    ) as directory:
        sys.stdout.write(json.dumps(exercise(Path(directory), sys.argv[2])) + "\n")
