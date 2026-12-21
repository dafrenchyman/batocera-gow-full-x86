"""Actual selected-Wine readiness controls, separate from Canary game acceptance."""

import base64
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path

from .media_catalog import object_record
from .resources import RUNTIME_ROOT, publish_json
from .selection import ImageSelection
from .stock_contract import StockContract
from .system_state import initialize
from .system_support import SystemSetup, failure
from .xenia_wrapper import ReadinessError, WinebusReadiness

ROOT = Path("/userdata/system/.system-winebus")
SERVICE = r"HKLM\System\CurrentControlSet\Services\winebus"
DEVICE = r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS"
CLASS = r"HKLM\System\CurrentControlSet\Control\Class"
GUID = "{4D36E97D-E325-11CE-BFC1-08002BE10318}"
PENDING = ".gow-winebus-initializing"
DRIVER = "drive_c/windows/system32/drivers/winebus.sys"
FILES = ("system.reg", "user.reg", "userdef.reg", DRIVER, ".update-timestamp", PENDING)
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 8 * 1024 * 1024
MAX_COMMAND_EVENTS = 32
COMMAND_SECONDS = 60
MAX_STREAM_BYTES = 65536
VALUE_FIELDS = 2
CLI_FIELDS = 2
STRUCTURAL = (
    "empty-prefix",
    "partial-prefix",
    "missing-system-registry",
    "missing-user-registry",
    "missing-default-registry",
    "missing-driver",
    "pending-initialization",
)
UPDATE = (
    "missing-timestamp",
    "stale-timestamp",
    "malformed-timestamp",
    "oversized-timestamp",
)
LIVE = (
    "disabled-service",
    "wrong-service-type",
    "wrong-service-image",
    "wrong-root-service",
    "wrong-root-class",
    "missing-root-driver",
    "wrong-root-driver",
    "wrong-class-inf",
)
LIFECYCLE = (
    "fresh",
    "warm",
    "independent-cold-boundary",
    "cold",
    "current-lf",
    "current-crlf",
)
LEAVES = {
    "system/winebus-lifecycle": LIFECYCLE,
    "system/winebus/refusal/incomplete-prefix": (
        "healthy-settled-baseline",
        *STRUCTURAL,
    ),
    "system/winebus/refusal/update-state": ("healthy-settled-baseline", *UPDATE),
    "system/winebus/refusal/live-service": ("healthy-settled-baseline", *LIVE),
}


def _private_event(raw: dict[str, object]) -> dict[str, object]:
    value = dict(raw)
    error = value.pop("original_error", None)
    if isinstance(error, BaseException):
        value["original_failure"] = failure(error)
    for channel in ("stdout", "stderr"):
        if channel in value:
            stream = dict(object_record(value[channel]))
            payload = stream.pop("bytes", None)
            if not isinstance(payload, bytes):
                message = "Original Wine command bytes missing"
                raise RuntimeError(message)
            stream["bytes_base64"] = base64.b64encode(payload).decode("ascii")
            value[channel] = stream
    return value


class ObservedReadiness(WinebusReadiness):
    """Observe production stages and live results without replacing their behavior."""

    def __init__(
        self,
        *,
        prefix: Path,
        wine: Path,
        environment: Mapping[str, str],
        observer: Callable[[dict[str, object]], None],
        command_timeout: float,
    ) -> None:
        """Borrow observation sinks while retaining every production guard decision."""
        self.stages: list[str] = []
        self.queries: dict[str, dict[str, tuple[str, str]]] = {}
        super().__init__(
            prefix=prefix,
            wine64=wine,
            environment=environment,
            command_timeout=command_timeout,
            command_observer=observer,
        )

    def _enter(self, stage: str) -> None:
        self.stages.append(stage)
        super()._enter(stage)

    def _query(self, key: str) -> dict[str, tuple[str, str]]:
        values = super()._query(key)
        self.queries[key] = values
        return values


