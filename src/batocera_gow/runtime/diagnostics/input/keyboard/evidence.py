"""Publish keyboard evidence and observe the pinned final keyboard."""

import json
import os
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import Source, final_input_descriptors
from batocera_gow.runtime.input.udev import UdevPublisher

from . import protocol

if TYPE_CHECKING:
    from .borrowing import KeyboardOwner


def metadata(source: Source) -> dict[str, object]:
    """Read the existing final publication without changing its ownership."""
    if source.udev is None or source.udev.record is None:
        message = "Final publication is absent"
        raise DiagnosticError(message)
    return record_metadata(source.udev)


def record_metadata(publisher: UdevPublisher) -> dict[str, object]:
    """Describe the pinned keyboard metadata record and its original bytes."""
    record = publisher.record
    if record is None or record.identity is None:
        message = "Keyboard metadata is absent"
        raise DiagnosticError(message)
    return {
        "path": "/run/udev/data/" + record.name,
        "identity": list(record.identity),
        "bytes": record.content.decode("ascii"),
    }


def observe_final(owner: "KeyboardOwner") -> dict[str, object]:
    """Observe the same pinned final and its sole compositor reader."""
    source = owner.final
    with owner.inspection():
        valid = source.valid()
    if (
        source.node is None
        or source.creator is None
        or source.reader is None
        or not valid
    ):
        message = "Final keyboard is not pinned for diagnostic"
        raise DiagnosticError(message)
    descriptors = final_input_descriptors(owner.compositor.pid, source.node.path.stat())
    if len(descriptors) != 1:
        message = "Final keyboard is not solely admitted"
        raise DiagnosticError(message)
    return {
        "source_pid": source.process.pid,
        "start": source.process.start,
        "creator_fd": source.number,
        "supervisor_creator_fd": source.creator,
        "sysname": source.sysname,
        "name": source.name,
        "devt": source.devt,
        "node": str(source.node.path),
        "node_identity": list(source.node.identity or ()),
        "metadata": metadata(source),
        "input_fds": descriptors,
        "relative_capabilities": read_ioctl_bits(
            descriptor=source.reader, request=0x80804522, size=128
        ),
        "compositor_pid": owner.compositor.pid,
        "compositor_start": owner.compositor.start,
    }


def publish(owner: "KeyboardOwner") -> dict[str, object]:
    """Publish the current receipt while holding this owner's inspection scope."""
    with owner.inspection():
        return publish_locked(owner)


def publish_locked(owner: "KeyboardOwner") -> dict[str, object]:
    """Atomically publish bounded evidence without changing the source lifetime."""
    value: dict[str, object] = {
        "schema": 1,
        "binding": owner.binding,
        "phase": owner.phase,
        "supervisor": process_receipt(owner.supervisor),
        "holder": owner.holder_receipt,
        "source": owner.source_receipt,
        "final": owner.final_receipt,
        "client": owner.client_identity,
        "focus": owner.focus,
        "observations": owner.observations,
        "cleanup": owner.cleanup,
        "history": owner.history,
        "root_phases": owner.root_phases,
    }
    content = (json.dumps(value, sort_keys=True) + "\n").encode()
    if len(content) > protocol.MAX_RECEIPT:
        message = "Keyboard receipt exceeded bound"
        raise DiagnosticError(message)
    path = owner.root / "keyboard.json"
    temporary = owner.root / ".keyboard.json"
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o644,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return value
