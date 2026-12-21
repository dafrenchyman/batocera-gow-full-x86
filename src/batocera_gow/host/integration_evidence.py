# pyright: reportImportCycles=false
# Retained validation imports native Coordinator/configuration only on invocation.
# Retention's report/RunContext callbacks are also deferred, so initialization
# completes before these runtime consumers call back into this module.
"""Read-only replay of the existing typed native case consumers."""

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.host.integration_retention import admit_retired_case
from batocera_gow.host.native_artifacts import read_private_artifact
from batocera_gow.host.native_remote import (
    NativeError,
    number,
    record,
    sequence,
    text,
    text_number,
)
from batocera_gow.runtime.integration_cases import CaseDefinition, admit_manifest_case
from batocera_gow.runtime.media_catalog import Catalog, SystemRecord
from batocera_gow.runtime.mounted_media import ContentRoots
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection

if TYPE_CHECKING:
    from batocera_gow.host.native_integration import NativeCase, NativeConfig


STOCK_BACKEND_FIELDS = 2


def retained_artifact_path(directory: Path, reference: object) -> Path:
    """Contain every case evidence reference before any reader opens it."""
    relative = Path(text(reference))
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not relative.parts
        or relative.as_posix() != reference
    ):
        message = "Integration evidence origin escapes its owned case"
        raise NativeError(message)
    return directory / relative


def validate_retained_probe(
    definition: CaseDefinition,
    row: Mapping[str, object],
    probe: dict[str, object],
    *,
    directory: Path,
) -> None:
    """Use the maintained family validator, with no transport or live side effects."""
    files = record(record(row.get("evidence")).get("files"))
    for reference in files.values():
        retained_artifact_path(directory, reference)
    if (
        admit_retired_case(
            directory=directory,
            row=row,
            definition=definition,
            selection=ImageSelection.from_record(record(row.get("selection"))),
        )
        is not None
    ):
        return
    if definition.adapter == "parent-input":
        _validate_parent_probe(definition, row, probe, directory=directory)
        return
    if definition.adapter == "device-free-system":
        # read-only installed contract, with no setup effects.
        from batocera_gow.runtime.system_probe import validate_system_probe  # noqa: PLC0415

        validate_system_probe(definition, row, probe, directory=directory)
        return
    # the existing coordinator imports the reached-stage reducer.
    from batocera_gow.host.native_integration import (  # noqa: PLC0415
        Coordinator,
        NativeCase,
        RetainedEvidence,
        SystemClock,
    )

    observed = record(
        json.loads(read_private_artifact(directory / "case-observations.json"))
    )
    captured = record(observed.get("configuration"))
    if (
        observed.get("schema") != 1
        or observed.get("case_id") != definition.id
        or captured.get("image") != row.get("image")
        or captured.get("build_id") != row.get("build_id")
        or ImageSelection.from_record(captured).record() != row.get("selection")
    ):
        message = "Retained native observations have a different origin"
        raise NativeError(message)
    config = configuration_from_record(
        captured, selectors=(definition.id,), retained_review=True
    )
    config = replace(
        config,
        negative_control=definition.control,
        frontend_scope=definition.frontend_scope,
        mrboom_display=definition.display,
        receiver_case=definition.id.removeprefix("receivers/")
        if definition.probe == "receivers"
        else None,
        requested_mode=ProducerMode(
            width=definition.width, height=definition.height, refresh=definition.refresh
        ),
    )
    case = NativeCase(
        name=definition.legacy_name,
        case_id=text(observed.get("resource_case_id")),
        token=text(observed.get("token")),
        payload=record(observed.get("payload")),
        runner=record(observed.get("runner")),
        pin=record(observed.get("pin")),
        container_id=text(observed.get("container_id")),
        lobby_id=text(observed.get("lobby_id")),
        canonical_id=definition.id,
        report=probe,
        captures={
            definition.legacy_name + "-" + name: text(reference)
            for name, reference in files.items()
        },
        evidence_directory=directory,
        cleanup=record(row.get("cleanup")),
    )
    _restore_retained_case(case, observed=observed, files=files, directory=directory)
    retained = RetainedEvidence(directory)
    coordinator = Coordinator(config, retained, SystemClock(), retained, "0" * 32)
    coordinator.active_definition = definition
    coordinator.validate_report(case)


