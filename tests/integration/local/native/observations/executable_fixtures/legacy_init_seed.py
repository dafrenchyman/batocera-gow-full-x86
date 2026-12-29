"""Exercise43 supervisor seeding and packaged request admission, without Docker."""

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path, PosixPath
from typing import Self, override

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.validation.container import ENTRYPOINT
from batocera_gow.host.remote_payload.native.diagnostics import seed_transport
from batocera_gow.host.remote_payload.native.observations import process_identity
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from batocera_gow.runtime.input import processes
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.requests import load_native_request
from batocera_gow.runtime.selection import LEGACY_SELECTION, profile_selection

COMMAND = [
    "/usr/bin/python3",
    "/opt/gow-full-x86/integration.py",
    "run",
    "transport/lifecycle",
    "--manifest-version",
    "1",
]


class ObservedOperations(Operations):
    """Model Docker metadata only; use real seed files, child lifetime and guards."""

    def __init__(self, state: OwnedState, child: subprocess.Popen[bytes]) -> None:
        """Borrow one real child while representing Docker's declared argv."""
        self.container: dict[str, object] = {
            "State": {"Pid": child.pid, "Running": True},
            "HostConfig": {"Privileged": False, "PidMode": "private"},
            "Config": {
                "Entrypoint": ENTRYPOINT,
                "Cmd": COMMAND,
                "Env": [
                    "GOW_NATIVE_TRANSPORT=stock-eight",
                    "GOW_NATIVE_TRANSPORT_RUN=" + state.run_id,
                    "GOW_NATIVE_TRANSPORT_IMAGE=sha256:" + "a" * 64,
                    "GOW_NATIVE_TRANSPORT_BUILD_ID=" + "d" * 32,
                    "GOW_NATIVE_TRANSPORT_OWNER=" + state.token,
                ],
            },
        }
        super().__init__(
            {
                "timeout": 10,
                "wolf_container": "fixture-only",
                "api_socket": "/fixture-only",
                "transport_diagnostic": True,
                "canonical_id": "transport/lifecycle",
                **LEGACY_SELECTION.record(),
                "case_id": state.run_id,
                "container_id": "b" * 64,
                "image": "sha256:" + "a" * 64,
                "build_id": "d" * 32,
                "source": "worktree",
                "stock_sha256": "e" * 64,
            }
        )

    @override
    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        del allow_absent, completed_lease
        return self.container

    @override
    def docker(self, *argv: str) -> str:
        assert argv == ("image", "inspect", "sha256:" + "a" * 64)
        return json.dumps(
            [
                {
                    "Id": "sha256:" + "a" * 64,
                    "Config": {
                        "Entrypoint": ENTRYPOINT,
                        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
                        "Labels": {
                            "org.opencontainers.image.revision": "worktree",
                            "io.gow.full-x86.input.sha256": "e" * 64,
                            "org.opencontainers.image.version": "43.1",
                            "io.gow.full-x86.cpu-variant": "generic",
                            "io.gow.full-x86.display-backend": "xwayland-openbox",
                            "io.gow.full-x86.experimental": "true",
                            "io.gow.full-x86.source.kind": "worktree",
                            "io.gow.full-x86.build-id": "d" * 32,
                        },
                    },
                }
            ]
        )


def modeled_init_files(
    *, root: Path, child: subprocess.Popen[bytes], command: Sequence[str]
) -> tuple[Path, Path, Path, dict[str, Path]]:
    """Keep real process operands while modeling only container PID1 numbering."""
    command_file = root / "init-command"
    command_file.write_bytes(
        b"\0".join(os.fsencode(value) for value in [*ENTRYPOINT, *command]) + b"\0"
    )
    actual_stat = Path(f"/proc/{child.pid}/stat").read_text()
    head, fields = actual_stat.rsplit(") ", 1)
    parts = fields.split()
    parts[1] = "0"
    stat_file = root / "container-init-stat"
    stat_file.write_text(head + ") " + " ".join(parts))
    package = root / "package"
    package.mkdir()
    selection = package / "image-selection.json"
    selection.write_text(json.dumps(LEGACY_SELECTION.record()))
    mapping = {
        f"/proc/{child.pid}/cmdline": command_file,
        "/proc/1/cmdline": command_file,
        "/proc/1/stat": stat_file,
        "/proc/1/status": Path(f"/proc/{child.pid}/status"),
        "/proc/1/ns/pid": Path(f"/proc/{child.pid}/ns/pid"),
        "/proc/1/exe": Path(f"/proc/{child.pid}/exe"),
    }
    return command_file, package, selection, mapping


