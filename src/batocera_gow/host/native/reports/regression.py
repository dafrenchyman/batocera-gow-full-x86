"""Account for exact native backend dispositions and independent proof gates."""

from collections.abc import Mapping, Sequence

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.reports.matrix_contracts import (
    NO_MEDIA,
    OUTCOMES,
    visual_cases,
)
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from batocera_gow.runtime.emulators.media.catalog import emulator_cases
from batocera_gow.runtime.integration_cases import PARENT_INPUT_CASES, RECEIVER_CASES
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection


def sequence_rows(value: object) -> list[dict[str, object]]:
    """Validate retained matrix row objects at the JSON boundary."""
    return [record(item) for item in sequence(value)]


def outcome_counts(rows: Sequence[dict[str, object]]) -> dict[str, int]:
    """Count dispositions without conflating eligibility with passing coverage."""
    return {
        status: sum(row.get("status") == status for row in rows) for status in OUTCOMES
    }


def native_transport_complete(
    receiver: Mapping[str, object], *, selection: ImageSelection
) -> bool:
    """Revalidate the same-case raw proof, capture paths and owned identities.

    Args:
        receiver: Complete retained receiver case, not five check summaries.
        selection: Selected release/backend whose raw transport proof is required.

    Returns:
        Whether the independent root/app proof and all capture/ownership joins
        agree. A NativeError validation refusal returns False.
    """
    try:
        evidence = record(receiver.get("native_transport"))
        checked = validate_native_transport(
            evidence, expected=record(evidence.get("expected"))
        )
        root = record(evidence.get("root"))
        reference = record(record(receiver.get("report")).get("native_transport"))
        captures = record(receiver.get("captures"))
        ownership = record(receiver.get("ownership"))
        expected = record(evidence.get("expected"))
        if (expected.get("release") == "43.1" and expected.get("backend") == "x11") != (
            selection.display_backend == "xwayland-openbox"
        ):
            return False
        consumer_raw_key = (
            text(receiver.get("legacy_name", receiver.get("name")))
            + "-native-transport-consumers-raw.json"
        )
        return (
            evidence.get("checks") == checked
            and captures.get(text(root.get("raw_path"))) == root.get("raw_path")
            and reference.get("path") == "native-transport-consumers.json"
            and reference.get("status")
            == (
                "terminal-fault"
                if selection.display_backend == "xwayland-openbox"
                else "passed"
            )
            and sanitize(reference.get("binding")) == evidence.get("binding")
            and captures.get(consumer_raw_key) == consumer_raw_key
            and ownership.get("case_id") == expected.get("run_id")
            and ownership.get("container_id") == expected.get("container_id")
        )
    except NativeError:
        return False


def parent_input_complete(
    parent_input: Mapping[str, object] | None,
    *,
    image: str | None,
    build_id: str | None,
) -> bool:
    """Require all exact normal-candidate parent cases and independent cleanup."""
    if parent_input is None:
        return False
    parent_rows = sequence_rows(parent_input.get("cases"))
    return (
        parent_input.get("status") == "passed"
        and image is not None
        and build_id is not None
        and parent_input.get("image") == image
        and parent_input.get("build_id") == build_id
        and parent_input.get("normal_candidate") is True
        and parent_input.get("experimental_overlay") is False
        and parent_input.get("evidence_complete") is True
        and parent_input.get("cleanup_complete") is True
        and type(parent_input.get("exit_code")) is int
        and parent_input.get("exit_code") == 0
        and len(parent_rows) == len(PARENT_INPUT_CASES)
        and {row.get("name") for row in parent_rows} == set(PARENT_INPUT_CASES)
        and all(row.get("status") == "passed" for row in parent_rows)
    )


def required_dispositions(
    cases: Sequence[dict[str, object]],
    expected: Sequence[str],
    errors: list[str],
) -> dict[str, dict[str, object]]:
    """Index exact case identities while preserving every independent refusal."""
    indexed: dict[str, dict[str, object]] = {}
    for row in cases:
        name = row.get("legacy_name", row.get("name"))
        if not isinstance(name, str) or name not in expected or name in indexed:
            errors.append("Unknown or duplicate case disposition")
            continue
        indexed[name] = row
        if row.get("status") not in OUTCOMES:
            errors.append("Unknown case outcome: " + name)
        if row.get("status") == "skipped-no-media" and (
            name in ("frontend", "receivers") or row.get("reason") != NO_MEDIA
        ):
            errors.append("Unexplained or non-media skip: " + name)
    for name in expected:
        if name not in indexed:
            errors.append("Missing required case: " + name)
            indexed[name] = {
                "name": name,
                "status": "not-run",
                "reason": "Missing required case disposition",
            }
    return indexed


