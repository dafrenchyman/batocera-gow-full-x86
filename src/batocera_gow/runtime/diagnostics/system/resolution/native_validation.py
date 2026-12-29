"""Validate native fixed-output operations from original commands and receipts."""

import base64
import json
from collections.abc import Sequence
from dataclasses import asdict
from decimal import Decimal, InvalidOperation

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.resources import RUNTIME_ROOT

from .evidence import (
    ADAPTER_REFUSAL,
    CAP_COMMAND_COUNT,
    CAP_LOG_BYTES,
    NATIVE_QUERY_ACTIONS,
    command_text,
    mutation_receipts,
    output_state,
    require_resolution,
)


def _query_answers(commands: Sequence[dict[str, object]]) -> dict[str, str]:
    expected = [
        ["/usr/bin/batocera-resolution", action] for action in NATIVE_QUERY_ACTIONS
    ] + [["/usr/bin/python3", str(RUNTIME_ROOT / "resolution_adapter.py"), "--json"]]
    require_resolution(
        len(commands) == len(expected), "Original native query command count differs"
    )
    answers: dict[str, str] = {}
    for name, argv, command in zip(
        (*NATIVE_QUERY_ACTIONS, "adapter_json"), expected, commands, strict=True
    ):
        require_resolution(
            command.get("argv") == argv and command.get("returncode") == 0,
            "Original native query command operands differ",
        )
        answers[name] = command_text(command)
    return answers


def _validate_unfittable_cap(
    observed: dict[str, object],
    commands: Sequence[dict[str, object]],
    receipts: Sequence[dict[str, object]],
    before: list[dict[str, object]],
    producer: ProducerMode,
) -> None:
    require_resolution(
        len(commands) == CAP_COMMAND_COUNT
        and [item.get("argv") for item in commands]
        == [
            ["/usr/bin/batocera-resolution", "currentMode"],
            ["/usr/bin/batocera-resolution", "listModes"],
            ["/usr/bin/batocera-resolution", "minTomaxResolution", "1x1"],
        ]
        and [item.get("returncode") for item in commands] == [0, 0, 1]
        and not mutation_receipts(receipts),
        "Unfittable cap command/refusal operands differ",
    )
    token = f"{producer.width}x{producer.height}.{producer.refresh * 1000}"
    require_resolution(
        command_text(commands[0]) == token, "Unfittable cap current query differs"
    )
    concrete = [
        line.split(":", 1)[0]
        for line in command_text(commands[1]).splitlines()
        if not line.startswith("max-")
    ]
    require_resolution(
        concrete == [token] and producer.width * producer.height > 1,
        "Unfittable cap independent complete mode inventory differs",
    )
    for receipt in receipts:
        calls = receipt.get("backend_calls")
        require_resolution(
            receipt.get("returncode") == 0
            and receipt.get("stage") == "query"
            and receipt.get("before") == before
            and receipt.get("requested") in ([], ["--json"])
            and isinstance(calls, list)
            and all(
                object_record(call).get("returncode") == 0
                and object_record(call).get("args") in ([], ["--json"])
                for call in calls
            ),
            "Unfittable cap masked an adapter/backend query failure",
        )
    trace = object_record(observed.get("cap_log"))
    require_resolution(
        trace.get("truncated") is False
        and type(trace.get("offset")) is int
        and type(trace.get("end")) is int
        and isinstance(trace["end"], int)
        and isinstance(trace["offset"], int)
        and trace["end"] >= trace["offset"],
        "Unfittable cap original refusal trace incomplete",
    )
    payload = base64.b64decode(str(trace.get("bytes_base64")), validate=True)
    require_resolution(
        len(payload) <= CAP_LOG_BYTES
        and isinstance(trace["end"], int)
        and isinstance(trace["offset"], int)
        and trace["end"] - trace["offset"] == len(payload)
        and payload.splitlines()[-1:]
        == [b"f_minTomaxResolution: No suitable resolution found within max pixels 1."]
        and command_text(commands[-1]) == ""
        and object_record(commands[-1].get("stderr")).get("bytes_base64") == "",
        "Intended unfittable cap refusal absent",
    )


