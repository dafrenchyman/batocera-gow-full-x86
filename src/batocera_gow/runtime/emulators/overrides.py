"""Publish scoped EmulationStation catalog additions without replacing user files."""

import os
import stat
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path

MAX_CATALOG_BYTES = 1024 * 1024
PRIVATE_DIRECTORY_MODE = 0o700
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _directory(stack: ExitStack, parent: int, name: str) -> int:
    """Borrow a parent and register each opened directory for cleanup."""
    descriptor = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
    stack.callback(os.close, descriptor)
    return descriptor


def _userdata(stack: ExitStack, home: Path, uid: int, gid: int) -> int:
    """Open owned userdata through pinned no-follow directory descriptors."""
    current = os.open("/", DIRECTORY_FLAGS)
    stack.callback(os.close, current)
    for component in home.parts[1:]:
        current = _directory(stack, current, component)
    for name in (None, "userdata", "system", "configs", "emulationstation"):
        if name is not None:
            parent_info = os.fstat(current)
            created_gid = (
                parent_info.st_gid
                if parent_info.st_mode & stat.S_ISGID
                else os.getegid()
            )
            try:
                os.mkdir(name, PRIVATE_DIRECTORY_MODE, dir_fd=current)
            except FileExistsError:
                pass
            else:
                child = _directory(stack, current, name)
                created = os.fstat(child)
                if (
                    (created.st_uid, created.st_gid) != (os.geteuid(), created_gid)
                    or stat.S_IMODE(created.st_mode) & 0o777 != PRIVATE_DIRECTORY_MODE
                    # Enumerate the pinned FD; a path lookup would reopen a race.
                    or os.listdir(child)  # noqa: PTH208
                ):
                    message = "New system override directory was substituted"
                    raise RuntimeError(message)
                os.fchown(child, uid, gid)
                os.fchmod(child, 0o755)
            current = _directory(stack, current, name)
        info = os.fstat(current)
        if (info.st_uid, info.st_gid) != (uid, gid):
            message = "Unsafe system override directory ownership"
            raise RuntimeError(message)
    return current


def publish_absent_config(  # noqa: PLR0913 - publication bytes, pinned directory and ownership/mode are separate immutable inputs.
    current: int,
    expected: bytes,
    uid: int,
    gid: int,
    override_name: str,
    *,
    mode: int = 0o644,
) -> str:
    """Publish complete bytes exclusively through a pinned owned directory.

    Args:
        current: Borrowed no-follow directory FD for the admitted destination.
        expected: Complete trusted configuration bytes.
        uid: Application owner of the new file.
        gid: Application group of the new file.
        override_name: One basename within the supplied directory.
        mode: Exact mode of newly published project configuration or hook.

    Returns:
        Installed or preserved-concurrent-destination. Existing files are never
        opened for writing or replaced.

    Raises:
        ValueError: If the destination is not a basename.
        RuntimeError: If the private staging directory is substituted.
        OSError: If staging or exclusive publication fails.
    """
    if not override_name or "/" in override_name or "\x00" in override_name:
        message = "Configuration destination must be a basename"
        raise ValueError(message)
    # The app can rename entries in its parent. Pin a root-only staging
    # directory so it cannot substitute the source between write/chown and link.
    with ExitStack() as stack:
        temporary = ".gow-system-override-" + os.urandom(16).hex()
        os.mkdir(temporary, PRIVATE_DIRECTORY_MODE, dir_fd=current)
        staging = _directory(stack, current, temporary)
        info = os.fstat(staging)
        parent = os.fstat(current)
        staging_gid = parent.st_gid if parent.st_mode & stat.S_ISGID else os.getegid()
        if (
            (info.st_uid, info.st_gid) != (os.geteuid(), staging_gid)
            or stat.S_IMODE(info.st_mode) & 0o777 != PRIVATE_DIRECTORY_MODE
            # This descriptor pins the root-only publication staging directory.
            or os.listdir(staging)  # noqa: PTH208
        ):
            message = "Unsafe system override publication directory"
            raise RuntimeError(message)
        stack.callback(os.rmdir, temporary, dir_fd=current)
        descriptor = os.open(
            "override",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=staging,
        )
        stack.callback(os.unlink, "override", dir_fd=staging)
        stack.callback(os.close, descriptor)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(expected)
            stream.flush()
            os.fsync(descriptor)
        os.fchown(descriptor, uid, gid)
        os.fchmod(descriptor, mode)
        try:
            os.link(
                "override",
                override_name,
                src_dir_fd=staging,
                dst_dir_fd=current,
                follow_symlinks=False,
            )
        except FileExistsError:
            return "preserved-concurrent-destination"
    return "installed"


def _read_catalog(directory: int, name: str) -> bytes:
    """Read bounded regular-file bytes without root-opening a user device."""
    # O_PATH inspects a user device/FIFO/symlink without opening it for root I/O.
    descriptor = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=directory)
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > MAX_CATALOG_BYTES
        ):
            message = "Unsafe or oversized catalog file"
            raise ValueError(message)
        with Path(f"/proc/self/fd/{descriptor}").open("rb") as stream:
            data = stream.read(MAX_CATALOG_BYTES + 1)
        if len(data) > MAX_CATALOG_BYTES:
            message = "Oversized catalog file"
            raise ValueError(message)
        return data
    finally:
        os.close(descriptor)