def validate_commands(commands: object) -> None:
    """Require actual settled child exits and both original complete bounded streams."""
    if not isinstance(commands, list) or not commands:
        message = "Required Wine command evidence missing"
        raise ValueError(message)
    settled = [
        object_record(row)
        for row in commands
        if object_record(row).get("event") == "settled"
    ]
    if not settled or len(settled) * 2 != len(commands):
        message = "Wine command settlement evidence missing"
        raise ValueError(message)
    for command in settled:
        if (
            type(command.get("pid")) is not int
            or type(command.get("start")) is not int
            or command.get("exit") != 0
        ):
            message = "Wine command actual successful exit/identity missing"
            raise ValueError(message)
        for channel in ("stdout", "stderr"):
            stream = object_record(command.get(channel))
            payload = stream.get("bytes_base64")
            if (
                not isinstance(payload, str)
                or len(base64.b64decode(payload, validate=True)) > MAX_STREAM_BYTES
                or stream.get("eof") is not True
                or stream.get("read_failed") is not False
                or stream.get("truncated") is True
                or stream.get("overflow") is True
            ):
                message = "Wine command original stream evidence incomplete"
                raise ValueError(message)


def checked_readiness(  # noqa: PLR0913 - explicit guard inputs and private evidence ownership.
    *,
    prefix: Path,
    wine: Path,
    environment: Mapping[str, str],
    directory: Path,
    label: str,
    command_timeout: float = 60,
) -> str:
    """Run the unchanged guard and privately retain real command facts before teardown.

    The command timeout is the guard's existing per-command bound, not a new
    scenario deadline. The caller still owns its preparation/render budget.
    Refusal and diagnostic errors propagate; no nonzero status is a passed control.
    """
    if re.fullmatch(r"[a-z][a-z0-9-]{0,63}", label) is None:
        message = "Unsafe Wine evidence label"
        raise ValueError(message)
    commands: list[dict[str, object]] = []

    def observe(raw: dict[str, object]) -> None:
        if len(commands) >= MAX_COMMAND_EVENTS:
            message = "Wine command evidence event bound exceeded"
            raise RuntimeError(message)
        value = _private_event(raw)
        value["pending"] = os.path.lexists(prefix / PENDING)
        # Exclusive records survive even when a later command or cleanup fails.
        publish_json(
            directory / f"winebus-{label}-{len(commands):02d}-private.json", value
        )
        commands.append(value)

    guard = ObservedReadiness(
        prefix=prefix,
        wine=wine,
        environment=environment,
        observer=observe,
        command_timeout=command_timeout,
    )
    receipt: dict[str, object] = {
        "schema": 1,
        "wine": str(wine),
        "prefix": str(prefix),
        "commands": commands,
    }
    try:
        result = guard.ensure_ready()
        receipt["result"] = result
        validate_commands(commands)
    except (
        ReadinessError,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        receipt["original_failure"] = failure(error)
        raise
    else:
        return result
    finally:
        receipt.update(
            stages=guard.stages,
            queries=guard.queries,
            pending_after=os.path.lexists(prefix / PENDING),
        )
        publish_json(directory / f"winebus-{label}-private.json", receipt)


def _identity(prefix: Path) -> list[int]:
    info = prefix.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        message = "Wine fixture prefix lost app ownership or directory identity"
        raise RuntimeError(message)
    return [
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        stat.S_IMODE(info.st_mode),
    ]


def _snapshot(prefix: Path) -> dict[str, tuple[dict[str, object], bytes | None]]:
    result: dict[str, tuple[dict[str, object], bytes | None]] = {}
    for relative in FILES:
        path = prefix / relative
        try:
            info = path.lstat()
        except FileNotFoundError:
            result[relative] = ({"kind": "absent"}, None)
            continue
        metadata: dict[str, object] = {
            "kind": "file",
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
            "mtime_ns": info.st_mtime_ns,
            "size": info.st_size,
        }
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            message = "Unsafe or oversized selected Wine comparison operand"
            raise RuntimeError(message)
        with path.open("rb") as stream:
            payload = stream.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            message = "Wine comparison operand grew beyond its bound"
            raise RuntimeError(message)
        result[relative] = (metadata, payload)
    return result


def _unchanged(
    prefix: Path, before: dict[str, tuple[dict[str, object], bytes | None]]
) -> dict[str, object]:
    after = _snapshot(prefix)
    if before != after:
        changed = {
            name: {
                "before": before[name][0],
                "after": after[name][0],
                "before_sample_base64": base64.b64encode(
                    (before[name][1] or b"")[:1024]
                ).decode("ascii"),
                "after_sample_base64": base64.b64encode(
                    (after[name][1] or b"")[:1024]
                ).decode("ascii"),
            }
            for name in before
            if before[name] != after[name]
        }
        error = RuntimeError("Wine guard changed protected structural/update operands")
        error.add_note(json.dumps(changed)[:8192])
        raise error
    return {
        "equal": True,
        "bytes_equal": True,
        "before": {key: row[0] for key, row in before.items()},
        "after": {key: row[0] for key, row in after.items()},
    }


def _wine_environment(
    wine: Path, prefix: Path, environment: Mapping[str, str]
) -> dict[str, str]:
    return {
        **environment,
        "WINEPREFIX": str(prefix),
        "WINEARCH": "win64",
        "LD_LIBRARY_PATH": ":".join(
            ("/usr/lib", "/lib32", str(wine.parent.parent / "lib/wine"))
        ),
    }


def _run_wine(
    setup: SystemSetup,
    *,
    prefix: Path,
    wine: Path,
    arguments: Sequence[str],
    server: bool = False,
) -> dict[str, object]:
    wineserver = wine.with_name("wineserver")
    executable = wineserver if server else wine
    # A live registry client can leave an inherited writer open after exit.
    # Wait on its private prefix before judging those original pipes, not as cleanup.
    result = setup.command(
        argv=[str(executable), *arguments],
        app=True,
        environment=_wine_environment(
            wine=wine, prefix=prefix, environment=setup.environment
        ),
        timeout=COMMAND_SECONDS,
        natural_wait_argv=None if server else (str(wineserver), "-w"),
    )
    if result.returncode:
        raise subprocess.CalledProcessError(
            result.returncode, result.args, output=result.stdout, stderr=result.stderr
        )
    return {
        "argv": [str(executable), *arguments],
        "exit": result.returncode,
        "stdout_base64": base64.b64encode(result.stdout).decode("ascii"),
        "stderr_base64": base64.b64encode(result.stderr).decode("ascii"),
    }


def settle_wine(setup: SystemSetup, prefix: Path) -> dict[str, object]:
    """Wait this case's actual server and independently reap all namespace children."""
    if os.getpid() != 1:
        message = "Independent Wine settlement requires the owned container PID1"
        raise RuntimeError(message)
    started = time.monotonic()
    wine = Path(StockContract(setup.selection).wine)
    result = _run_wine(setup, prefix=prefix, wine=wine, arguments=("-w",), server=True)
    reaped: list[dict[str, int]] = []
    while True:
        try:
            child, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return {
                "flush": result,
                "empty": True,
                "reaped": reaped,
                "method": "owned-container-pid1-waitpid-ECHILD",
                "started_monotonic": started,
            }
        if child:
            reaped.append({"pid": child, "wait_status": status})
            continue
        remaining = COMMAND_SECONDS - (time.monotonic() - started)
        if remaining <= 0:
            message = "Owned Wine actors did not naturally settle within command budget"
            raise RuntimeError(message)
        time.sleep(min(0.05, remaining))


def _load(path: Path) -> dict[str, object]:
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_mode & 0o077
        or info.st_size > MAX_RECEIPT_BYTES
    ):
        message = "Unsafe or oversized private Wine receipt"
        raise RuntimeError(message)
    return object_record(json.loads(path.read_bytes()))


