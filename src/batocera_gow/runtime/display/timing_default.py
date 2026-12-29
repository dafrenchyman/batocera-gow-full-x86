"""Maintain only the admitted project-owned v44 userdata timing default.

The caller owns the initialized profile's startup lease and runs as its app
identity before applications. Stock scope resolution and generation stay stock.
"""

import configparser
import json
import os
import re
import stat
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

KEY = b"global.retroarch.video_refresh_rate"
MARKER = ".gow-full-x86-timing.json"
MAX_BYTES = 4 * 1024 * 1024
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


@dataclass(frozen=True)
class TimingDefault:
    """Startup disposition, nominal producer Hz and user-policy disagreements."""

    disposition: str
    producer_refresh: int
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class _File:
    data: bytes
    info: os.stat_result
    attributes: tuple[tuple[str, bytes], ...]


def _read(directory: int, name: str) -> _File | None:
    """Pin a bounded owned regular file without following links or opening devices."""
    try:
        descriptor = os.open(
            path=name, flags=os.O_PATH | os.O_NOFOLLOW, dir_fd=directory
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > MAX_BYTES
            or (info.st_uid, info.st_gid) != (os.geteuid(), os.getegid())
        ):
            message = f"Unsafe timing file: {name}"
            raise RuntimeError(message)
        with Path(f"/proc/self/fd/{descriptor}").open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
            attributes = tuple(
                (key, os.getxattr(stream.fileno(), key))
                for key in os.listxattr(stream.fileno())
            )
        if len(data) > MAX_BYTES:
            message = f"Oversized timing file: {name}"
            raise RuntimeError(message)
        return _File(data=data, info=info, attributes=attributes)
    finally:
        os.close(descriptor)


def _publish(directory: int, name: str, data: bytes, previous: _File | None) -> None:
    """Replace atomically in the pinned directory, preserving existing metadata."""
    temporary = ".gow-timing-" + os.urandom(16).hex()
    descriptor = os.open(
        path=temporary,
        flags=os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        mode=0o600,
        dir_fd=directory,
    )
    try:
        with os.fdopen(fd=descriptor, mode="wb", closefd=False) as stream:
            stream.write(data)
            stream.flush()
            if previous is not None:
                os.fchmod(descriptor, stat.S_IMODE(previous.info.st_mode))
                for key, value in previous.attributes:
                    os.setxattr(path=descriptor, attribute=key, value=value)
            os.fsync(descriptor)
        current = _read(directory, name)
        if (current is None) != (previous is None) or (
            current is not None
            and previous is not None
            and (
                current.data != previous.data
                or current.attributes != previous.attributes
                or (
                    current.info.st_dev,
                    current.info.st_ino,
                    current.info.st_mtime_ns,
                    current.info.st_ctime_ns,
                )
                != (
                    previous.info.st_dev,
                    previous.info.st_ino,
                    previous.info.st_mtime_ns,
                    previous.info.st_ctime_ns,
                )
            )
        ):
            message = f"Timing destination changed during startup: {name}"
            raise RuntimeError(message)
        if previous is None:
            os.link(
                src=temporary,
                dst=name,
                src_dir_fd=directory,
                dst_dir_fd=directory,
                follow_symlinks=False,
            )
        else:
            os.replace(
                src=temporary, dst=name, src_dir_fd=directory, dst_dir_fd=directory
            )
        os.fsync(directory)
    finally:
        os.close(descriptor)
        with suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=directory)


def _open_system(stack: ExitStack, home: Path) -> int:
    """Traverse real profile directories without granting root write authority."""
    if not home.is_absolute() or ".." in home.parts or home == Path("/"):
        message = "Timing requires an absolute initialized profile home"
        raise ValueError(message)
    descriptor = os.open("/", DIRECTORY_FLAGS)
    stack.callback(os.close, descriptor)
    for component in (*home.parts[1:], "userdata", "system"):
        descriptor = os.open(path=component, flags=DIRECTORY_FLAGS, dir_fd=descriptor)
        stack.callback(os.close, descriptor)
    info = os.fstat(descriptor)
    if (info.st_uid, info.st_gid) != (os.geteuid(), os.getegid()):
        message = "Timing userdata must belong to the actual application identity"
        raise RuntimeError(message)
    return descriptor


@dataclass(frozen=True)
class _Ownership:
    owned: bool
    line: bytes
    refresh: int


