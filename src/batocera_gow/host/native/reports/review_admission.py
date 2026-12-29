"""Recompute saved native reviews without publishing or changing retained evidence."""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.host.native.reports.guest_review import (
    review_mrboom_report,
    review_xemu_report,
    review_xenia_report,
)
from batocera_gow.host.native.reports.matrix_contracts import (
    XEMU_CAPTURES,
    XEMU_CASE,
    XENIA_CAPTURES,
    XENIA_CASE,
)
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.host.native.reports.qualification_identity import case_identity
from batocera_gow.host.native.reports.retired import admit_retired_report
from batocera_gow.host.native.reports.review_originals import (
    NATIVE_REPORT_SCHEMA,
    admit_review_case,
    capture_origins,
    read_review_blobs,
    read_review_stock_inventory,
)
from batocera_gow.host.native.validation.captures import png_identity
from batocera_gow.host.native.validation.exit import MIN_EMULATOR_LIVE_SECONDS
from batocera_gow.host.native.validation.mrboom_evidence import validate_mrboom_evidence
from batocera_gow.host.native.validation.qualification import qualification_observations
from batocera_gow.host.qualification.signatures import (
    NativeObservations,
    Qualification,
    evaluate_qualification,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.integration_cases import resolve_selectors
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract


def _validate_review_mounts(report: dict[str, object], row: dict[str, object]) -> None:
    """Require normal packaged runtime mounts before reviewing original guest bytes."""
    isolation = record(row.get("isolation"))
    mounts = [record(value) for value in sequence(isolation.get("effective_mounts"))]
    allowed = {
        "/home/retro",
        "/run/udev",
        "/home/retro/userdata/roms",
        "/home/retro/userdata/bios",
        "/usr/bin/fake-udev",
        "/usr/nvidia",
    }
    runtime = Path(text(record(report.get("preflight")).get("runtime_local")))
    destinations = [text(mount.get("destination")) for mount in mounts]
    if (
        not mounts
        or not (allowed - {"/usr/nvidia"}).issubset(destinations)
        or len(set(destinations)) != len(destinations)
        or any(
            mount.get("kind")
            != ("volume" if mount.get("destination") == "/usr/nvidia" else "bind")
            or (
                mount.get("destination")
                in (
                    "/home/retro/userdata/roms",
                    "/home/retro/userdata/bios",
                )
                and mount.get("writable") is not False
            )
            for mount in mounts
        )
        or any(
            isolation.get(key) is not True
            for key in (
                "private_pid_ipc_network",
                "default_seccomp",
                "automatic_home_udev",
                "readonly_content",
            )
        )
        or any(
            text(mount.get("destination")) not in allowed
            and not (
                Path(text(mount.get("destination"))).parent == runtime
                and re.fullmatch(
                    r"(?:wayland-[0-9]+|pulse-socket)",
                    Path(text(mount.get("destination"))).name,
                )
            )
            for mount in mounts
        )
    ):
        msg = "Guest review requires normal packaged runtime without source overlays"
        raise NativeError(msg)


def prepare_guest_review(  # noqa: PLR0913 - retained evidence, stock authority and independent review inputs stay explicit.
    report_path: Path,
    stock_inventory: dict[str, object],
    *,
    reviewer: str,
    name: str,
    judgments: dict[str, object],
    project_root: Path,
    read_current: Callable[[Path], dict[str, object]],
) -> tuple[dict[str, object], dict[str, bytes], Qualification, NativeObservations]:
    """Replay the maintained native reducer before accepting independent review."""
    report = record(json.loads(read_private_artifact(report_path)))
    admit_review_case(report_path, report, read_current=read_current)
    blobs = read_review_blobs(report_path, report)
    rows = [
        record(value)
        for value in sequence(report.get("cases"))
        if record(value).get("legacy_name", record(value).get("name")) == name
    ]
    if report.get("schema") not in (1, 3) or len(rows) != 1:
        msg = "Guest review requires exactly one selected native case"
        raise NativeError(msg)
    row = rows[0]
    _validate_review_mounts(report, row)
    probe = record(json.loads(blobs[name + "-emulator-probe.json"]))
    if (
        probe if report.get("schema") == NATIVE_REPORT_SCHEMA else sanitize(probe)
    ) != row.get("report"):
        msg = "Guest final probe differs from persisted native summary"
        raise NativeError(msg)
    selected = record(json.loads(blobs[name + "-selection.json"]))
    if (
        selected.get("schema") != 1
        or selected.get("system") != probe.get("system")
        or selected.get("identity") != record(probe.get("media")).get("identity")
    ):
        msg = "Guest retained selection differs from observed media identity"
        raise NativeError(msg)
    selection = ImageSelection.from_record(report)
    if name == XEMU_CASE and selection.display_backend != "stock-labwc":
        msg = "Xemu selected-guest review requires selected44 native evidence"
        raise NativeError(msg)
    mode = record(report.get("requested_mode"))
    width, height = mode.get("width"), mode.get("height")
    refresh = mode.get("refresh")
    if type(width) is not int or type(height) is not int or type(refresh) is not int:
        msg = "Reviewed native producer geometry is missing"
        raise NativeError(msg)
    captures = XENIA_CAPTURES if name == XENIA_CASE else XEMU_CAPTURES
    if any(
        png_identity(blobs[name + "-" + capture]) != (width, height)
        for capture in captures
    ):
        msg = "Guest reviewed frames differ from native producer geometry"
        raise NativeError(msg)
    config = NativeConfig(
        image=text(report.get("image")),
        source=text(report.get("source")),
        stock_sha256=text(report.get("stock_sha256")),
        roots=None,
        inventory=stock_inventory,
        render_node=text(report.get("render_node")),
        video_caps=text(report.get("video_caps")),
        selectors=(
            next(
                case.id
                for case in resolve_selectors(("all",))
                if case.legacy_name == name and case.control == "none"
            ),
        ),
        project_root=project_root,
        image_selection=selection,
        build_id=text(report.get("build_id")),
        target_kind="ssh",
        target="retained-review",
        target_identity=None,
        retained_review=True,
        catalog=load_catalog(
            project_root
            / "tests/assets/media"
            / StockContract(selection).catalog_asset,
            selection=selection,
        ),
        requested_mode=ProducerMode(width=width, height=height, refresh=refresh),
    )
    case = NativeCase(
        name=name,
        case_id="",
        token="",
        payload={},
        runner={},
        report=probe,
        captures={name: name for name in blobs},
        evidence_directory=report_path.parent
        / (
            Path()
            if report.get("schema") == 1
            else Path(text(row.get("artifact_directory")))
        ),
        cleanup=record(row.get("cleanup")),
        stock_game_stop_receipt=(
            record(json.loads(blobs[name + "-stock-game-stop-receipt.json"]))
            if selection.display_backend == "stock-labwc"
            else None
        ),
    )
    admit_report(case=case, settings=config, directory=report_path.parent)
    observations = qualification_observations(case)
    review = review_xenia_report if name == XENIA_CASE else review_xemu_report
    reviewed = review(
        report=report,
        reviewer=reviewer,
        judgments=judgments,
        artifacts={name: name for name in blobs},
    )
    reviewed["original_report_path"] = "original-report.json"
    qualified = evaluate_qualification(
        identity=case_identity(
            name=name,
            probe=probe,
            image=config.image,
            selection=selection,
            build_id=config.build_id,
        ),
        previous=Qualification("unqualified", None),
        observations=observations,
        use_authorized=True,
        distributed=False,
        distribution_cleared=False,
    )
    if qualified.status != "qualified":
        msg = "Reviewed guest evidence does not qualify"
        raise NativeError(msg)
    return reviewed, blobs, qualified, observations


def prepare_mrboom_review(
    report_path: Path,
    stock_inventory: dict[str, object],
    *,
    reviewer: str,
    accepted: Sequence[str],
    read_current: Callable[[Path], dict[str, object]],
) -> tuple[dict[str, object], dict[str, bytes]]:
    """Read independent captures and validate machine gates before visual review."""
    original = read_private_artifact(report_path)
    report = record(json.loads(original))
    admit_review_case(report_path, report, read_current=read_current)
    blobs = read_review_blobs(report_path, report)
    artifacts = {name: name for name in blobs}
    probe = record(json.loads(blobs["mrboom-mrboom-emulator-probe.json"]))
    selection = ImageSelection.from_record(report)
    receipt = (
        record(json.loads(blobs["mrboom-mrboom-stock-game-stop-receipt.json"]))
        if selection.display_backend == "stock-labwc"
        else {}
    )
    stock_entries = {path: record(value) for path, value in stock_inventory.items()}
    mode = record(report.get("requested_mode"))
    width, height = mode.get("width"), mode.get("height")
    if not isinstance(width, int) or not isinstance(height, int):
        msg = "Reviewed native producer geometry is missing"
        raise NativeError(msg)
    captures = validate_mrboom_evidence(
        probe,
        receipt,
        stock_inventory=stock_entries,
        geometry=(width, height),
        refresh=number(mode.get("refresh")),
        display=text(report.get("mrboom_display")),
        selection=selection,
    )
    for capture in captures:
        name = "mrboom-mrboom-" + text(capture.get("path"))
        if name not in artifacts:
            msg = "Reviewed MrBoom capture missing from final observer evidence"
            raise NativeError(msg)
    reviewed = review_mrboom_report(
        report, reviewer=reviewer, accepted=accepted, artifacts=artifacts
    )
    reviewed["original_report_path"] = "original-report.json"
    return reviewed, blobs


def mrboom_review_qualification(
    report: dict[str, object], probe: dict[str, object]
) -> tuple[Qualification, NativeObservations]:
    """Recompute the exact-image qualification from validated retained observations."""
    transition = record(probe.get("transition"))
    chord = record(probe.get("chord"))
    cleanup = record(probe.get("cleanup"))
    observations = NativeObservations(
        stock_launch_display=all(
            record(transition.get("stock_launch_display")).get(key) is True
            for key in ("rendered_content", "live")
        ),
        live_before_chord=number(transition.get("live_before_chord_seconds"))
        >= MIN_EMULATOR_LIVE_SECONDS,
        native_guide_start=(
            transition.get("native_guide_start") is True
            and chord.get("pressed") is True
            and chord.get("released") is True
        ),
        same_emulator_exited=transition.get("same_emulator_exited") is True,
        launcher_completed=transition.get("launcher_code") == 0,
        native_device_consumed=(
            record(probe.get("native_device_consumption")).get("status") == "passed"
        ),
        stock_integrity=record(probe.get("stock_integrity")).get("unchanged") is True,
        evidence_retained=True,
        cleanup_complete=(
            cleanup.get("status") == "passed"
            and cleanup.get("forced_emulator_teardown") is False
            and transition.get("forced_teardown") is False
        ),
    )
    qualified = evaluate_qualification(
        identity=case_identity(
            name="mrboom-mrboom",
            probe=probe,
            image=text(report.get("image")),
            selection=ImageSelection.from_record(report),
            build_id=text(report.get("build_id")),
        ),
        previous=Qualification("unqualified", None),
        observations=observations,
        use_authorized=True,
        distributed=False,
        distribution_cleared=False,
    )
    if qualified.status != "qualified":
        msg = "Reviewed MrBoom evidence does not qualify"
        raise NativeError(msg)
    return qualified, observations


def consume_native_review(
    report_path: Path,
    reviewed_path: Path,
    stock_manifest: Path,
    *,
    project_root: Path | None = None,
    read_current: Callable[[Path], dict[str, object]],
) -> dict[str, object]:
    """Revalidate a review against exact original bytes and every retained proof.

    This read-only operation neither replays a case nor publishes another review.
    Only the explicitly reviewed visual disposition may differ from raw evidence.
    Xenia requires an explicit project root for its selected stock catalog.
    """
    return validate_retained_review(
        report_path=report_path,
        reviewed_path=reviewed_path,
        stock_inventory=read_review_stock_inventory(stock_manifest),
        project_root=project_root,
        read_current=read_current,
    )


def validate_retained_review(
    *,
    report_path: Path,
    reviewed_path: Path,
    stock_inventory: dict[str, object],
    project_root: Path | None,
    read_current: Callable[[Path], dict[str, object]],
) -> dict[str, object]:
    """Recompute a saved review against the already selected stock inventory.

    A report consumer may supply its own reader to keep nested validation in the
    same saved-run traversal. This operation never publishes or replays a case.
    """
    reviewed = record(json.loads(read_private_artifact(reviewed_path)))
    if reviewed.get("schema") == NATIVE_REPORT_SCHEMA:
        context = record(
            json.loads(read_private_artifact(reviewed_path.parent / "run-context.json"))
        )
        retired = admit_retired_report(
            path=reviewed_path, report=reviewed, context=context
        )
        if retired is not None:
            reader = read_current
            if reader(reviewed_path) != retired or read_private_artifact(
                reviewed_path.parent / "original-report.json"
            ) != read_private_artifact(report_path):
                message = (
                    "Retired native review differs from its exact original approval"
                )
                raise NativeError(message)
            return retired
    visual = record(reviewed.get("visual_acceptance"))
    name = text(visual.get("case"))
    if name in (XENIA_CASE, XEMU_CASE):
        if project_root is None:
            msg = "Guest review consumption requires an explicit project root"
            raise NativeError(msg)
        expected, blobs, qualified, observations = prepare_guest_review(
            report_path=report_path,
            stock_inventory=stock_inventory,
            name=name,
            reviewer=text(visual.get("reviewer")),
            judgments=record(visual.get("judgments")),
            project_root=project_root,
            read_current=read_current,
        )
    elif name == "mrboom-mrboom":
        expected, blobs = prepare_mrboom_review(
            report_path=report_path,
            stock_inventory=stock_inventory,
            reviewer=text(visual.get("reviewer")),
            accepted=tuple(record(visual.get("judgments"))),
            read_current=read_current,
        )
        probe = record(json.loads(blobs[name + "-emulator-probe.json"]))
        qualified, observations = mrboom_review_qualification(expected, probe)
    else:
        msg = "Unknown native visual review case"
        raise NativeError(msg)
    if (
        reviewed != expected
        or read_private_artifact(reviewed_path.parent / "original-report.json")
        != read_private_artifact(report_path)
        or any(
            read_private_artifact(
                reviewed_path.parent / capture_origins(expected)[name]
            )
            != data
            for name, data in blobs.items()
        )
    ):
        msg = "Reviewed result differs from its original native evidence"
        raise NativeError(msg)
    proof = record(
        json.loads(
            read_private_artifact(reviewed_path.parent / (name + "-qualification.json"))
        )
    )
    if (
        proof.get("schema") != 1
        or proof.get("report") != "report.json"
        or proof.get("qualification") != json.loads(json.dumps(asdict(qualified)))
        or proof.get("observations") != asdict(observations)
    ):
        msg = "Reviewed qualification proof changed"
        raise NativeError(msg)
    return reviewed