def _child(setup: SystemSetup, action: str) -> dict[str, object]:
    receipt = ROOT / (action + ".json")
    result = setup.command(
        ["/usr/bin/python3", "-m", "batocera_gow.runtime.system_winebus", action],
        app=True,
    )
    value = _load(receipt)
    if result.returncode or value.get("status") != "passed":
        aggregate = (
            ROOT
            / (action + "-evidence")
            / ("winebus-" + action.removeprefix("validate-") + "-private.json")
        )
        retained: dict[str, object] = {"action": action, "child": value}
        setup.observed["winebus_failed_action"] = retained
        if aggregate.exists():
            retained["readiness"] = _load(aggregate)
        error = RuntimeError("Installed Wine action failed: " + action)
        error.add_note(json.dumps(value)[:8192])
        raise error
    return value


def _baseline_copy(name: str) -> Path:
    prefix = ROOT / name
    if name == "empty-prefix":
        prefix.mkdir(mode=0o700)
    elif name == "partial-prefix":
        prefix.mkdir(mode=0o700)
        shutil.copy2(ROOT / "baseline/system.reg", prefix / "system.reg")
    else:
        shutil.copytree(ROOT / "baseline", prefix, symlinks=True)
    return prefix


def _damage(prefix: Path, name: str, epoch: int) -> None:
    missing = {
        "missing-system-registry": "system.reg",
        "missing-user-registry": "user.reg",
        "missing-default-registry": "userdef.reg",
        "missing-driver": DRIVER,
        "missing-timestamp": ".update-timestamp",
    }
    if name in missing:
        (prefix / missing[name]).unlink()
    elif name == "pending-initialization":
        (prefix / PENDING).write_bytes(b"interrupted controlled initialization\n")
    elif name in UPDATE:
        marker = {
            "stale-timestamp": str(epoch + 1).encode() + b"\n",
            "malformed-timestamp": b"invalid\n",
            "oversized-timestamp": b"9" * 100,
        }[name]
        (prefix / ".update-timestamp").write_bytes(marker)