def _catalog_conflict(
    directory: int, system_name: str, override_name: str, *, reference: bytes
) -> str | None:
    """Preserve overlapping commands and any emulator list replaced by our asset."""
    replaces_emulators = any(
        system.findtext("name") == system_name and system.find("emulators") is not None
        for system in ET.fromstring(reference).findall("system")  # noqa: S314 - Packaged asset.
    )
    for name in os.listdir(directory):
        if name == override_name or not (
            name in ("es_systems.cfg", "es_systems_custom.cfg")
            or (name.startswith("es_systems_") and name.endswith(".cfg"))
        ):
            continue
        try:
            # Stock Expat rejects external entities and bounds entity amplification;
            # _read_catalog separately enforces the regular-file byte bound.
            root = ET.fromstring(_read_catalog(directory, name))  # noqa: S314
        except (OSError, ValueError, ET.ParseError):
            return "preserved-unreadable-user-catalog"
        for system in root.findall("system"):
            if system.findtext("name") == system_name and (
                system.find("command") is not None
                or any("command" in element.attrib for element in system.iter())
                or (replaces_emulators and system.find("emulators") is not None)
            ):
                return f"preserved-conflicting-{system_name}-command"
    return None


def _validate_selection(system_name: str, override_name: str) -> None:
    """Keep caller-selected destinations inside the catalog namespace."""
    if not system_name:
        message = "System override requires a system name"
        raise ValueError(message)
    if (
        "/" in override_name
        or "\x00" in override_name
        or not override_name.startswith("es_systems_")
        or not override_name.endswith(".cfg")
    ):
        message = "System override requires a partial catalog filename"
        raise ValueError(message)


def install_override(  # noqa: PLR0913 - App identity and catalog scope stay explicit.
    home: Path,
    uid: int,
    gid: int,
    asset: Path,
    *,
    system_name: str,
    override_name: str,
) -> str:
    """Install an absent scoped catalog in owned userdata.

    Expected bytes are a no-op. Modified destinations, unsafe files and
    overlapping commands are preserved and reported, never given an implicit
    overlay ordering. Directory descriptors keep root writes/chowns off paths
    that the app can substitute. The caller owns the profile's startup lease.

    Args:
        home: Absolute profile home whose userdata belongs to the app identity.
        uid: App user receiving newly created directories and the override.
        gid: App group receiving newly created directories and the override.
        asset: Explicit trusted packaged partial catalog.
        system_name: Exact frontend system name whose command must not overlap.
        override_name: Single es_systems_*.cfg filename for the project catalog.

    Returns:
        A stable install, no-op or preservation disposition. Conflicts identify
        the selected system as preserved-conflicting-<system_name>-command.

    Raises:
        OSError: If descriptor traversal or publication fails.
        RuntimeError: If the home is unsafe or directories have unrelated owners.
        ValueError: If the system name or catalog filename is invalid.
    """
    _validate_selection(system_name, override_name)
    expected = asset.read_bytes()
    if not home.is_absolute() or ".." in home.parts or home == Path("/"):
        message = "Unsafe system override home"
        raise RuntimeError(message)
    with ExitStack() as stack:
        current = _userdata(stack, home, uid, gid)
        try:
            existing = _read_catalog(current, override_name)
        except FileNotFoundError:
            existing = None
        except ValueError:
            return "preserved-modified-destination"
        if existing is not None and existing != expected:
            return "preserved-modified-destination"
        conflict = _catalog_conflict(
            current, system_name, override_name, reference=expected
        )
        if conflict is not None:
            return conflict
        if existing is not None:
            return "already-installed"
        # ES merges catalogs at startup. Install-if-missing is not migration.
        return publish_absent_config(
            current=current,
            expected=expected,
            uid=uid,
            gid=gid,
            override_name=override_name,
        )


def validate_override(installed: Path, asset: Path, *, system_name: str) -> bytes:
    """Require an unchanged installed catalog with no overlapping system command.

    This read-only check shares installation's bounded no-follow file policy and
    conflict detection. It neither installs a missing catalog nor repairs one.

    Args:
        installed: Exact project catalog path in the selected userdata.
        asset: Trusted packaged reference catalog to match byte-for-byte.
        system_name: Exact frontend system name whose command must not overlap.

    Returns:
        The matched reference bytes for caller-specific command validation.

    Raises:
        OSError: If the installed catalog or its parent cannot be safely opened.
        ValueError: If selection is invalid or the installed file is unsafe.
        RuntimeError: If installed bytes differ or a catalog overlaps the command.
    """
    _validate_selection(system_name, installed.name)
    descriptor = os.open(installed.parent, DIRECTORY_FLAGS)
    try:
        expected = asset.read_bytes()
        if (
            _read_catalog(descriptor, installed.name) != expected
            or _catalog_conflict(
                descriptor, system_name, installed.name, reference=expected
            )
            is not None
        ):
            message = (
                f"Expected installed {system_name} command is missing, "
                "modified or conflicting"
            )
            raise RuntimeError(message)
        return expected
    finally:
        os.close(descriptor)