def change_host_command(
    operation: ObservedOperations, command: Path, fault: str
) -> None:
    """Inject only the independent host argv/configuration mismatch selected."""
    if fault == "host-command":
        command.write_bytes(
            command.read_bytes().replace(b"integration.py", b"foreign_integration.py")
        )
    elif fault == "changed-config-command":
        configuration = record(operation.container["Config"])
        configuration["Cmd"] = ["/opt/gow-full-x86/frontend.sh"]
        operation.container["Config"] = configuration
        command.write_bytes(
            b"\0".join(
                os.fsencode(value)
                for value in [*ENTRYPOINT, "/opt/gow-full-x86/frontend.sh"]
            )
            + b"\0"
        )


def exercise(root: Path, uid: int, gid: int, fault: str) -> dict[str, object]:
    """Model container PID1/argv without replacing real root and namespace IDs."""
    state = OwnedState(root, "a" * 32 + "-receivers", "fixture-owner", uid, gid)
    pin = state.allocate()
    result: dict[str, object] = {
        "fault": fault,
        "scope": "root-files/process; modeled Docker and container PID1 numbering",
    }
    child = subprocess.Popen(  # noqa: S603 - fixed owned idle fixture.
        [
            sys.executable,
            str(Path(__file__).parents[3] / "processes/sleep_child.py"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        command, package, selection, mapping = modeled_init_files(
            root=root, child=child, command=COMMAND
        )

        class ObservedPath(PosixPath):
            @override
            def __truediv__(self, value: str | os.PathLike[str]) -> Self:
                path = super().__truediv__(value)
                return type(self)(mapping.get(str(path), path))

        def diagnostic_path(value: str | os.PathLike[str]) -> Path:
            return mapping.get(os.fspath(value), Path(value))

        operation = ObservedOperations(state, child)
        change_host_command(operation, command, fault)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(process_identity, "Path", ObservedPath)
            patch.setattr(processes, "Path", diagnostic_path)
            patch.setattr(processes, "RUNTIME_ROOT", package)
            try:
                seeded = seed_transport(context=operation, state=state, pin=pin)
            except NativeError as error:
                result.update(
                    host_refused=type(error).__name__,
                    published=(
                        state.path / ".native-control/transport-request.json"
                    ).exists(),
                )
            else:
                result["seeded"] = seeded["seeded"]
                if fault == "reader-command":
                    command.write_bytes(
                        command.read_bytes().replace(
                            b"integration.py", b"foreign_integration.py"
                        )
                    )
                elif fault == "wrong-selection":
                    selection.write_text(
                        json.dumps(profile_selection("batocera-v44-v3").record())
                    )
                environment = dict(
                    str(item).split("=", 1)
                    for item in sequence(record(operation.container["Config"])["Env"])
                )
                try:
                    observed = load_native_request(
                        environment,
                        prefix="GOW_NATIVE_TRANSPORT",
                        filename="transport-request.json",
                        home=state.path,
                    )
                except DiagnosticError as error:
                    result["reader_refused"] = type(error).__name__
                else:
                    result["binding_matches"] = observed == seeded["binding"]
    finally:
        child.terminate()
        child.wait(timeout=5)
        state.remove(pin)
    result["owned_absent"] = not state.path.exists()
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        prefix="legacy-init-seed-", dir=sys.argv[1]
    ) as directory:
        sys.stdout.write(
            json.dumps(
                exercise(
                    Path(directory), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
                )
            )
            + "\n"
        )
