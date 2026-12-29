"""Bounded native evidence observation."""

import base64
import os

from batocera_gow.common.files import identity, open_directory, read_at
from batocera_gow.common.records import (
    NativeError,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.native.observations import (
    failures as observation_failures,
)
from batocera_gow.host.remote_payload.native.observations import (
    process as observation_process,
)
from batocera_gow.host.remote_payload.native.observations import (
    startup as observation_startup,
)
from batocera_gow.host.remote_payload.native.observations import (
    stock_receipts as observation_stock_receipts,
)
from batocera_gow.host.remote_payload.native.observations import (
    transport as observation_transport,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.observations.stock_receipts import (
    STOCK_GAME_RECEIPT_CASES,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
)
from batocera_gow.host.renderer_provider_remote import (
    MAX_PROVIDER_ACTOR_BYTES,
    PROVIDER_ACTOR_FILE,
)
from batocera_gow.runtime.integration_cases import (
    get_case,
)
from batocera_gow.runtime.selection import ImageSelection

MAX_TRANSPORT_STDERR_BYTES = 65536


EMULATOR_BOUNDARY_FILES = (
    "emulator-before-chord.json",
    "emulator-chord-pressed.json",
    "emulator-chord-released.json",
    "emulator-launcher-exit.json",
    "emulator-failure.json",
    "emulator-cleanup-start.json",
    "emulator-cleanup-returned.json",
    "stock-launcher-operation.json",
    "observed-selection.json",
)


TRANSPORT_STDERR_FILES = tuple(
    f"native-transport-{role}-stderr.log"
    for role in ("foreground", "cover", "wayland", "x11")
)


XENIA_WINEBUS_EVIDENCE = frozenset(
    item.name
    for item in get_case("xenia/canary").evidence(
        ImageSelection("44", "v3", "stock-labwc")
    )
    if item.name.startswith("winebus-")
)


SELECTED_EVIDENCE = frozenset(
    (
        "startup.json",
        "integration-manifest.json",
        "selection.json",
        "resolution-contract.json",
        "selected.log",
        "frontend-probe.json",
        "transport-probe.json",
        "native-transport-consumers.json",
        *TRANSPORT_STDERR_FILES,
        "emulator-probe.json",
        "source-log-containment.json",
        "system-probe.json",
        "system-operations.json",
        "system-progress.jsonl",
        PROVIDER_ACTOR_FILE,
        "duckstation-source-log-private.json",
        "launcher-output-private.json",
        "retroarch-metadata-private.json",
        "duckstation-metadata-private.json",
        "xemu-metadata-private.json",
        "launcher-settlement-private.json",
        "xenia-fresh-windows-observer.json",
        "xenia-cold-windows-observer.json",
        *XENIA_WINEBUS_EVIDENCE,
        "xenia-fresh-launcher-private.json",
        "xenia-cold-launcher-private.json",
        "xenia-first-use-private.json",
        "xenia-first-use-operation.json",
        "xenia-failure-captures.json",
        "xenia-failure-log-private.json",
        "xenia-failure-setup-leaf-private.json",
        "mrboom-launcher-private.json",
        *EMULATOR_BOUNDARY_FILES,
        *(
            f"xenia-{phase}-{name}"
            for phase in ("fresh", "cold")
            for name in EMULATOR_BOUNDARY_FILES
        ),
        "frontend-ready.png",
        "frontend-returned.png",
        "frontend-keyboard-before.png",
        "frontend-keyboard-after-1.png",
        "frontend-keyboard-after-2.png",
        "frontend-failure.png",
        "retroarch-wayland.png",
        "retroarch-wayland.log",
        "retroarch-x11.png",
        "retroarch-x11.log",
        "emulator-before-exit.png",
        "emulator-failure.png",
        "emulator-failure-selected.png",
        "xenia-fresh-before-input.png",
        "xenia-fresh-after-input.png",
        "xenia-cold-before-input.png",
        "xenia-cold-after-input.png",
        "xenia-cold-emulator-before-exit.png",
        "mrboom-title.png",
        "mrboom-menu-open-1.png",
        "mrboom-menu-open-2.png",
        "mrboom-menu-closed.png",
        "receiver-failure.png",
        "stock_combo_exit_held_and_pointer_reset.png",
        "stock_context_pointer_button.png",
        "context_switch_without_shortcut_leakage.png",
        "held_graceful_source_removal_and_recreation.png",
        "stock_command_once_per_stock_release.png",
    )
)


def _selected_evidence(context: ObservationContext, state: OwnedState) -> list[str]:
    """Admit finite names and bind private case receipts to their recipes."""
    selected = [text(name) for name in sequence(context.request.get("files"))]
    if (
        len(selected) > len(SELECTED_EVIDENCE)
        or len(selected) != len(set(selected))
        or any(name not in SELECTED_EVIDENCE for name in selected)
    ):
        message = "Invalid selected evidence name"
        raise NativeError(message)
    restricted = XENIA_WINEBUS_EVIDENCE.intersection(selected)
    if PROVIDER_ACTOR_FILE in selected:
        restricted = restricted | {PROVIDER_ACTOR_FILE}
    if not restricted:
        return selected
    message = (
        "DuckStation actor receipt does not match case or release"
        if PROVIDER_ACTOR_FILE in restricted
        else "Canary Winebus receipt does not match case or release"
    )
    identifier = context.request.get("canonical_id")
    if not isinstance(identifier, str):
        raise NativeError(message)
    try:
        definition = get_case(identifier)
        selection = ImageSelection.from_record(context.request)
    except ValueError as error:
        raise NativeError(message) from error
    if (
        not definition.applicable(selection)
        or not state.run_id.endswith("-" + definition.legacy_name)
        or not restricted.issubset(item.name for item in definition.evidence(selection))
    ):
        raise NativeError(message)
    return selected


def _read_selected_evidence(
    directory: int,
    name: str,
    collected_bytes: int,
    owner: tuple[int, int],
) -> bytes:
    """Admit aggregate quota before one bounded original evidence read."""
    if (
        collected_bytes
        + os.stat(
            name,
            dir_fd=directory,
            follow_symlinks=False,
        ).st_size
        > 256 * 1024**2
    ):
        message = "Case collection byte quota exceeded"
        raise NativeError(message)
    return read_at(
        directory=directory,
        name=name,
        maximum=(
            MAX_PROVIDER_ACTOR_BYTES
            if name == PROVIDER_ACTOR_FILE
            else MAX_TRANSPORT_STDERR_BYTES
            if name in TRANSPORT_STDERR_FILES
            else 16 * 1024 * 1024
        ),
        owner=owner,
    )


def collect_evidence(
    context: ObservationContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Read independently completed allowlisted owned evidence files."""
    evidence = open_directory(state.path / ".native-evidence")
    files: dict[str, object] = {}
    emulator_probe: bytes | None = None
    collected_bytes = 0
    collection_failures: list[dict[str, object]] = []
    try:
        info = os.fstat(evidence)
        if identity(info) != pin.get("evidence"):
            msg = "Evidence directory changed before collection"
            raise NativeError(msg)
        selected = _selected_evidence(context, state)
        unavailable: list[str] = []
        # Final names are exclusive atomic publications. A final report
        # is not a completion barrier for independently completed files.
        for name in selected:
            try:
                data = _read_selected_evidence(
                    directory=evidence,
                    name=name,
                    collected_bytes=collected_bytes,
                    owner=(info.st_uid, info.st_gid),
                )
            except FileNotFoundError:
                continue
            except (NativeError, OSError, ValueError) as error:
                unavailable.append(name)
                # Retain typed original acquisition facts independently of
                # already collected original bytes.
                files_error: dict[str, object] = {
                    "operation": "read-selected-artifact",
                    "name": name,
                    "class": type(error).__name__,
                    "message": str(error),
                    "errno": error.errno if isinstance(error, OSError) else None,
                }
                collection_failures.append(files_error)
                continue
            collected_bytes += len(data)
            files[name] = base64.b64encode(data).decode("ascii")
            if name == "emulator-probe.json":
                emulator_probe = data
    finally:
        os.close(evidence)
    result: dict[str, object] = {
        "files": files,
        "unavailable": unavailable,
        "collection_failures": collection_failures,
    }
    if (
        context.request.get("keyboard_diagnostic") is True
        and "frontend-probe.json" in files
    ):
        try:
            result["keyboard_source"] = observation_process.docker_inspect_runtime(
                context
            ).get("keyboard_source")
        except (NativeError, OSError, ValueError) as error:
            # A refused live join must not discard completed private files.
            result["keyboard_inspection_failure"] = observation_failures.private_error(
                operation="inspect-keyboard-source",
                error=error,
                operands={"case_id": state.run_id},
            )
    observation_transport.collect_transport_evidence(
        context=context, state=state, pin=pin, files=files, result=result
    )
    if (
        context.request.get("display_backend") == "stock-labwc"
        and any(state.run_id.endswith("-" + name) for name in STOCK_GAME_RECEIPT_CASES)
        and emulator_probe is not None
    ):
        observation_stock_receipts.collect_stock_game_receipt(
            context=context, state=state, pin=pin, probe=emulator_probe, result=result
        )
    if ("startup.json" in selected and "startup.json" not in files) or (
        context.request.get("observe_incomplete") is True
        and not any(name.endswith("-probe.json") and name in files for name in selected)
    ):
        result["startup_observation"] = observation_startup.observe_startup(context)
    return result
