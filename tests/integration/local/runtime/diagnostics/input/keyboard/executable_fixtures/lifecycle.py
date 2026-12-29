"""Exercise KeyboardDiagnostic with ordinary resources and explicit input models.

The real owner, Unix control, holder code, pidfds, lease files, receipts, readers
and ownership-safe removal run. FIFO creation/capability ioctls, udev events,
stock mapping/focus, native-init admission and independent input inspection are
models. A relay translates only bytes actually written by the production holder;
it never manufactures a requested edge or claims stock/kernel/UI delivery.
"""

import errno
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import ExitStack
from pathlib import Path
from typing import override
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.frontend.keyboard_client import KeyboardClient
from batocera_gow.runtime.diagnostics.input.keyboard import diagnostic as keyboard
from batocera_gow.runtime.diagnostics.input.keyboard import (
    evidence,
    observation,
    protocol,
    source,
)
from batocera_gow.runtime.input import inspection
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import Source, node_identity
from batocera_gow.runtime.input.udev import UdevPublisher
from tests.integration.local.runtime.diagnostics.input.keyboard import (
    fixtures as input_model,
)


def record(path: Path) -> dict[str, object]:
    """Read real root-published JSON without exporting private paths."""
    value: object = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        message = "Expected fixture JSON object"
        raise TypeError(message)
    return {str(key): item for key, item in value.items()}


def actor(role: str, path: Path) -> None:
    """Keep real peers live with readiness, or use the production public client."""
    if role == "client":
        with KeyboardClient(path) as client:
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            for line in sys.stdin:
                sys.stdout.write(json.dumps(client.request(line.strip())) + "\n")
                sys.stdout.flush()
        return
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    for _ in sys.stdin:
        pass


class BoundaryDiagnostic(keyboard.KeyboardDiagnostic):
    """Replace stock/native-only observations, never transitions or teardown."""

    def __init__(self, model: input_model.InputModel, final: Source) -> None:
        """Assemble the production owner with explicitly modeled stock observations."""
        self.model = model
        super().__init__(
            env={"DBUS_SYSTEM_BUS_ADDRESS": "unix:path=modeled-private-bus"},
            uid=0,
            gid=0,
            focus_command=(),
            final=final,
            compositor=model.compositor,
            check=model.check,
            root=model.root,
        )

    @override
    def admit(self, client: OwnedProcess) -> None:
        # Installed immutable observer argv and native PID1 ancestry cannot exist
        # in this host fixture. SO_PEERCRED and subsequent pidfd checks stay real.
        """Require the bound peer before granting diagnostic source authority."""
        self.binding = record(self.root / "request.json")
        self.client, self.client_identity = client, process_receipt(client)
        self.expires = time.monotonic() + 30
        self.client_env = {
            "XDG_RUNTIME_DIR": str(self.root),
            "WAYLAND_DISPLAY": "wayland-local",
        }
        self.display = self.display_receipt()
        self.focus = self.observe_focus()
        self.frontend = OwnedProcess(self.model.frontend.pid)
        self.frontend_identity = process_receipt(self.frontend)
        self.guard()

    @override
    def ancestry(self, pid: int) -> None:
        # Container PID1/confinement policy is separately covered, not host ancestry.
        """Require the same live source ancestry for keyboard observation."""
        del pid

    @override
    def observe_focus(self) -> dict[str, object]:
        """Read the independently observed frontend focus and identity."""
        self.last_focus = time.monotonic()
        return dict(self.model.focus)

    @override
    def details(self) -> dict[str, object]:
        """Read the selected stock context and exact final-source association."""
        return {
            "context": ["emulationstation", {"menu": 57}],
            "mappings": [
                [
                    [str(self.node.path), "modeled-stock-source"],
                    ["menu", {"139": "menu"}],
                ]
            ]
            if self.model.mapping and self.node is not None
            else [],
        }

    @override
    def root_observation(self) -> dict[str, object]:
        # No /dev/uinput or namespace-wide kernel-creator inspection is claimed.
        """Obtain independent root evidence for the current keyboard phase."""
        contents = self.root.joinpath("keyboard.json").read_bytes()
        return {
            "phase": self.phase,
            "source_live": self.holder is not None and self.holder.poll() is None,
            "holder": self.holder_receipt,
            "creators": "modeled-kernel-identity",
            "receipt": json.loads(contents),
        }


def metadata(publisher: UdevPublisher, root: Path) -> dict[str, object]:
    """Remap only the fixed installed metadata directory to a real private file."""
    entry = publisher.record
    if entry is None:
        message = "Missing ordinary record"
        raise RuntimeError(message)
    return {
        "path": str(root / entry.name),
        "identity": list(entry.identity or ()),
        "bytes": entry.content.decode(),
    }


def descriptors(
    pid: int, expected: os.stat_result, *, admitted: int | None
) -> list[int]:
    """Model input classification; verify the selected real compositor FD."""
    if admitted is None:
        return []
    try:
        info = Path(f"/proc/{pid}/fd/{admitted}").stat()
    except FileNotFoundError:
        return []
    return [admitted] if node_identity(info) == node_identity(expected) else []