def aggregate_regression(  # noqa: PLR0913 - source selection and independent evidence/cleanup/interruption gates remain explicit.
    cases: Sequence[dict[str, object]],
    receivers: Sequence[dict[str, object]],
    *,
    evidence_complete: bool,
    cleanup_complete: bool,
    interrupted: bool = False,
    selection: ImageSelection = LEGACY_SELECTION,
    parent_input: Mapping[str, object] | None = None,
    image: str | None = None,
    build_id: str | None = None,
) -> dict[str, object]:
    """Evaluate the selected release's exact required backend and renderer rows.

    Args:
        cases: Coordinator-validated dispositions, including frontend/receivers.
        receivers: Independently validated receiver assertions, not emulator proof.
        evidence_complete: Run-level publication and transfer acceptance.
        cleanup_complete: Independent owned-resource cleanup acceptance.
        interrupted: Whether isolation/discovery or operator interruption occurred.
        selection: Exact stock release/backend declarations required by the gate.
        parent_input: Validated normal producer/consumer process evidence on44.
        image: Exact selected immutable image required by native44 parent proof.
        build_id: Exact selected build required by native44 parent proof.

    Returns:
        Gate outcome, eight backend rows, separate case counts and exit coverage.
        Missing, duplicate, unknown or unexplained skipped rows fail closed.
    """
    required_receivers = set(RECEIVER_CASES)
    declarations = emulator_cases(selection)
    expected = ["frontend", "receivers", *(case.identifier for case in declarations)]
    errors: list[str] = []
    indexed = required_dispositions(cases, expected, errors)
    receiver_names = [row.get("name") for row in receivers]
    receiver_ok = (
        len(receiver_names) == len(required_receivers)
        and all(isinstance(name, str) for name in receiver_names)
        and set(receiver_names) == required_receivers
        and all(row.get("status") == "passed" for row in receivers)
    )
    if not native_transport_complete(indexed["receivers"], selection=selection):
        errors.append("Eight independent native input diagnostics incomplete")
        receiver_ok = False
    parent_ok = selection.display_backend != "stock-labwc"
    if not parent_ok:
        parent_ok = parent_input_complete(parent_input, image=image, build_id=build_id)
    if not parent_ok:
        errors.append("Exact normal parent keyboard/pointer regression incomplete")
    matrix: list[dict[str, object]] = []
    groups: dict[tuple[str, str, str], list[dict[str, object]]] = {}
    for case in declarations:
        groups.setdefault((case.system, case.backend, case.core), []).append(
            indexed[case.identifier]
        )
    for (system, backend, core), variants in groups.items():
        statuses = [row.get("status") for row in variants]
        status = (
            "passed"
            if all(value == "passed" for value in statuses)
            else "skipped-no-media"
            if all(value == "skipped-no-media" for value in statuses)
            else next(
                (
                    value
                    for value in ("failed", "interrupted", "blocked", "not-run")
                    if value in statuses
                ),
                "failed",
            )
        )
        matrix.append(
            {
                "system": system,
                "backend": backend,
                "core": core,
                "status": status,
                "variants": variants,
                "reason": NO_MEDIA
                if status == "skipped-no-media"
                else "See independent variant observations",
            }
        )
    ordered = [indexed[name] for name in expected]
    passing_emulators = [
        case.identifier
        for case in declarations
        if indexed[case.identifier].get("status") == "passed"
    ]
    passed = (
        not errors
        and not interrupted
        and evidence_complete
        and cleanup_complete
        and receiver_ok
        and all(
            indexed[name].get("status") == "passed"
            for name in ("frontend", "receivers")
        )
        and all(row.get("status") == "passed" for row in matrix)
    )
    visual_ok = all(
        name not in indexed or indexed[name].get("visual_acceptance") == "accepted"
        for name in visual_cases(selection)
    )
    return {
        "status": "passed" if passed and visual_ok else "failed",
        "full_regression_gate": passed and visual_ok,
        "acceptance_complete": passed and visual_ok,
        "parent_input_gate": parent_ok,
        "regression_matrix": matrix,
        "counts": outcome_counts(ordered),
        "backend_counts": outcome_counts(matrix),
        "aggregation_errors": errors,
        "evidence_complete": evidence_complete,
        "cleanup_complete": cleanup_complete,
        "emulator_exit_cases": passing_emulators,
        "emulator_exit_coverage": (
            "Native Guide+Start observed exit: " + ", ".join(passing_emulators)
            if passing_emulators
            else "No emulator exit coverage"
        ),
    }