def _expected(name: str) -> tuple[str, str]:  # noqa: PLR0911 - fixed discriminating production refusal boundaries.
    if name == "pending-initialization":
        return (
            "prefix",
            (
                "Xbox360 prefix has an unfinished first-use setup; "
                "operator inspection is required and no repair was attempted"
            ),
        )
    if name in STRUCTURAL:
        return (
            "files",
            "Xbox360 prefix registry or Winebus driver is missing or unreadable",
        )
    if name == "missing-timestamp":
        return (
            "update",
            "Cannot establish Wine update compatibility; no query or repair attempted",
        )
    if name in UPDATE:
        return (
            "update",
            (
                "Xbox360 prefix has missing or incompatible Wine update state; "
                "operator-managed setup is required, not automatic repair"
            ),
        )
    if name == "disabled-service":
        return "root", "Winebus service is disabled or has an invalid startup policy"
    if name in ("missing-root-driver", "wrong-root-driver"):
        return (
            "root",
            "Winebus root device is not associated with the System class driver",
        )
    if name == "wrong-class-inf":
        return (
            "registration",
            "Winebus root device has no matching installed driver association",
        )
    return "root", "Winebus live service or root-device registration is incomplete"


def _app_action(  # noqa: C901, PLR0912, PLR0915 - finite independent controls share the same no-repair comparison boundary.
    name: str, selection: ImageSelection
) -> dict[str, object]:
    action = name
    validating = name.startswith("validate-")
    name = name.removeprefix("validate-")
    wine = Path(StockContract(selection).wine)
    epoch = (
        wine.parent.parent / "share/wine/wine.inf"
    ).stat().st_mtime_ns // 1_000_000_000
    directory = ROOT / (action + "-evidence")
    directory.mkdir(mode=0o700)
    if name in ("baseline", "fresh"):
        prefix = ROOT / ("baseline" if name == "baseline" else "lifecycle")
    elif name in ("warm", "cold", "current-lf", "current-crlf"):
        prefix = ROOT / "lifecycle"
    elif validating and name in LIVE:
        prefix = ROOT / name
    elif name in (*STRUCTURAL, *UPDATE):
        prefix = _baseline_copy(name)
        _damage(prefix, name, epoch)
    else:
        message = "Unknown installed Wine action"
        raise ValueError(message)
    if name in ("current-lf", "current-crlf"):
        ending = b"\n" if name == "current-lf" else b"\r\n"
        (prefix / ".update-timestamp").write_bytes(str(epoch).encode() + ending)
    before_identity = _identity(prefix) if prefix.exists() else None
    before = _snapshot(prefix) if name in (*STRUCTURAL, *UPDATE) else None
    result: dict[str, object] = {
        "status": "passed",
        "epoch": epoch,
        "wine": str(wine),
        "prefix": str(prefix),
    }
    timestamp = prefix / ".update-timestamp"
    stamp_before = timestamp.read_bytes() if timestamp.exists() else None
    try:
        ready = checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=os.environ,
            directory=directory,
            label=name,
        )
    except ReadinessError as error:
        if name not in (*STRUCTURAL, *UPDATE, *LIVE):
            raise
        receipt = _load(directory / f"winebus-{name}-private.json")
        stage, message = _expected(name)
        stages = receipt.get("stages")
        if (
            str(error) != message
            or not isinstance(stages, list)
            or stages[-1:] != [stage]
        ):
            raise
        result.update(refusal={"stage": stage, **failure(error)}, readiness=receipt)
    else:
        if name in (*STRUCTURAL, *UPDATE, *LIVE):
            message = "Damaged actual Wine prefix unexpectedly passed readiness"
            raise RuntimeError(message)
        expected = "initialized" if name in ("baseline", "fresh") else "ready"
        if ready != expected:
            message = "Wine initialization/reuse disposition differs"
            raise RuntimeError(message)
        result["readiness"] = _load(directory / f"winebus-{name}-private.json")
    after_identity = _identity(prefix)
    if before_identity is not None and before_identity != after_identity:
        message = "Wine guard replaced or relabeled its prefix"
        raise RuntimeError(message)
    result["prefix_identity"] = after_identity
    result["timestamp_before_base64"] = (
        base64.b64encode(stamp_before).decode("ascii")
        if stamp_before is not None
        else None
    )
    result["timestamp_after_base64"] = (
        base64.b64encode(timestamp.read_bytes()).decode("ascii")
        if timestamp.exists()
        else None
    )
    if before is not None:
        result["protected"] = _unchanged(prefix, before)
        if object_record(result["readiness"]).get("commands") != []:
            message = "Structural/update refusal launched a Wine query actor"
            raise RuntimeError(message)
    return result


