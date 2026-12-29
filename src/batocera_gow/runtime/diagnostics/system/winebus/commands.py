"""Observe production readiness without replacing its commands or decisions."""

import base64
import os
import re
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.observations import failure
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.emulators.xenia.readiness import WinebusReadiness
from batocera_gow.runtime.resources import publish_json

from .contracts import MAX_COMMAND_EVENTS, PENDING
from .validation import validate_commands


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
