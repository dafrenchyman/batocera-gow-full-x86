"""Exercise installed runtime owners without a device, bus or display service.

Run with a noneditable wheel's isolated Python outside the checkout. Only the
explicit private workspace and one maintained ordinary-user child are owned.
"""

import argparse
import errno
import json
import os
import select
import subprocess
import sys
from contextlib import closing
from importlib import import_module
from importlib.metadata import distribution
from pathlib import Path
from types import ModuleType

from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    read_root_control_file,
)
from batocera_gow.runtime.input.context import context_file
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.inspection import (
    prepare_keyboard_inspection,
    stock_shortcut_inspection,
)
from batocera_gow.runtime.input.lease import (
    input_lease_refusal_causes,
    input_permitted,
    require_input_lease,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_identity, process_receipt
from batocera_gow.runtime.input.requests import load_native_request, transport_binding


class Arguments(argparse.Namespace):
    """Name the installed origin and the only writable workspace."""

    def __init__(self) -> None:
        """Initialize options that the required parser arguments replace."""
        super().__init__()
        self.installed_site_packages: Path = Path()
        self.workspace: Path = Path()


def arguments() -> Arguments:
    """Require independent installed and disposable filesystem roots."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-site-packages", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    value = Arguments()
    parser.parse_args(namespace=value)
    return value


def installed_owners(installed: Path) -> None:
    """Require defining wheel origins and production imports independent of probes."""
    names = (
        "input.actors",
        "input.admission",
        "input.bus",
        "input.child_process",
        "input.confinement",
        "input.context",
        "input.control",
        "input.devices",
        "input.events",
        "input.final_state",
        "input.gamepad",
        "input.hook",
        "input.inspection",
        "input.lease",
        "input.legacy",
        "input.legacy_control",
        "input.legacy_hotkeys",
        "input.legacy_recipe",
        "input.lifecycle",
        "input.ordinary",
        "input.packets",
        "input.process_pins",
        "input.processes",
        "input.receipt",
        "input.requests",
        "input.shortcut.client",
        "input.shortcut.completion",
        "input.shortcut.contracts",
        "input.shortcut.controls",
        "input.shortcut.generation",
        "input.shortcut.grant",
        "input.shortcut.peers",
        "input.shortcut.protocol",
        "input.shortcut.service",
        "input.shortcut.target",
        "input.sources",
        "input.stock.hotkeys",
        "input.stock_details",
        "input.udev",
        "input.udev_home",
        "input.worker.authority",
        "input.worker.descriptors",
        "input.worker.interfaces",
        "input.worker.legacy",
        "input.worker.lifecycle",
        "input.worker.prepared",
        "input.worker.protocol",
        "input.worker.stock",
        "input.xtest",
        "display.x11",
        "display.x11_protocol",
        "session.labwc",
        "session.cli",
        "session.configuration",
        "session.entrypoint",
        "session.environment",
        "session.identity",
        "session.legacy",
        "session.legacy_frontend",
        "session.native_client",
        "session.process",
        "session.startup",
        "session.state",
        "display.producer",
        "display.resolution_adapter",
        "display.session_timing",
        "display.timing_default",
        "session.frontend",
    )
    for name in names:
        owner = import_module("batocera_gow.runtime." + name)
        assert owner.__file__ is not None
        assert Path(owner.__file__).resolve().is_relative_to(installed)
    forbidden = {
        "batocera_gow.runtime.native_diagnostics",
        "batocera_gow.runtime.native_frontend",
        "batocera_gow.runtime.native_keyboard",
        "batocera_gow.runtime.native_transport_diagnostic",
    }
    assert not forbidden.intersection(sys.modules)
    assert not any(
        name.startswith("batocera_gow.runtime.diagnostics.") for name in sys.modules
    )
    assert not any(name.startswith("batocera_gow.host") for name in sys.modules)
    for module in tuple(sys.modules.values()):
        if isinstance(module, ModuleType) and module.__name__.startswith(
            "batocera_gow"
        ):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(installed)
    direct = distribution("batocera-gow").read_text("direct_url.json")
    if direct is not None:
        value: object = json.loads(direct)
        assert isinstance(value, dict)
        info: object = value.get("dir_info", {})
        assert isinstance(info, dict)
        assert info.get("editable") is not True
    # Resolution contracts are diagnostic collectors, not normal startup owners.
    collector = import_module(
        "batocera_gow.runtime.diagnostics.system.resolution.collection"
    )
    assert collector.__file__ is not None
    assert Path(collector.__file__).resolve().is_relative_to(installed)


def descriptors() -> set[str]:
    """Compare actual descriptor names without retaining an iterator FD."""
    return {path.name for path in Path("/proc/self/fd").iterdir()}


def owned_process() -> None:
    """Pin and release one real maintained child, then refuse its reaped identity."""
    before = descriptors()
    command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "child"]
    with subprocess.Popen(  # noqa: S603 - exact maintained inert child and isolated installed interpreter.
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        try:
            assert child.stdout is not None
            assert select.select([child.stdout], [], [], 5)[0]
            assert child.stdout.readline() == b"ready\n"
            with closing(OwnedProcess(child.pid)) as process:
                receipt = process_receipt(process)
                assert receipt["pid"] == child.pid
                assert receipt["parent"] == os.getpid()
                assert process_identity(child.pid) == (os.getpid(), process.start)
                stdout, stderr = child.communicate(timeout=5)
                assert stdout == stderr == b""
                assert child.returncode == 0
                try:
                    process_receipt(process)
                except ProcessLookupError:
                    pass
                else:
                    message = "Reaped child supplied a live process receipt"
                    raise AssertionError(message)
        finally:
            if child.poll() is None:
                child.terminate()
                child.communicate(timeout=5)
    assert not Path(f"/proc/{child.pid}").exists()
    assert descriptors() == before


def lease_refusals(workspace: Path) -> None:
    """Refuse actual untrusted lease/control ownership and missing permission."""
    before = descriptors()
    lease = workspace / "lease"
    payload = b'{"expires":999999999999}'
    lease.write_bytes(payload)
    lease.chmod(0o600)
    try:
        require_input_lease(lease)
    except DiagnosticError:
        pass
    else:
        message = "Ordinary-user lease gained root authority"
        raise AssertionError(message)
    try:
        read_root_control_file(lease, 4096)
    except DiagnosticError:
        pass
    else:
        message = "Ordinary-user control gained root authority"
        raise AssertionError(message)
    os.environ["GOW_NATIVE_LEASE"] = str(workspace / "missing-lease")
    try:
        input_permitted()
    except InterruptedError as error:
        causes = input_lease_refusal_causes(error)
        assert causes == [
            {
                "code": "missing",
                "class": "FileNotFoundError",
                "message": "Native lease file missing",
                "errno": errno.ENOENT,
            }
        ]
    else:
        message = "Missing renewable permission admitted input"
        raise AssertionError(message)
    finally:
        del os.environ["GOW_NATIVE_LEASE"]
    assert lease.read_bytes() == payload
    assert descriptors() == before


def request_refusals(workspace: Path) -> None:
    """Refuse actual untrusted request and lock authority without source effects."""
    before = descriptors()
    home = workspace / "home"
    home.mkdir(mode=0o700)
    home.joinpath(".native-control").mkdir(mode=0o700)
    try:
        load_native_request(
            env={},
            prefix="GOW_NATIVE_TRANSPORT",
            filename="transport-request.json",
            home=home,
        )
    except DiagnosticError:
        pass
    else:
        message = "Ordinary-user control directory gained root authority"
        raise AssertionError(message)
    try:
        transport_binding({}, home)
    except PermissionError:
        pass
    else:
        message = "Absent transport grant admitted a receiver"
        raise AssertionError(message)
    lock_root = workspace / "locks"
    lock_root.mkdir(mode=0o700)
    prepare_keyboard_inspection(lock_root)
    with stock_shortcut_inspection(lock_root):
        assert lock_root.joinpath("keyboard-inspection.lock").is_file()
    lock_root.joinpath("shortcut-inspection.lock").touch(mode=0o600)
    try:
        with stock_shortcut_inspection(lock_root):
            message = "Ordinary-user lock ancestry gained root authority"
            raise AssertionError(message)
    except DiagnosticError:
        pass
    assert descriptors() == before


def observation_refusals(workspace: Path) -> None:
    """Observe stable private context and refuse actual non-device ioctl input."""
    before = descriptors()
    context = workspace / "context"
    context.write_bytes(b'["libretro",{}]')
    context.chmod(0o600)
    observed = context_file(os.getuid(), context)
    assert observed is not None
    assert observed["value"] == ["libretro", {}]
    assert observed["uid"] == os.getuid()
    descriptor = os.open(context, os.O_RDONLY | os.O_CLOEXEC)
    observed_errno: int | None = None
    try:
        try:
            read_ioctl_bits(descriptor=descriptor, request=0x80084520, size=8)
        except OSError as error:
            observed_errno = error.errno
        else:
            message = "Regular file supplied evdev capabilities"
            raise AssertionError(message)
    finally:
        os.close(descriptor)
    assert observed_errno == errno.ENOTTY
    os.environ.pop("DISPLAY", None)
    os.environ.pop("XAUTHORITY", None)
    try:
        Desktop()
    except DiagnosticError:
        pass
    else:
        message = "Unbound display was admitted"
        raise AssertionError(message)
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "batocera_gow.runtime.input.bus", "refuse"],
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert completed.returncode == 1
    assert completed.stdout == b""
    assert b"Only fixed keyboard internal roles are supported" in completed.stderr
    assert descriptors() == before


def main() -> None:
    """Check the installed production boundary and only owned disposable effects."""
    assert os.getuid() != 0
    value = arguments()
    installed_owners(value.installed_site_packages.resolve(strict=True))
    value.workspace.mkdir(mode=0o700)
    owned_process()
    lease_refusals(value.workspace)
    request_refusals(value.workspace)
    observation_refusals(value.workspace)
    sys.stdout.write("Installed runtime operations passed\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["child"]:
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        sys.stdin.buffer.read(1)
    else:
        main()