def _query_values(
    setup: SystemSetup, prefix: Path, key: str
) -> dict[str, tuple[str, str]]:
    wine = Path(StockContract(setup.selection).wine)
    observed = _run_wine(
        setup, prefix=prefix, wine=wine, arguments=("reg.exe", "query", key)
    )
    payload = base64.b64decode(str(observed["stdout_base64"])).decode(
        "utf-8", errors="replace"
    )
    values: dict[str, tuple[str, str]] = {}
    for line in payload.splitlines():
        match = re.fullmatch(r"\s+(\S+)\s+(REG_[A-Z_]+)\s+(.*?)\s*", line)
        if match is not None:
            field, kind, data = match.groups()
            if field.casefold() in values:
                message = "Ambiguous actual mutation-query registry value"
                raise RuntimeError(message)
            values[field.casefold()] = (kind, data)
    return values


def _live_control(setup: SystemSetup, name: str) -> dict[str, object]:
    # Copy only a naturally settled healthy source; never reuse damaged predecessors.
    source = ROOT / "baseline"
    prefix = ROOT / name
    shutil.copytree(source, prefix, symlinks=True)
    for root, directories, files in os.walk(prefix, followlinks=False):
        for entry in (*directories, *files):
            os.chown(Path(root) / entry, setup.uid, setup.gid, follow_symlinks=False)
    os.chown(prefix, setup.uid, setup.gid)
    wine = Path(StockContract(setup.selection).wine)
    root_values = _query_values(setup, prefix, DEVICE)
    driver = root_values.get("driver")
    if (
        driver is None
        or re.fullmatch(re.escape(GUID) + r"\\[0-9]{4}", driver[1], re.IGNORECASE)
        is None
    ):
        message = "Healthy actual root driver association unavailable"
        raise RuntimeError(message)
    changes = {
        "disabled-service": (SERVICE, "Start", "REG_DWORD", "4"),
        "wrong-service-type": (SERVICE, "Type", "REG_DWORD", "16"),
        "wrong-service-image": (
            SERVICE,
            "ImagePath",
            "REG_EXPAND_SZ",
            r"C:\windows\system32\drivers\unrelated.sys",
        ),
        "wrong-root-service": (DEVICE, "Service", "REG_SZ", "unrelated"),
        "wrong-root-class": (
            DEVICE,
            "ClassGUID",
            "REG_SZ",
            "{00000000-0000-0000-0000-000000000000}",
        ),
        "missing-root-driver": (DEVICE, "Driver", "REG_SZ", ""),
        "wrong-root-driver": (DEVICE, "Driver", "REG_SZ", "unrelated"),
        "wrong-class-inf": (
            CLASS + "\\" + driver[1],
            "InfPath",
            "REG_SZ",
            "unrelated.inf",
        ),
    }
    key, field, kind, data = changes[name]
    arguments = (
        ("reg.exe", "delete", key, "/v", field, "/f")
        if name == "missing-root-driver"
        else ("reg.exe", "add", key, "/v", field, "/t", kind, "/d", data, "/f")
    )
    mutation = _run_wine(setup, prefix=prefix, wine=wine, arguments=arguments)
    before = _query_values(setup, prefix, key)
    damaged = before.get(field.casefold())
    expected = (
        None
        if name == "missing-root-driver"
        else (kind, hex(int(data)) if kind == "REG_DWORD" else data)
    )
    if damaged != expected:
        message = "Actual Wine mutation did not establish intended damaged policy"
        raise RuntimeError(message)
    settled = settle_wine(setup, prefix)
    # app action must use this already damaged prefix, never copy or repair it.
    action = "validate-" + name
    result = _child(setup, action)
    after = _query_values(setup, prefix, key)
    final_settlement = settle_wine(setup, prefix)
    if after.get(field.casefold()) != damaged:
        error = RuntimeError("Wine guard repaired deliberately damaged live policy")
        error.add_note(
            json.dumps(
                {
                    "key": key,
                    "field": field,
                    "before": damaged,
                    "after": after.get(field.casefold()),
                }
            )
        )
        raise error
    result.update(
        mutation=mutation,
        damaged_value=damaged,
        retained_value=after.get(field.casefold()),
        damage_settlement=settled,
        settlement=final_settlement,
        live_policy_preserved=True,
    )
    return result