def _ownership(marker: _File | None) -> _Ownership | None:
    if marker is None:
        return None
    raw: object = json.loads(marker.data)
    if not isinstance(raw, dict):
        message = "Timing ownership must be an object"
        raise TypeError(message)
    owned: object = raw.get("owned")
    line: object = raw.get("line")
    refresh: object = raw.get("refresh")
    if (
        raw.get("schema") != 1
        or type(owned) is not bool
        or raw.get("pending") is not False
        or not isinstance(line, str)
        or not line.isascii()
        or type(refresh) is not int
        or refresh <= 0
        or (
            owned
            and line
            not in (
                f"global.retroarch.video_refresh_rate={refresh}\n",
                f"global.retroarch.video_refresh_rate={refresh}\r\n",
            )
        )
        or (not owned and line != "")
    ):
        message = "Invalid or interrupted timing ownership; refusing automatic repair"
        raise RuntimeError(message)
    return _Ownership(owned=owned, line=line.encode("ascii"), refresh=refresh)


class _CaseSensitiveConfig(configparser.ConfigParser):
    """Retain stock key spelling without assigning to a typed library method."""

    def optionxform(self, optionstr: str) -> str:
        """Leave section option names case-sensitive, like the stock parser."""
        return optionstr


def _explicit_scoped_rates(data: bytes) -> set[bytes]:
    """Read explicit standard stock scopes, not a second selected-game resolver.

    Stock uses case-sensitive, noninterpolating ConfigParser with a Latin-1
    unnamed section and last-assignment wins. Prefix that section explicitly
    for the shared source's Python3.12 boundary, which lacks unnamed sections.
    Other sections and nonstandard scope spelling supply no attribution.
    """
    text = data.decode("latin1")
    section = "gow-timing-unnamed"
    while f"[{section}]" in text:
        section += "-"
    parser = _CaseSensitiveConfig(interpolation=None, strict=False)
    try:
        parser.read_string(f"[{section}]\n" + text)
    except configparser.Error as error:
        message = "Unsupported timing policy syntax; preserving configuration"
        raise RuntimeError(message) from error
    rates: set[bytes] = set()
    for key, value in parser.items(section, raw=True):
        scope = re.fullmatch(
            r'([A-Za-z0-9_-]+)(?:\.folder\["[^"\r\n]+"\]|\["[^"\r\n]+"\])?'
            r"\.retroarch\.video_refresh_rate",
            key,
        )
        if (
            scope is not None
            and scope[1] != "global"
            and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value)
            and Decimal(value) > 0
        ):
            rates.add(value.encode("ascii"))
    return rates


def _stock_scoped_generation(
    *, directory: int, generated: _File, policy: bytes, rate: bytes
) -> bool:
    """Require explicit current policy and stock's unchanged full generated copy.

    Libretro.configure writes this copy after applying resolved retroarch keys.
    This is value-based attribution, not proof of last-game identity or intent.
    Matching edits to both files and existing policy are indistinguishable.
    """
    if rate not in _explicit_scoped_rates(policy):
        return False
    with ExitStack() as stack:
        current = directory
        for component in ("config", "remaps", "common"):
            try:
                current = os.open(path=component, flags=DIRECTORY_FLAGS, dir_fd=current)
            except FileNotFoundError:
                return False
            stack.callback(os.close, current)
        copy = _read(current, "common.rmp")
        return copy is not None and copy.data == generated.data


def _check_generated(
    directory: int, owned_refresh: int | None, policy: bytes
) -> tuple[str, ...]:
    """Preserve direct edits while admitting stock-generated explicit user timing."""
    with ExitStack() as stack:
        current = directory
        for component in ("configs", "retroarch"):
            try:
                current = os.open(path=component, flags=DIRECTORY_FLAGS, dir_fd=current)
            except FileNotFoundError:
                return ()
            stack.callback(os.close, current)
        generated = _read(current, "retroarchcustom.cfg")
        if generated is None:
            return ()
        assignments: list[bytes] = []
        for line in generated.data.splitlines():
            if line.startswith(b"#include "):
                message = "Unsupported generated timing include; preserving config"
                raise RuntimeError(message)
            match = re.match(
                rb'^\s*video_refresh_rate\s*=\s*(?:"([^"]*)"|([^\s#]+))',
                line,
            )
            if match is not None:
                assignments.append(match[1] if match[1] is not None else match[2])
        if assignments and (
            owned_refresh is None or assignments != [str(owned_refresh).encode("ascii")]
        ):
            if (
                owned_refresh is not None
                and len(assignments) == 1
                and _stock_scoped_generation(
                    directory=current,
                    generated=generated,
                    policy=policy,
                    rate=assignments[0],
                )
            ):
                return (
                    (
                        "Generated timing follows explicit user scope, "
                        "not producer default"
                    ),
                )
            message = "Conflicting or unmanaged generated timing; preserving config"
            raise RuntimeError(message)
    return ()


