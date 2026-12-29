"""Pin userdata rules and publish only owned transient LabWC configuration."""

import os
import stat
from contextlib import ExitStack
from pathlib import Path
from xml.etree import ElementTree as ET

from batocera_gow.runtime.emulators.overrides import publish_absent_config
from batocera_gow.runtime.input.requests import TRANSPORT_MODE

MAX_RULES_XML_BYTES = 2 * 1024 * 1024


def _rules_directory(*, stack: ExitStack, home: Path, uid: int, gid: int) -> int:
    """Open owned rule directories and publish only newly created ownership."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    if not home.is_absolute() or ".." in home.parts or home == Path("/"):
        message = "LabWC requires an absolute initialized profile home"
        raise ValueError(message)
    current = os.open("/", flags)
    stack.callback(os.close, current)
    for ancestor in home.parts[1:]:
        current = os.open(path=ancestor, flags=flags, dir_fd=current)
        stack.callback(os.close, current)
    for component in (None, "userdata", "system", ".config", "labwc"):
        if component is not None:
            created = False
            parent = os.fstat(current)
            if component in (".config", "labwc"):
                try:
                    os.mkdir(path=component, mode=0o700, dir_fd=current)
                    created = True
                except FileExistsError:
                    pass
            current = os.open(path=component, flags=flags, dir_fd=current)
            stack.callback(os.close, current)
            if created:
                info = os.fstat(current)
                inherited_gid = (
                    parent.st_gid if parent.st_mode & stat.S_ISGID else os.getegid()
                )
                if (
                    (info.st_uid, info.st_gid) != (os.geteuid(), inherited_gid)
                    or stat.S_IMODE(info.st_mode) & 0o777 != stat.S_IRWXU
                    or os.listdir(current)  # noqa: PTH208 - inspect the pinned directory, not its replaceable path.
                ):
                    message = "New LabWC directory was substituted"
                    raise RuntimeError(message)
                os.fchown(current, uid, gid)
                os.fchmod(current, 0o755)
        info = os.fstat(current)
        if (info.st_uid, info.st_gid) != (uid, gid):
            message = "Unsafe userdata LabWC directory ownership"
            raise RuntimeError(message)
    return current


def _prepare_rules(home: Path, uid: int, gid: int, stock_rules: Path) -> Path:
    """Pin userdata before root reads or creates an absent user rule file."""
    with ExitStack() as stack:
        current = _rules_directory(stack=stack, home=home, uid=uid, gid=gid)
        try:
            descriptor = os.open(
                path="rc.xml", flags=os.O_PATH | os.O_NOFOLLOW, dir_fd=current
            )
        except FileNotFoundError:
            disposition = publish_absent_config(
                current=current,
                expected=stock_rules.read_bytes(),
                uid=uid,
                gid=gid,
                override_name="rc.xml",
            )
            if disposition != "installed":
                message = "LabWC rules appeared during startup; preserving destination"
                raise RuntimeError(message) from None
        else:
            stack.callback(os.close, descriptor)
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (info.st_uid, info.st_gid) != (uid, gid)
            ):
                message = "Unsafe userdata LabWC rules"
                raise RuntimeError(message)
    return home / "userdata/system/.config/labwc/rc.xml"


def _transport_rules(home: Path, uid: int, gid: int) -> str:
    """Project original no-repeat diagnostic policy without changing user rules."""
    with ExitStack() as stack:
        current = _rules_directory(stack=stack, home=home, uid=uid, gid=gid)
        descriptor = os.open(
            "rc.xml", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=current
        )
        stream = stack.enter_context(os.fdopen(descriptor, "rb"))
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or (info.st_uid, info.st_gid) != (uid, gid)
        ):
            message = "Unsafe userdata LabWC rules"
            raise RuntimeError(message)
        data = stream.read(MAX_RULES_XML_BYTES + 1)
    if len(data) > MAX_RULES_XML_BYTES:
        message = "LabWC diagnostic rules exceed the bounded XML input size"
        raise RuntimeError(message)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        message = "LabWC diagnostic rules require UTF-8 XML"
        raise RuntimeError(message) from error
    upper = text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        message = "LabWC diagnostic rules contain unsupported XML declarations"
        raise RuntimeError(message)
    root = ET.fromstring(text)  # noqa: S314 - bounded UTF-8; DTD/entities rejected.
    keyboard = root.find("keyboard")
    if keyboard is None:
        keyboard = ET.SubElement(root, "keyboard")
    repeat = keyboard.find("repeatRate")
    if repeat is None:
        repeat = ET.SubElement(keyboard, "repeatRate")
    repeat.text = "0"
    return ET.tostring(root, encoding="unicode")


def prepare_config(  # noqa: PLR0913 - owned paths, app identity and diagnostic selector.
    runtime: Path,
    uid: int,
    gid: int,
    *,
    home: Path,
    stock_rules: Path,
    transport_mode: str | None = None,
) -> Path:
    """Use stock/user rules without physical-display autostart or root path races.

    Existing userdata bytes and ownership remain untouched. Root pins every
    userdata ancestor without following links, then creates only an absent file
    through the existing exclusive publication boundary.
    """
    if transport_mode not in (None, TRANSPORT_MODE):
        message = "Unsupported native transport diagnostic"
        raise ValueError(message)
    rules = _prepare_rules(home=home, uid=uid, gid=gid, stock_rules=stock_rules)
    diagnostic_rules = (
        _transport_rules(home, uid, gid) if transport_mode is not None else None
    )
    config = runtime / "labwc"
    config.mkdir(mode=0o700)
    descriptor = os.open(config, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        parent = runtime.stat()
        inherited_gid = parent.st_gid if parent.st_mode & stat.S_ISGID else os.getegid()
        if (
            (info.st_uid, info.st_gid) != (os.geteuid(), inherited_gid)
            or stat.S_IMODE(info.st_mode) & 0o777 != stat.S_IRWXU
            or os.listdir(descriptor)  # noqa: PTH208 - only the pinned fresh directory may receive root writes.
        ):
            message = "Transient LabWC configuration directory was substituted"
            raise RuntimeError(message)
        names: tuple[str, ...] = ("autostart", "shutdown", "environment")
        if transport_mode is None:
            os.symlink(src=str(rules), dst="rc.xml", dir_fd=descriptor)
        else:
            names = (*names, "rc.xml")
        for name in names:
            child = os.open(
                path=name,
                flags=os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                mode=0o600,
                dir_fd=descriptor,
            )
            with os.fdopen(child, "w", encoding="utf-8") as stream:
                os.fchown(stream.fileno(), uid, gid)
                if name == "rc.xml" and diagnostic_rules is not None:
                    stream.write(diagnostic_rules)
        os.fchown(descriptor, uid, gid)
    finally:
        os.close(descriptor)
    return config