def run_case(  # noqa: C901 - one compound lifecycle retains its shared prefix identity.
    identifier: str,
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
) -> None:
    """Supply all four real leaves to the common installed system dispatcher."""
    names = LEAVES[identifier]
    setup.evidence.run("winebus-home-prerequisite", lambda: initialize(setup))
    ROOT.mkdir(mode=0o700)
    os.chown(ROOT, setup.uid, setup.gid)
    if identifier == "system/winebus-lifecycle":
        identity: object = None
        for name in names:

            def action(name: str = name) -> dict[str, object]:
                nonlocal identity
                if name == "independent-cold-boundary":
                    return settle_wine(setup, ROOT / "lifecycle")
                observed = _child(setup, name)
                current = observed.get("prefix_identity")
                if identity is None:
                    identity = current
                elif identity != current:
                    message = "Compound Wine lifecycle changed prefix identity"
                    raise RuntimeError(message)
                if name in ("cold", "current-lf", "current-crlf"):
                    observed["settlement"] = settle_wine(setup, ROOT / "lifecycle")
                return observed

            step(name, action)
        return

    def baseline() -> dict[str, object]:
        observed = _child(setup, "baseline")
        observed["settlement"] = settle_wine(setup, ROOT / "baseline")
        return observed

    step("healthy-settled-baseline", baseline)
    for name in names[1:]:
        if name in LIVE:
            step(name, partial(_live_control, setup=setup, name=name))
        else:
            step(name, partial(_child, setup=setup, action=name))


def _folded_pair(value: object) -> tuple[str, str] | None:
    if (
        not isinstance(value, list)
        or len(value) != VALUE_FIELDS
        or not isinstance(value[0], str)
        or not isinstance(value[1], str)
    ):
        return None
    return value[0].casefold(), value[1].casefold()


