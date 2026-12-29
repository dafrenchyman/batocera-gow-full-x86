"""Bound integration-enabled source logs before starting their actual writer."""

import os
import shutil
import signal
import stat
from collections.abc import Mapping, Sequence
from itertools import islice
from pathlib import Path

from batocera_gow.runtime.input.process_pins import live, process_stat

from .identity import ProcessIdentity

MAX_SOURCE_DESCRIPTORS = 4096
_ORIGINAL_WRITERS = 2
_MOUNT_REQUIRED_FIELDS = 6
_FILE_IDENTITY_FIELDS = 2

SOURCE_LOG_ROOT = Path("/home/retro/.native-source-logs")
SOURCE_LOG_BYTES = 64 * 1024**2


def source_log_mount() -> dict[str, object]:
    """Require the real owned finite tmpfs, not a bounded copied log sample."""
    info = SOURCE_LOG_ROOT.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_gid != os.getgid()
        or info.st_mode & 0o077
    ):
        message = "Private source-log tmpfs ownership differs"
        raise RuntimeError(message)
    records = []
    with Path("/proc/self/mountinfo").open(encoding="utf-8") as stream:
        for line in stream:
            fields = line.split()
            if len(fields) > _MOUNT_REQUIRED_FIELDS and fields[4] == str(
                SOURCE_LOG_ROOT
            ):
                records.append(fields)
    if len(records) != 1:
        message = "Source-log containment mount is absent or ambiguous"
        raise RuntimeError(message)
    fields = records[0]
    separator = fields.index("-")
    if fields[separator + 1] != "tmpfs" or "rw" not in fields[5].split(","):
        message = "Source-log containment requires writable bounded tmpfs"
        raise RuntimeError(message)
    capacity = os.statvfs(SOURCE_LOG_ROOT)
    total = capacity.f_blocks * capacity.f_frsize
    available = capacity.f_bavail * capacity.f_frsize
    if not 0 < total <= SOURCE_LOG_BYTES:
        message = "Source-log tmpfs exceeds its admitted capacity"
        raise RuntimeError(message)
    if available <= 0 or capacity.f_favail <= 0:
        message = "Source-log tmpfs capacity is exhausted"
        raise RuntimeError(message)
    return {
        "mount_id": fields[0],
        "filesystem": "tmpfs",
        "capacity_bytes": total,
        "available_bytes": available,
        "uid": info.st_uid,
        "gid": info.st_gid,
    }


def contain_duckstation_logs(directory: Path) -> dict[str, object]:
    """Move only this disposable case's generated settings beside bounded logs.

    DuckStation writes and rotates beside its settings. Preserve those settings
    in the case's tmpfs before replacing the disposable directory with its exact
    link. Protected stock and production state are never accepted here.
    """
    if os.environ.get("GOW_NATIVE_RESULTS") != "/home/retro/.native-evidence":
        message = "Source-log containment is integration-only"
        raise RuntimeError(message)
    if directory != Path("/userdata/system/configs/duckstation"):
        message = "Unexpected source-log writer directory"
        raise RuntimeError(message)
    if directory.resolve(strict=False) != Path(
        "/home/retro/userdata/system/configs/duckstation"
    ):
        message = "Disposable DuckStation settings escaped the owned home"
        raise RuntimeError(message)
    mount = source_log_mount()
    destination = SOURCE_LOG_ROOT / "duckstation"
    if destination.exists() or destination.is_symlink():
        message = "Source-log destination already exists"
        raise RuntimeError(message)
    if directory.exists() or directory.is_symlink():
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            message = "Unsafe disposable DuckStation settings directory"
            raise RuntimeError(message)
        for path in directory.rglob("*"):
            metadata = path.lstat()
            if (
                not (stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode))
                or metadata.st_uid != os.getuid()
                or (stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1)
            ):
                message = "Unsafe disposable DuckStation source-log input"
                raise RuntimeError(message)
        shutil.copytree(directory, destination)
        shutil.rmtree(directory)
    else:
        destination.mkdir(mode=0o700)
        directory.parent.mkdir(parents=True, exist_ok=True)
    directory.symlink_to(destination, target_is_directory=True)
    return validate_duckstation_logs(directory, expected_mount=mount)


