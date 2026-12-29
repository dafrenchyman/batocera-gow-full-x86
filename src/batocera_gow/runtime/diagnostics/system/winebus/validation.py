"""Read-only admission of original Winebus command and readiness facts."""

import base64
import re

from batocera_gow.runtime.emulators.media.catalog import object_record

from .contracts import (
    CLASS,
    DEVICE,
    GUID,
    LIVE,
    MAX_STREAM_BYTES,
    SERVICE,
    STRUCTURAL,
    UPDATE,
    VALUE_FIELDS,
    expected_refusal,
)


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
        stage, message = expected_refusal(name)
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
        stage, message = expected_refusal(name)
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