def validate_resolution_operation(  # noqa: C901, PLR0912, PLR0915 - finite native operation contracts distinguish no-op, setter, refused setter and restore evidence.
    *, name: str, observed: dict[str, object], producer: ProducerMode
) -> None:
    """Reject missing or contradictory real state, receipts and preparation proof."""
    before, output = output_state(observed.get("before"), producer)
    after, _ = output_state(observed.get("after"), producer)
    require_resolution(before == after, "Resolution operation changed actual output")
    raw_receipts = observed.get("receipts")
    require_resolution(
        not observed.get("original_failure") and not observed.get("receipt_failure"),
        "Resolution operation retains an original or receipt failure",
    )
    require_resolution(
        isinstance(raw_receipts, list) and bool(raw_receipts),
        "Actual adapter receipts absent",
    )
    receipts = (
        [object_record(item) for item in raw_receipts]
        if isinstance(raw_receipts, list)
        else []
    )
    for receipt in receipts:
        require_resolution(
            receipt.get("producer") == asdict(producer),
            "Resolution receipt producer differs",
        )
        calls = receipt.get("backend_calls")
        require_resolution(
            isinstance(calls, list) and bool(calls),
            "Actual backend operation facts absent",
        )
    mutations = mutation_receipts(receipts)
    commands = observed.get("commands")
    require_resolution(
        isinstance(commands, list) and bool(commands),
        "Stock resolution command facts absent",
    )
    selected = (
        [object_record(item) for item in commands] if isinstance(commands, list) else []
    )
    for command in selected:
        require_resolution(
            command.get("status") == "completed"
            and type(command.get("returncode")) is int,
            "Resolution command completion absent",
        )
        for channel in ("stdout", "stderr"):
            stream = object_record(command.get(channel))
            require_resolution(
                stream.get("eof") is True
                and stream.get("overflow") is False
                and stream.get("read_failed") is False
                and stream.get("truncated") is not True
                and stream.get("omitted_bytes", 0) == 0,
                "Resolution command original output incomplete",
            )
    if name in ("wrong-dimensions", "wrong-rate"):
        require_resolution(
            selected[-1].get("returncode") == ADAPTER_REFUSAL and not mutations,
            "Unsupported mode did not refuse before mutation",
        )
        require_resolution(
            any(
                item.get("stage") == "validate"
                and item.get("returncode") == ADAPTER_REFUSAL
                and "Unsupported fixed-session" in str(item.get("error"))
                for item in receipts
            ),
            "Intended resolution validation refusal absent",
        )
        return
    if name == "absent-output-auto":
        require_resolution(
            selected[-1].get("returncode") == 0 and not mutations,
            "Absent-output AUTO masking control differs",
        )
        require_resolution(
            any(
                item.get("returncode") == ADAPTER_REFUSAL
                and item.get("stage") == "validate"
                and "Unknown or inactive output" in str(item.get("error"))
                for item in receipts
            ),
            "AUTO exit zero hid its missing independent failure",
        )
        return
    if name == "unfittable-cap":
        _validate_unfittable_cap(
            observed=observed,
            commands=selected,
            receipts=receipts,
            before=before,
            producer=producer,
        )
        return
    require_resolution(
        all(command.get("returncode") == 0 for command in selected),
        "Actual stock resolution command failed",
    )
    require_resolution(
        all(item.get("returncode") == 0 for item in receipts),
        "Stock status masked an adapter/backend failure",
    )
    for mutation in mutations:
        require_resolution(
            mutation.get("stage") == "verified"
            and mutation.get("verified") is True
            and mutation.get("before") == before
            and mutation.get("after") == after,
            "Actual setter/readback receipt incomplete",
        )
        forwarded = mutation.get("forwarded")
        if not isinstance(forwarded, list):
            message = "Actual forwarded backend arguments absent"
            raise ValueError(message)  # noqa: TRY004 - malformed external receipt fields are validation failures.
        raw_modes = output.get("modes")
        currents = (
            [
                object_record(item)
                for item in raw_modes
                if object_record(item).get("current") is True
            ]
            if isinstance(raw_modes, list)
            else []
        )
        if currents and currents[0].get("refresh") == 0:
            require_resolution(
                not any("@" in str(value) for value in forwarded),
                "Nominal rate was forwarded as an invented native mode",
            )
    if name in ("query", "default-cap", "prepare-default", "prepare-current"):
        require_resolution(not mutations, "Legitimate no-op was forced to mutate")
    elif name in ("current", "auto"):
        require_resolution(
            bool(mutations), "Actual current/AUTO selection was not observed"
        )
    if name == "query":
        expected_token = f"{producer.width}x{producer.height}.{producer.refresh * 1000}"
        answers = _query_answers(selected)
        require_resolution(
            observed.get("answers") == answers,
            "Derived native query answers differ from original command output",
        )
        require_resolution(
            answers.get("currentMode") == expected_token
            and answers.get("currentResolution")
            == f"{producer.width}x{producer.height}",
            "Stock mode/resolution query differs from producer",
        )
        try:
            rate = Decimal(str(answers.get("refreshRate")))
        except InvalidOperation as error:
            message = "Stock refresh query is not numeric"
            raise ValueError(message) from error
        require_resolution(
            rate == producer.refresh, "Stock nominal query differs from producer"
        )
        entries = str(answers.get("listModes", "")).splitlines()
        concrete = [
            entry.split(":", 1)[0] for entry in entries if not entry.startswith("max-")
        ]
        require_resolution(
            concrete == [expected_token], "Stock list advertised substitute modes"
        )
        adapted, adapted_output = output_state(
            json.loads(str(answers.get("adapter_json"))), producer
        )
        require_resolution(
            len(adapted) == len(before), "Adapter JSON changed real output inventory"
        )
        raw_modes = output.get("modes")
        adapted_modes = adapted_output.get("modes")
        require_resolution(
            isinstance(raw_modes, list) and isinstance(adapted_modes, list),
            "Adapter JSON mode inventory absent",
        )
        expected_modes = (
            [
                {**object_record(item), "refresh": producer.refresh}
                if object_record(item).get("current") is True
                and object_record(item).get("refresh") == 0
                else object_record(item)
                for item in raw_modes
            ]
            if isinstance(raw_modes, list)
            else []
        )
        require_resolution(
            adapted_modes == expected_modes
            and {key: value for key, value in adapted_output.items() if key != "modes"}
            == {key: value for key, value in output.items() if key != "modes"},
            "Adapter JSON substituted native metadata",
        )
    if name.startswith("prepare-"):
        prepared = object_record(observed.get("preparation"))
        require_resolution(
            prepared.get("yielded") is True
            and prepared.get("original_token") == prepared.get("final_token")
            and prepared.get("yielded_raw") == before
            and prepared.get("final_raw") == after
            and prepared.get("yielded_pixels")
            == {"width": producer.width, "height": producer.height},
            "Actual yielded/final stock preparation evidence differs",
        )
        at_yield = prepared.get("receipts_at_yield")
        if not isinstance(at_yield, list):
            message = "Yielded receipt boundary absent"
            raise ValueError(message)
        earlier = [item for item in mutations if item.get("filename") in at_yield]
        later = [item for item in mutations if item.get("filename") not in at_yield]
        if name == "prepare-maximum":
            require_resolution(
                bool(later), "Reached maximum-target restore was not observed"
            )
        elif name == "prepare-set-restore":
            require_resolution(
                bool(earlier) and bool(later),
                "Actual stock set/yield/restore branches absent",
            )