def _restore_retained_case(
    case: "NativeCase",
    *,
    observed: dict[str, object],
    files: dict[str, object],
    directory: Path,
) -> None:
    """Restore saved actors and compare their original private consumer bytes."""
    for field in (
        "isolation",
        "transport_binding",
        "transport_observation",
        "transport_consumers",
        "transport_expected",
        "keyboard_observation",
        "keyboard_binding",
    ):
        value = observed.get(field)
        if value is not None:
            setattr(case, field, record(value))
    case.transport_checks = [
        record(value) for value in sequence(observed.get("transport_checks", []))
    ]
    consumer_name = "native-transport-consumers.json"
    if consumer_name in files:
        consumer_bytes = read_private_artifact(
            retained_artifact_path(directory, files[consumer_name])
        )
        if record(json.loads(consumer_bytes)) != case.transport_consumers:
            message = "Retained transport consumer bytes differ from observations"
            raise NativeError(message)
        case.source_bytes[case.name + "-" + consumer_name] = consumer_bytes
    receipt = observed.get("stock_game_stop_receipt")
    if receipt is not None:
        case.stock_game_stop_receipt = record(receipt)


def _validate_parent_probe(
    definition: CaseDefinition,
    row: Mapping[str, object],
    probe: dict[str, object],
    *,
    directory: Path,
) -> None:
    """Admit actual pytest/process/resource proof and every installed declaration."""
    # retained admission borrows the existing parent consumer.
    from batocera_gow.host.qualification_checks import parent_input_evidence  # noqa: PLC0415

    observed_context = record(
        json.loads(read_private_artifact(directory / "case-observations.json"))
    )
    configuration = record(observed_context.get("configuration"))
    if (
        observed_context.get("schema") != 1
        or observed_context.get("case_id") != definition.id
        or configuration.get("image") != row.get("image")
        or configuration.get("build_id") != row.get("build_id")
        or ImageSelection.from_record(configuration).record() != row.get("selection")
    ):
        message = "Retained parent observations have a different origin"
        raise NativeError(message)

    code = probe.get("exit_code")
    if type(code) is not int:
        message = "Original parent-input child exit status is absent"
        raise NativeError(message)
    observed = parent_input_evidence(
        directory,
        image=text(row.get("image")),
        build_id=text(row.get("build_id")),
        exit_code=code,
        required_cases=(definition.legacy_name,),
        execution_mode=text(configuration.get("execution_mode", "packaged")),
        development_snapshot=None
        if configuration.get("development_snapshot") is None
        else text(configuration["development_snapshot"]),
        development_mounts=tuple(
            {key: text(value) for key, value in record(mount).items()}
            for mount in sequence(configuration.get("development_mounts", []))
        ),
    )
    if observed != probe:
        message = "Original installed parent-input evidence changed"
        raise NativeError(message)
    selection = ImageSelection.from_record(record(row.get("selection")))
    candidates = sorted((directory / "cases").rglob("candidate.json"))
    if not candidates:
        message = "Installed parent-input candidate is absent"
        raise NativeError(message)
    for candidate in candidates:
        value = record(
            json.loads(
                read_private_artifact(
                    candidate.parent / "stock-evidence/integration-manifest.json",
                )
            )
        )
        admit_manifest_case(value, definition, selection)