def validate_observation(  # noqa: C901, PLR0912, PLR0915 - retained predicates must agree at their named boundaries.
    name: str, observed: dict[str, object]
) -> None:
    """Read-only admission of actual readiness/refusal and protected operands."""
    if name == "independent-cold-boundary":
        if (
            observed.get("empty") is not True
            or observed.get("method") != "owned-container-pid1-waitpid-ECHILD"
        ):
            message = "Independent empty/reaped Wine boundary missing"
            raise ValueError(message)
        return
    readiness = object_record(observed.get("readiness", observed))
    if name in (*STRUCTURAL, *UPDATE):
        refusal = object_record(observed.get("refusal"))
        stage, message = _expected(name)
        if (
            refusal.get("class") != "ReadinessError"
            or refusal.get("stage") != stage
            or refusal.get("message") != message
        ):
            message = "Named structural/update Wine refusal missing"
            raise ValueError(message)
        protected = object_record(observed.get("protected"))
        if (
            protected.get("equal") is not True
            or protected.get("bytes_equal") is not True
            or protected.get("before") != protected.get("after")
            or readiness.get("commands") != []
        ):
            message = "Wine no-query protected comparison missing"
            raise ValueError(message)
        return
    if name in LIVE:
        stage, message = _expected(name)
        refusal = object_record(observed.get("refusal"))
        if (
            refusal.get("class") != "ReadinessError"
            or refusal.get("stage") != stage
            or refusal.get("message") != message
            or observed.get("live_policy_preserved") is not True
            or observed.get("damaged_value") != observed.get("retained_value")
        ):
            message = "Actual damaged live Wine policy refusal missing"
            raise ValueError(message)
        validate_commands(readiness.get("commands"))
        return
    validate_commands(readiness.get("commands"))
    expected = (
        "initialized" if name in ("fresh", "healthy-settled-baseline") else "ready"
    )
    if (
        readiness.get("result") != expected
        or readiness.get("pending_after") is not False
    ):
        message = "Actual Wine readiness/pending receipt lifecycle missing"
        raise ValueError(message)
    queries = object_record(readiness.get("queries"))
    if (
        SERVICE not in queries
        or DEVICE not in queries
        or not any(key.startswith(CLASS + "\\") for key in queries)
    ):
        message = "Actual Wine service/root/class query facts missing"
        raise ValueError(message)
    service = object_record(queries[SERVICE])
    device = object_record(queries[DEVICE])
    driver = device.get("driver")
    if (
        _folded_pair(service.get("type")) != ("reg_dword", "0x1")
        or _folded_pair(service.get("imagepath"))
        != ("reg_expand_sz", r"c:\windows\system32\drivers\winebus.sys")
        or service.get("start")
        not in [["REG_DWORD", value] for value in ("0x0", "0x1", "0x2", "0x3")]
        or _folded_pair(device.get("service")) != ("reg_sz", "winebus")
        or not isinstance(driver, list)
        or len(driver) != VALUE_FIELDS
        or driver[0] != "REG_SZ"
        or not isinstance(driver[1], str)
        or re.fullmatch(re.escape(GUID) + r"\\[0-9]{4}", driver[1], re.IGNORECASE)
        is None
    ):
        message = "Retained actual Wine live policy differs"
        raise ValueError(message)
    association = object_record(queries.get(CLASS + "\\" + driver[1]))
    if association.get("infpath") != ["REG_SZ", "winebus.inf"]:
        message = "Retained actual Wine class association missing"
        raise ValueError(message)
    if name in ("current-lf", "current-crlf"):
        epoch = observed.get("epoch")
        stamp = observed.get("timestamp_before_base64")
        if type(epoch) is not int or not isinstance(stamp, str):
            message = "Actual packaged Wine INF epoch/timestamp missing"
            raise ValueError(message)
        ending = b"\n" if name == "current-lf" else b"\r\n"
        if base64.b64decode(stamp, validate=True) != str(epoch).encode() + ending:
            message = "Current Wine timestamp line-ending admission differs"
            raise ValueError(message)
    if name in ("healthy-settled-baseline", "cold", "current-lf", "current-crlf"):
        settlement = object_record(observed.get("settlement"))
        if settlement.get("empty") is not True:
            message = "Natural Wine settlement evidence missing"
            raise ValueError(message)


def main() -> int:
    """Run fixed installed app actions only inside this case's owned fixture tree."""
    if len(sys.argv) != CLI_FIELDS or os.getuid() == 0 or os.getuid() != os.geteuid():
        message = "Installed Wine controls require the actual unprivileged app"
        raise RuntimeError(message)
    action = sys.argv[1]
    name = action.removeprefix("validate-")
    if action not in ("baseline", *LIFECYCLE, *STRUCTURAL, *UPDATE) and not (
        action.startswith("validate-") and name in LIVE
    ):
        message = "Unknown fixed installed Wine action"
        raise ValueError(message)
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    result: dict[str, object] = {"status": "failed"}
    try:
        result = _app_action(action, selection)
    except (
        ReadinessError,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        result["original_failure"] = failure(error)
    publish_json(ROOT / (action + ".json"), result)
    return 0 if result.get("status") == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