def validate_duckstation_logs(
    directory: Path, *, expected_mount: dict[str, object]
) -> dict[str, object]:
    """Recheck the actual writer and rotation directory before launch and exit."""
    mount = source_log_mount()
    destination = SOURCE_LOG_ROOT / "duckstation"
    if (
        mount["mount_id"] != expected_mount["mount_id"]
        or not directory.is_symlink()
        or directory.resolve(strict=True) != destination
        or destination.is_symlink()
        or destination.stat().st_dev != SOURCE_LOG_ROOT.stat().st_dev
    ):
        message = "Source-log writer escaped its bounded mount"
        raise RuntimeError(message)
    device = destination.stat().st_dev
    for path in destination.rglob("*"):
        metadata = path.lstat()
        if (
            metadata.st_dev != device
            or metadata.st_uid != os.getuid()
            or not (stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode))
            or (stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1)
        ):
            message = "Source-log writer contains an escaping path"
            raise RuntimeError(message)
    return {
        **mount,
        "writer_directory": str(directory),
        "resolved_directory": str(destination),
        "rotated_logs": "same-filesystem",
    }


def _rotation_inodes(
    before: os.stat_result, directory: Path | None
) -> set[tuple[int, int]]:
    """Admit regular source and rotation files on the original bounded filesystem."""
    inodes = {(before.st_dev, before.st_ino)}
    if directory is not None:
        for path in directory.rglob("*"):
            metadata = path.lstat()
            if metadata.st_dev != before.st_dev or not (
                stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode)
            ):
                message = "Source-log rotation path escaped containment"
                raise RuntimeError(message)
            if stat.S_ISREG(metadata.st_mode):
                inodes.add((metadata.st_dev, metadata.st_ino))
    return inodes


def _writer_descriptors(
    identity: ProcessIdentity,
    *,
    inodes: set[tuple[int, int]],
    device: int,
    include_rotations: bool,
) -> list[dict[str, int]]:
    """Sample writable descriptors without treating a missing FD as actor exit."""
    entries = list(
        islice(Path(f"/proc/{identity.pid}/fd").iterdir(), MAX_SOURCE_DESCRIPTORS + 1)
    )
    if len(entries) > MAX_SOURCE_DESCRIPTORS:
        message = "Source-log descriptor coverage exceeds its bound"
        raise RuntimeError(message)
    holders: list[dict[str, int]] = []
    for item in entries:
        try:
            other = item.stat()
            if (other.st_dev, other.st_ino) not in inodes and not (
                include_rotations
                and other.st_dev == device
                and stat.S_ISREG(other.st_mode)
            ):
                continue
            with Path(f"/proc/{identity.pid}/fdinfo/{item.name}").open(
                encoding="ascii"
            ) as stream:
                fields = stream.read(4097).splitlines()
            flags = next(
                (row.split()[1] for row in fields if row.startswith("flags:")),
                None,
            )
        except (FileNotFoundError, ProcessLookupError):
            continue
        if flags is None:
            message = "Source-log writer descriptor flags unavailable"
            raise RuntimeError(message)
        if int(flags, 8) & os.O_ACCMODE != os.O_RDONLY:
            holders.append({"pid": identity.pid, "fd": int(item.name)})
    return holders


def source_log_exit_admitted(
    proof: Mapping[str, object],
    *,
    mapper_exit: object = None,
    emulator_pid: object = None,
) -> bool:
    """Keep raw wait status; admit only the identified 43.1 stock exception."""
    if proof.get("status") == "natural":
        return True
    if (
        proof.get("status") != "abnormal-descendant"
        or proof.get("kernel_empty") is not True
        or proof.get("report_eof") is not True
        or not isinstance(mapper_exit, dict)
        or mapper_exit.get("report_eof") is not True
        or mapper_exit.get("latest_status") != "abnormal-descendant"
        or mapper_exit.get("malformed") is not False
        or mapper_exit.get("abnormal_reaps_limited") is not False
    ):
        return False
    mapper = mapper_exit.get("legacy_mapper_before_chord")
    reaps = mapper_exit.get("abnormal_reaps")
    launcher, supervisor = proof.get("launcher"), proof.get("supervisor")
    if (
        not isinstance(mapper, dict)
        or mapper.get("status") != "observed"
        or not isinstance(reaps, list)
        or len(reaps) != 1
        or not isinstance(reaps[0], dict)
        or not isinstance(launcher, dict)
        or not isinstance(supervisor, dict)
        or type(supervisor.get("code")) is not int
        or supervisor["code"] != 0
    ):
        return False
    reap = reaps[0]
    pid, start = mapper.get("pid"), mapper.get("start")
    chord_ns, reap_ns = mapper_exit.get("chord_started_ns"), reap.get("observed_ns")
    completed = proof.get("observed_monotonic")
    return (
        type(pid) is int
        and pid > 0
        and pid not in (emulator_pid, launcher.get("pid"), supervisor.get("pid"))
        and type(start) is int
        and start > 0
        and type(reap.get("pid")) is int
        and reap["pid"] == pid
        and type(reap.get("start")) is int
        and reap["start"] == start
        and type(reap.get("code")) is int
        and reap["code"] == -signal.SIGKILL
        and reap.get("phase") in ("before-exit-report", "after-exit-report")
        and type(chord_ns) is int
        and type(reap_ns) is int
        and 0 < chord_ns <= reap_ns
        and type(completed) is float
        and reap_ns / 1_000_000_000 <= completed
        and _valid_mapper_file(mapper.get("script"))
        and _valid_mapper_file(mapper.get("executable"))
    )


