"""Validate confined stock construction and actual target before publication."""

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.child_process import verify_application
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.ordinary import COMPLETION_TIMEOUT, load_route
from batocera_gow.runtime.input.sources import node_identity
from batocera_gow.runtime.input.udev import UdevPublisher

from .protocol import output_admitted

STOP_TIMEOUT = COMPLETION_TIMEOUT
LAST_STANDARD_FD = 2
if TYPE_CHECKING:
    from .contracts import GenerationAuthority


def admit_target(owner: "GenerationAuthority") -> None:  # noqa: C901, PLR0912, PLR0915 - keep independent confinement, actual target and admission refusals explicit.
    """Validate confinement, exact target identity and actual stock admission."""
    if owner.pin is None or owner.events is None or owner.grant is None:
        message = "Shortcut child identity is absent"
        raise RuntimeError(message)
    verify_application(process=owner.pin, uid=owner.uid, gid=owner.gid)
    fields = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{owner.pin.pid}/status").read_text().splitlines()
        if ":" in line
    )
    if (
        int(fields["CapBnd"], 16)
        or set(map(int, fields["Groups"].split())) != set(owner.groups)
        or Path(f"/proc/{owner.pin.pid}/fd").stat().st_uid != 0
    ):
        message = "Shortcut child retains unexpected credentials"
        raise RuntimeError(message)
    for entry in Path(f"/proc/{owner.pin.pid}/fd").iterdir():
        info = entry.stat()
        number = int(entry.name)
        if (info.st_dev, info.st_ino) == owner.grant.inner_identity:
            message = "Shortcut child retained a temporary grant directory FD"
            raise RuntimeError(message)
        if number > LAST_STANDARD_FD:
            flags = dict(
                line.split(":", 1)
                for line in Path(f"/proc/{owner.pin.pid}/fdinfo/{number}")
                .read_text()
                .splitlines()
                if ":" in line
            )
            if not int(flags["flags"].strip(), 8) & os.O_CLOEXEC:
                message = "Shortcut child retained an exec-inheritable descriptor"
                raise RuntimeError(message)
    if owner.receipt.get("creator") is None:
        if (
            any(owner.events.values())
            or owner.node is not None
            or owner.receipt.get("output") not in ("inactive-no-output", "action-only")
        ):
            message = "Configured shortcut output has no usable kernel target"
            raise RuntimeError(message)
        return
    configured = any(owner.events.values())
    output = owner.receipt.get("output")
    if output not in ("usable", "inactive-no-output", "action-only") or (
        (output == "usable") != configured
    ):
        message = "Stock shortcut output disposition is invalid"
        raise RuntimeError(message)
    owner.discover()
    if (
        owner.node is None
        or owner.reader is None
        or owner.receipt.get("creator") != owner.creator
        or owner.receipt.get("sysname") != owner.kernel_name
        or owner.receipt.get("node") != str(owner.node.path)
        or owner.receipt.get("devt") != owner.node.path.stat().st_rdev
    ):
        message = "Stock UInput returned a foreign or missing shortcut target"
        raise RuntimeError(message)
    keys, relative = (
        read_ioctl_bits(descriptor=owner.reader, request=0x80804521, size=128),
        read_ioctl_bits(descriptor=owner.reader, request=0x80804522, size=128),
    )
    if keys != owner.events["1"] or relative != owner.events["2"]:
        message = "Kernel shortcut target capabilities differ from the prepared union"
        raise RuntimeError(message)
    info = Path(f"/proc/{owner.pin.pid}/fd/{owner.creator}").stat()
    if node_identity(info) != owner.grant.identity or info.st_nlink != 0:
        message = "Shortcut creator is not the exact deleted temporary alias"
        raise RuntimeError(message)
    if not configured:
        # Retain and inspect the real empty target, but advertise no input
        # class or delivery route. Teardown still owns its creator and node.
        return
    owner.route.publish_ordinary()
    owner.publisher = UdevPublisher(
        syspath=Path("/sys/devices/virtual/input")
        / str(owner.kernel_name)
        / owner.node.path.name,
        node=owner.node.path,
        devt=owner.node.path.stat().st_rdev,
        valid=owner.target_live,
        required_class="ID_INPUT_KEY" if keys else "ID_INPUT_MOUSE",
        _ignored_seat="gow-shortcut-" + str(owner.generation),
    )
    owner.wait_udev("add")
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline:
        owner.guard()
        ordinary = load_route(str(owner.node.path), root=owner.root)
        if output_admitted(
            owner.stock_details(),
            str(owner.node.path),
            owner.events,
            ordinary=ordinary,
        ):
            owner.route.accept_completion(deadline)
            return
        time.sleep(0.02)
    message = "Stock did not admit the configured shortcut target"
    raise RuntimeError(message)