def supply_timing_default(*, home: Path, producer_refresh: int) -> TimingDefault:
    """Install an absent key or update its unchanged project-owned assignment.

    Existing keys are user policy, even when equal to producer Hz. A changed or
    deleted owned key relinquishes ownership. The journal refuses interrupted
    transactions instead of guessing which value was installed. Equal-byte user
    rewrites cannot be distinguished from unchanged values and are not claimed
    as detectable edits. The caller must select initialized selected-release userdata.

    Args:
        home: Actual app-owned selected profile home.
        producer_refresh: Actual validated producer nominal integer Hz.

    Returns:
        Installation, update, no-op or preserved-user disposition and problems.

    Raises:
        RuntimeError: For unsafe files, ambiguous keys or interrupted ownership.
        OSError: If safe traversal, metadata preservation or publication fails.
        ValueError: If producer Hz or the profile path is invalid.
    """
    if type(producer_refresh) is not int or producer_refresh <= 0:
        message = "Producer refresh must be a positive integer"
        raise ValueError(message)
    with ExitStack() as stack:
        directory = _open_system(stack, home)
        config = _read(directory, "batocera.conf")
        if config is None:
            message = "Timing requires initialized batocera.conf"
            raise RuntimeError(message)
        marker = _read(directory, MARKER)
        ownership = _ownership(marker)
        lines = config.data.splitlines(keepends=True)
        assignments = [
            (index, line)
            for index, line in enumerate(lines)
            if re.match(rb"^\s*" + re.escape(KEY) + rb"\s*[=:]", line)
        ]
        if len(assignments) > 1:
            message = "Ambiguous duplicate timing keys; preserving configuration"
            raise RuntimeError(message)
        line = assignments[0][1] if assignments else None
        owned = ownership is not None and ownership.owned
        expected = ownership.line if ownership is not None and owned else None
        if (
            (line is not None and not owned)
            or (ownership is not None and not owned)
            or (owned and line != expected)
        ):
            problems: tuple[str, ...] = (
                ()
                if line is not None
                and re.fullmatch(
                    rb"\s*"
                    + re.escape(KEY)
                    + rb"\s*=\s*"
                    + str(producer_refresh).encode()
                    + rb"\s*",
                    line,
                )
                else ("User timing differs from producer or uses an unsupported value",)
            )
            state = {
                "schema": 1,
                "owned": False,
                "pending": False,
                "line": "",
                "refresh": producer_refresh,
            }
            if ownership is None or ownership.owned:
                _publish(
                    directory=directory,
                    name=MARKER,
                    data=json.dumps(state, sort_keys=True).encode() + b"\n",
                    previous=marker,
                )
            return TimingDefault(
                disposition="preserved-user",
                producer_refresh=producer_refresh,
                problems=problems,
            )
        prior_refresh = ownership.refresh if ownership is not None else None
        problems = _check_generated(
            directory=directory, owned_refresh=prior_refresh, policy=config.data
        )
        if owned and ownership is not None and ownership.refresh == producer_refresh:
            return TimingDefault(
                disposition="unchanged",
                producer_refresh=producer_refresh,
                problems=problems,
            )
        newline = b"\r\n" if b"\r\n" in config.data else b"\n"
        installed = KEY + b"=" + str(producer_refresh).encode("ascii") + newline
        if assignments:
            lines[assignments[0][0]] = installed
            data = b"".join(lines)
        else:
            data = (
                config.data
                + (newline if config.data and not config.data.endswith(b"\n") else b"")
                + installed
            )
        state = {
            "schema": 1,
            "owned": True,
            "pending": True,
            "line": installed.decode("ascii"),
            "refresh": producer_refresh,
        }
        _publish(
            directory=directory,
            name=MARKER,
            data=json.dumps(state, sort_keys=True).encode() + b"\n",
            previous=marker,
        )
        _publish(directory=directory, name="batocera.conf", data=data, previous=config)
        state["pending"] = False
        _publish(
            directory=directory,
            name=MARKER,
            data=json.dumps(state, sort_keys=True).encode() + b"\n",
            previous=_read(directory, MARKER),
        )
        return TimingDefault(
            disposition="updated" if owned else "installed",
            producer_refresh=producer_refresh,
            problems=problems,
        )