def configuration_from_record(
    captured: dict[str, object],
    *,
    selectors: tuple[str, ...] | None = None,
    retained_review: bool = False,
) -> "NativeConfig":
    """Reconstruct validated settings, never saved permissions or process handles."""
    # coordinator consumes retained evidence through this module.
    from batocera_gow.host.native_integration import Budgets, NativeConfig  # noqa: PLC0415

    catalog_record = record(captured.get("catalog"))
    systems: list[SystemRecord] = []
    for value in sequence(catalog_record.get("systems")):
        system = record(value)
        backends: list[tuple[str, str]] = []
        for backend in sequence(system.get("backends")):
            pair = sequence(backend)
            if len(pair) != STOCK_BACKEND_FIELDS:
                message = "Invalid retained stock backend declaration"
                raise NativeError(message)
            backends.append((text(pair[0]), text(pair[1])))
        systems.append(
            SystemRecord(
                system=text(system.get("system")),
                fullname=text(system.get("fullname")),
                directory=text(system.get("directory")),
                command=text(system.get("command")),
                extensions=tuple(
                    text(item) for item in sequence(system.get("extensions"))
                ),
                backends=tuple(backends),
            )
        )
    revision = catalog_record.get("revision")
    catalog = Catalog(
        systems=tuple(systems),
        catalog_id=text(catalog_record.get("catalog_id")),
        revision=None if revision is None else text(revision),
    )
    roots = captured.get("roots")
    session_required = captured.get("session_required")
    if type(session_required) is not bool:
        message = "Saved adapter admission is absent"
        raise NativeError(message)

    def optional(name: str) -> str | None:
        value = captured.get(name)
        return None if value is None else text(value)

    if any(
        key not in captured
        for key in ("target_kind", "target", "target_identity", "local_namespace")
    ):
        message = "Saved target-complete namespace context is absent"
        raise NativeError(message)
    image_byte_limit = captured.get("image_byte_limit")
    if (
        not isinstance(image_byte_limit, int)
        or isinstance(image_byte_limit, bool)
        or image_byte_limit <= 0
    ):
        message = "Saved selected image byte ceiling is absent or invalid"
        raise NativeError(message)

    return NativeConfig(
        image=text(captured.get("image")),
        source=text(captured.get("source")),
        stock_sha256=text(captured.get("stock_sha256")),
        roots=None
        if roots is None
        else ContentRoots(
            roms=text(record(roots).get("roms")),
            bios=text(record(roots).get("bios")),
        ),
        inventory=record(captured.get("inventory")),
        render_node=optional("render_node"),
        video_caps=optional("video_caps"),
        selectors=selectors
        or tuple(text(item) for item in sequence(captured.get("selectors"))),
        image_selection=ImageSelection.from_record(captured),
        build_id=text(captured.get("build_id")),
        catalog=catalog,
        image_byte_limit=image_byte_limit,
        uid=text_number(captured.get("uid")),
        gid=text_number(captured.get("gid")),
        debug=text(captured.get("debug")),
        retained_review=retained_review,
        target_kind=text(captured.get("target_kind")),
        target=text(captured.get("target")),
        target_identity=None
        if captured.get("target_identity") is None
        else {
            key: text(value)
            for key, value in record(captured.get("target_identity")).items()
        },
        local_namespace=None
        if captured.get("local_namespace") is None
        else record(captured.get("local_namespace")),
        project_root=Path(text(captured.get("project_root"))),
        host_root=text(captured.get("host_root")),
        local_root=optional("local_root"),
        wolf_container=optional("wolf_container"),
        api_socket=optional("api_socket"),
        profile=optional("profile"),
        session_required=session_required,
        execution_mode=text(captured.get("execution_mode", "packaged")),
        development_snapshot=optional("development_snapshot"),
        development_mounts=tuple(
            {key: text(value) for key, value in record(mount).items()}
            for mount in sequence(captured.get("development_mounts", []))
        ),
        infrastructure=tuple(
            text(value) for value in sequence(captured.get("infrastructure"))
        ),
        budgets=Budgets(
            **{
                name: number(value)
                for name, value in record(captured.get("budgets")).items()
            }
        ),
    )
