"""Fresh complete Docker bind-consumer observation for source retirement."""

import json
from collections.abc import Sequence

from batocera_gow.host.native_request import (
    Exchange,
    RecoveryDeadline,
    exchange,
    sample,
)


class ConsumerObservationError(ValueError):
    """Original bounded non-use inspection failure, retained privately."""

    def __init__(self, operation: str, result: Exchange) -> None:
        """Keep operation and process facts without inspecting environment fields."""
        super().__init__("Local snapshot consumer observation failed")
        self.facts: dict[str, object] = {
            **result.facts,
            "operation": operation,
            "stdout": sample(result.stdout).decode(errors="replace"),
            "stderr": result.stderr.decode(errors="replace"),
        }


def local_bind_consumers(
    command: Sequence[str], *, recovery_deadline: RecoveryDeadline | None = None
) -> list[dict[str, object]]:
    """Inspect running/stopped containers; changed or failed visibility refuses."""

    def identifiers() -> list[str]:
        result = exchange(
            command=[*command, "ps", "--all", "--quiet", "--no-trunc"],
            payload=b"",
            timeout=15,
            max_response_bytes=1024 * 1024,
            recovery_deadline=recovery_deadline,
        )
        if result.facts.get("returncode") != 0:
            operation = "list-snapshot-consumers"
            raise ConsumerObservationError(operation, result)
        return result.stdout.decode("ascii").split()

    before = identifiers()
    if not before:
        return []
    inspection = exchange(
        command=[*command, "inspect", "--format", "{{json .Mounts}}", *before],
        payload=b"",
        timeout=15,
        max_response_bytes=16 * 1024 * 1024,
        recovery_deadline=recovery_deadline,
    )
    if inspection.facts.get("returncode") != 0:
        operation = "inspect-snapshot-binds"
        raise ConsumerObservationError(operation, inspection)
    lines = inspection.stdout.splitlines()
    if len(lines) != len(before) or set(before) != set(identifiers()):
        message = "Local snapshot bind inspection is incomplete or changed"
        raise ValueError(message)
    return [
        {"Id": identifier, "Mounts": json.loads(line)}
        for identifier, line in zip(before, lines, strict=True)
    ]