def _valid_mapper_file(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == _FILE_IDENTITY_FIELDS
        and type(value[0]) is int
        and value[0] >= 0
        and type(value[1]) is int
        and value[1] > 0
    )


class _SourceLogSample:
    """Keep original file bytes and partial writer-settlement observations together."""

    def __init__(self, descriptor: int) -> None:
        self.descriptor = descriptor
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            message = "Pinned source log is not a regular file"
            raise RuntimeError(message)
        self.before = before
        self.limit = 1024 * 1024
        limit = self.limit
        payload = os.pread(descriptor, limit + 1, 0)
        self.payload = payload
        self.state: dict[str, object] = {
            "status": "failed",
            "writer_settled": False,
            "writers": [],
            "read_eof": False,
            "stream_kind": "regular-file",
            "device": before.st_dev,
            "inode": before.st_ino,
            "source_bytes": before.st_size,
            "truncated": len(payload) > limit,
            "holder_scope": "original-pidfds-and-owned-adoption-boundary",
            "coverage": "unavailable",
        }

    def settle(
        self,
        *,
        writers: Sequence[tuple[ProcessIdentity, int]],
        supervisor: Mapping[str, object],
        directory: Path | None,
        mapper_exit: object,
    ) -> None:
        """Require the original writer pins and a terminal kernel wait report."""
        before, payload, state = self.before, self.payload, self.state
        descriptor, limit = self.descriptor, self.limit
        if len(writers) != _ORIGINAL_WRITERS or writers[0][0] == writers[1][0]:
            message = "Distinct original source-log writer pins missing"
            raise RuntimeError(message)
        inodes = _rotation_inodes(before, directory)
        state["writer_files_observed"] = len(inodes)
        state["supervision"] = dict(supervisor)
        holders: list[dict[str, int]] = []
        ended = True
        for identity, pidfd in writers:
            if not live(pidfd):
                continue
            ended = False
            if process_stat(identity.pid)[1] != identity.start or not live(pidfd):
                message = "Original source-log writer identity changed"
                raise RuntimeError(message)
            holders.extend(
                _writer_descriptors(
                    identity,
                    inodes=inodes,
                    device=before.st_dev,
                    include_rotations=directory is not None,
                )
            )
            if not live(pidfd) or process_stat(identity.pid)[1] != identity.start:
                message = "Source-log writer changed during descriptor acquisition"
                raise RuntimeError(message)
        state["writers"] = holders
        after = os.fstat(descriptor)
        unchanged = (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) == (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        )
        settled = ended and (
            source_log_exit_admitted(
                supervisor, mapper_exit=mapper_exit, emulator_pid=writers[0][0].pid
            )
            and supervisor.get("kernel_empty") is True
            and supervisor.get("report_eof") is True
            and supervisor.get("launcher")
            == {"pid": writers[1][0].pid, "start": writers[1][0].start, "code": 0}
        )
        read_eof = unchanged and len(payload) == after.st_size and len(payload) <= limit
        state.update(
            status="passed" if settled and read_eof else "failed",
            writer_settled=settled,
            read_eof=settled and read_eof,
            changed=not unchanged,
            coverage="observed",
        )


def settled_source_log(
    descriptor: int,
    *,
    writers: Sequence[tuple[ProcessIdentity, int]],
    supervisor: Mapping[str, object],
    directory: Path | None = None,
    mapper_exit: object = None,
) -> tuple[bytes, dict[str, object]]:
    """Retain a bounded original sample and require owned lifecycle settlement.

    Original writer pidfds must have ended, and the isolated supervisor must
    have observed ECHILD before teardown. An ordinary read at EOF is insufficient.
    Failed acquisition retains bounded bytes and typed original failure facts.
    """
    sample = _SourceLogSample(descriptor)
    try:
        sample.settle(
            writers=writers,
            supervisor=supervisor,
            directory=directory,
            mapper_exit=mapper_exit,
        )
    except (OSError, RuntimeError, ValueError) as error:
        sample.state["acquisition_error"] = {
            "class": type(error).__name__,
            "errno": error.errno if isinstance(error, OSError) else None,
            "message": str(error)[:8192],
            "filename": str(error.filename)[:4096]
            if isinstance(error, OSError) and error.filename is not None
            else None,
        }
    return sample.payload[: sample.limit], sample.state