def descriptor_closed(descriptor: int) -> bool:
    """Observe actual closure rather than infer it from an owner field reset."""
    try:
        os.fstat(descriptor)
    except OSError as error:
        if error.errno == errno.EBADF:
            return True
        raise
    return False


def request(
    owner: keyboard.KeyboardDiagnostic, client: subprocess.Popen[bytes], phase: str
) -> dict[str, object]:
    """Drive public tick until the production client receives its actual response."""
    if client.stdin is None or client.stdout is None:
        message = "Client streams missing"
        raise RuntimeError(message)
    client.stdin.write(phase.encode() + b"\n")
    client.stdin.flush()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        owner.tick()
        if select.select([client.stdout], [], [], 0.01)[0]:
            value: object = json.loads(client.stdout.readline())
            if isinstance(value, dict):
                return {str(key): item for key, item in value.items()}
    message = "Diagnostic response absent"
    raise TimeoutError(message)


def lease_checkpoints(model: input_model.InputModel) -> None:
    """Control read completion, including the original premature-open race."""
    if model.fault == "renewed-lease-before-read":
        model.observe_holder_lease("opened")
        model.renew_lease()
        model.resume_holder_lease()
        model.observe_holder_lease("refused")
        if model.holder is not None:
            model.holder.wait(timeout=3)
        return
    model.observe_holder_lease()
    if model.fault == "renewed-lease":
        # The old validation is complete and paused. The next open must select
        # the replacement, not an inode invalidated while its read was in flight.
        model.renew_lease()
        model.resume_holder_lease()
        model.observe_holder_lease()
        model.resume_holder_lease()


def run_cycle(
    *,
    model: input_model.InputModel,
    owner: BoundaryDiagnostic,
    client: subprocess.Popen[bytes],
    fault: str,
) -> dict[str, object]:
    """Exercise public control/tick/close without replacing owner decisions."""
    phases: list[dict[str, object]] = []
    result: dict[str, object] = {}
    descriptors_to_close: list[int] = []
    try:
        with patch.object(subprocess, "Popen", model.spawn):
            phases.append(request(owner, client, "idle"))
        descriptors_to_close = [
            descriptor
            for descriptor in (owner.reader, owner.final_reader)
            if descriptor is not None
        ]
        if owner.holder_pin is not None:
            descriptors_to_close.append(owner.holder_pin.fd)
        if owner.channel is not None:
            descriptors_to_close.append(owner.channel.fileno())
        lease_checkpoints(model)
        if fault == "renewed-lease-before-read":
            result["refused"] = model.lease_observations[-1]["error"]
            result["reason"] = model.lease_observations[-1]["reason"]
        else:
            phases.append(request(owner, client, "down"))
        if fault in ("cycle", "renewed-lease"):
            phases.append(request(owner, client, "up"))
            phases.append(request(owner, client, "withdraw"))
        elif fault == "abort":
            phases.append(request(owner, client, "abort"))
        elif fault in ("close", "renewed-lease-before-read"):
            owner.close()
        else:
            damage(model=model, owner=owner, client=client, fault=fault)
            owner.last_focus = 0
            deadline = time.monotonic() + 3
            while (
                owner.control is not None
                and not owner.control.closed
                and time.monotonic() < deadline
            ):
                owner.tick()
                time.sleep(0.001)
    except (OSError, RuntimeError, InterruptedError, ExceptionGroup) as error:
        result["refused"] = type(error).__name__
        result["reason"] = str(error)
        result["error_trace"] = traceback.format_exc()
    result["phase_receipts"] = [
        {"phase": item.get("phase"), "observations": item.get("observations")}
        for item in phases
    ]
    result["observation_descriptors_closed"] = all(
        descriptor_closed(descriptor) for descriptor in descriptors_to_close
    )
    result["observation_descriptor_count"] = len(descriptors_to_close)
    return result


