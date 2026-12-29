"""Observe exact stock and userdata keyboard policy without changing it."""

import os
import stat
from pathlib import Path
from xml.etree import ElementTree as ET

from batocera_gow.runtime.input.admission import DiagnosticError

MAX_KEYBOARD_XML_BYTES = 2 * 1024 * 1024


USER_KEYBOARD = Path(
    "/home/retro/userdata/system/configs/emulationstation/es_input.cfg"
)


STOCK_KEYBOARD = Path("/usr/share/emulationstation/es_input.cfg")


def keyboard_xml(path: Path) -> tuple[ET.Element, dict[str, object]]:
    """Read a bounded stable regular XML file without following its final link."""
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_KEYBOARD_XML_BYTES:
            message = "Native keyboard XML is not a bounded regular file"
            raise DiagnosticError(message)
        data = stream.read(MAX_KEYBOARD_XML_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (
            (
                before.st_dev,
                before.st_ino,
                before.st_mode,
                before.st_uid,
                before.st_gid,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            != (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_uid,
                after.st_gid,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            )
            or (path.lstat().st_dev, path.lstat().st_ino)
            != (after.st_dev, after.st_ino)
            or len(data) > MAX_KEYBOARD_XML_BYTES
            or b"<!DOCTYPE" in data.upper()
            or b"<!ENTITY" in data.upper()
        ):
            message = "Native keyboard XML changed or contains unsupported declarations"
            raise DiagnosticError(message)
    try:
        root = ET.fromstring(data)  # noqa: S314 - bounded XML rejects DTD/entity declarations before parsing.
    except ET.ParseError as error:
        message = "Native keyboard XML is malformed"
        raise DiagnosticError(message) from error
    if root.tag != "inputList":
        message = "Native keyboard XML inputList is missing"
        raise DiagnosticError(message)
    return root, {
        "path": str(path),
        "identity": [
            after.st_dev,
            after.st_ino,
            after.st_uid,
            after.st_gid,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ],
    }


def inspect_keyboard_configuration(*, user: Path, stock: Path) -> dict[str, object]:
    """Pin effective exact Keyboard/-1 policy and require SPACE32 for start.

    Contextual stock loading tries an exact userdata match before the shared
    configuration. An ambiguous or non-exact keyboard block refuses rather than
    guessing an approximate match. No configuration is modified.
    """
    roots: list[tuple[str, ET.Element, dict[str, object]]] = []
    try:
        user_root, user_receipt = keyboard_xml(user)
    except FileNotFoundError:
        user_receipt = {"path": str(user), "absent": True}
    else:
        roots.append(("userdata", user_root, user_receipt))
    stock_root, stock_receipt = keyboard_xml(stock)
    roots.append(("stock", stock_root, stock_receipt))
    for label, root, receipt in roots:
        keyboard = [
            item
            for item in root.findall("inputConfig")
            if item.get("type") == "keyboard"
            or item.get("deviceGUID") == "-1"
            or item.get("deviceName") == "Keyboard"
        ]
        if not keyboard:
            continue
        if (
            len(keyboard) != 1
            or keyboard[0].get("type") != "keyboard"
            or keyboard[0].get("deviceGUID") != "-1"
            or keyboard[0].get("deviceName") != "Keyboard"
        ):
            message = "Native keyboard XML has ambiguous or approximate policy"
            raise DiagnosticError(message)
        bindings = [
            dict(item.attrib)
            for item in keyboard[0].findall("input")
            if item.get("name") == "start" or item.get("id") == "32"
        ]
        if bindings != [{"name": "start", "type": "key", "id": "32", "value": "1"}]:
            message = "Effective native keyboard start is not uniquely SPACE32"
            raise DiagnosticError(message)
        return {
            "selected": label,
            "configuration": receipt,
            "userdata": user_receipt,
            "stock": stock_receipt,
            "start": {"type": "key", "id": 32, "value": 1},
            "exact_es_source_revision": "unknown",
        }
    message = "Effective native keyboard SPACE32 start binding is missing"
    raise DiagnosticError(message)