def exercise(root: Path, fault: str) -> dict[str, object]:
    """Observe one real owner/control lifetime and summarize behavior, not wiring."""
    before = len(tuple(Path("/proc/self/fd").iterdir()))
    with ExitStack() as boundary:
        model = input_model.InputModel(root, fault)
        boundary.callback(model.close)
        result: dict[str, object] = {
            "fault": fault,
            "scope": "ordinary resources; modeled input/stock boundaries",
        }
        final_node = model.node(path=Path("final"), devt=0, gid=0)
        final_publisher = model.publisher(
            syspath=root,
            node=final_node.path,
            devt=0,
            valid=lambda: True,
            required_class="ID_INPUT_KEY",
        )
        final = input_model.OrdinaryFinal(
            process=model.compositor, node=final_node, publisher=final_publisher
        )
        boundary.callback(final.close)
        owner: BoundaryDiagnostic | None = None
        client: subprocess.Popen[bytes] | None = None
        lock = root / "keyboard-inspection.lock"
        lock.touch(mode=0o600)
        boundary.enter_context(
            patch.object(inspection, "_KEYBOARD_INSPECTION_LOCK", str(lock))
        )
        boundary.enter_context(patch.object(protocol, "HOME", model.home))
        boundary.enter_context(
            patch.object(
                protocol,
                "load_keyboard_request",
                lambda _: record(root / "request.json"),
            )
        )
        boundary.enter_context(patch.object(source, "EventNode", model.node))
        boundary.enter_context(patch.object(source, "UdevPublisher", model.publisher))
        boundary.enter_context(
            patch.object(
                evidence,
                "record_metadata",
                lambda publisher: metadata(publisher, root),
            )
        )
        boundary.enter_context(
            patch.object(
                evidence,
                "final_input_descriptors",
                lambda pid, info: descriptors(pid, info, admitted=model.final_writer),
            )
        )
        boundary.enter_context(
            patch.object(
                source, "device_identity", lambda _: ("event-local-keyboard", 0)
            )
        )
        boundary.enter_context(patch.object(source, "read_ioctl_bits", model.bits))
        boundary.enter_context(patch.object(evidence, "read_ioctl_bits", model.bits))
        boundary.enter_context(patch.object(observation, "read_ioctl_bits", model.bits))
        boundary.enter_context(patch.object(source, "open_udev_monitor", lambda: model))
        # pidfd_getfd/UI_GET_SYSNAME cannot attest a pipe as UInput. Only this
        # creator-inspection boundary is modeled; holder/process pins stay real.
        boundary.enter_context(
            patch.object(
                OwnedProcess,
                "duplicate",
                lambda *_: os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC),
            )
        )
        boundary.enter_context(
            patch.object(source, "sysname", lambda _: "input-local-keyboard")
        )
        try:
            owner = BoundaryDiagnostic(model, final)
            client = input_model.child("client", root / "keyboard.sock")
            initial = record(root / "keyboard.json")
            result.update(
                run_cycle(model=model, owner=owner, client=client, fault=fault)
            )
            receipt = record(root / "keyboard.json")
            result.update(
                receipt=receipt,
                processes={
                    "owner": os.getpid(),
                    "frontend": model.frontend.pid,
                    "client": client.pid,
                    "holder": model.holder.pid if model.holder is not None else None,
                },
                final_unchanged=initial["final"] == receipt["final"],
                trace=list(model.trace),
                holder_reaped=model.holder is not None
                and model.holder.poll() is not None,
                owned_source_absent=not (root / "event-local-keyboard").exists(),
                owned_metadata_absent=not (root / "c13:72").exists(),
                final_exists=final_node.path.exists(),
                holder_lease_observed=model.holder_lease_observed,
                lease_observations=list(model.lease_observations),
                lease_replacement=model.lease_replacement,
            )
            result["holder_stderr"] = (root / "holder.stderr").read_text()
            result["holder_exit"] = (
                model.holder.returncode if model.holder is not None else None
            )
        finally:
            with ExitStack() as cleanup:
                if client is not None:
                    cleanup.callback(input_model.stop, client)
                if owner is not None:
                    cleanup.callback(owner.close)
    result["foreign_preserved"] = all(
        path.exists() and path.read_bytes() == b"foreign-owned-by-case"
        for path in model.foreign_paths
    )
    result["descriptor_delta"] = len(tuple(Path("/proc/self/fd").iterdir())) - before
    return result


def damage(
    *,
    model: input_model.InputModel,
    owner: BoundaryDiagnostic,
    client: subprocess.Popen[bytes],
    fault: str,
) -> None:
    """Introduce meaningful lifetime changes through real resources or stock facts."""
    if fault == "cancel":
        model.cancelled = True
    elif fault in ("lease", "lease-revoked"):
        model.revoke_lease(expired=fault == "lease")
    elif fault == "focus":
        model.focus["active"] = False
    elif fault == "frontend-death":
        model.frontend.terminate()
        model.frontend.wait(timeout=3)
    elif fault == "client-death":
        client.terminate()
        client.wait(timeout=3)
    elif fault == "holder-death" and model.holder is not None:
        model.holder.send_signal(signal.SIGTERM)
        model.holder.wait(timeout=3)
    elif fault == "request":
        model.root.joinpath("request.json").write_text("{}")
    elif fault in ("foreign-node", "foreign-socket", "foreign-metadata"):
        paths = {
            "foreign-node": "event-local-keyboard",
            "foreign-socket": "keyboard.sock",
            "foreign-metadata": "c13:72",
        }
        path = model.root / paths[fault]
        path.rename(model.root / "retained-original")
        path.write_bytes(b"foreign-owned-by-case")
        model.foreign_paths.append(path)
        owner.close()
    elif fault == "final-replaced":
        path = model.root / "final"
        path.rename(model.root / "retained-final")
        path.write_bytes(b"foreign-owned-by-case")
        model.foreign_paths.append(path)
    else:
        message = "Unknown lifecycle case"
        raise ValueError(message)


def main() -> None:
    """Own the complete root-only temporary parent, including failure cleanup."""
    role = sys.argv[1]
    if role in ("client", "frontend"):
        actor(role, Path(sys.argv[2]))
        return
    with tempfile.TemporaryDirectory(
        prefix="keyboard-lifecycle-", dir="/run"
    ) as directory:
        sys.stdout.write(json.dumps(exercise(Path(directory), role)) + "\n")


if __name__ == "__main__":
    main()
