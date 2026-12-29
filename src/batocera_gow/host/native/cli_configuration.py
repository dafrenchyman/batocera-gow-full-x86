"""Resolve native command settings and bind the selected immutable build."""

import json
import os
import re
from pathlib import Path

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.common import docker_command
from batocera_gow.host.native.cli_arguments import IntegrationArguments
from batocera_gow.host.native.configuration import Budgets, NativeConfig
from batocera_gow.host.native.delivery.archive import (
    IMAGE_BYTE_CEILING,
    image_byte_limit,
)
from batocera_gow.host.native.inventory import load_integrity
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.reports.replay import load_replay
from batocera_gow.host.native.transport import local as local_transport
from batocera_gow.host.native.transport.delivered import DeliveredTransport
from batocera_gow.host.native.transport.sources import checked_source
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
    get_case,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection, profile_selection
from batocera_gow.runtime.stock_contract import StockContract


class NoApplicableCasesError(NativeError):
    """Every resolved case is inapplicable to the selected image."""


def require_cli_applicability(
    *,
    selection: ImageSelection,
    definitions: tuple[CaseDefinition, ...],
) -> None:
    """Refuse recipes inapplicable to the explicit or actually selected image."""
    if not any(case.applicable(selection) for case in definitions):
        message = "No applicable integration cases for the selected image"
        raise NoApplicableCasesError(message)


def cli_settings(args: IntegrationArguments) -> HostSettings:
    """Snapshot selected settings once, without target or selected-build effects."""
    supplied = {
        "SSH_TARGET": args.ssh_target,
        "SSH_IDENTITY_FILE": args.ssh_identity_file,
        "BUILD_MANIFEST": args.build_manifest,
        "STOCK_MANIFEST": args.stock_manifest,
        "RUNTIME_ROOT": args.runtime_root,
        "IMAGE_BYTE_LIMIT": args.image_byte_limit,
        "RENDER_NODE": args.render_node,
        "VIDEO_CAPS": args.video_caps,
        "WOLF_CONTAINER": args.wolf_container,
        "API_SOCKET": args.api_socket,
        "HOST_ROOT": args.host_root,
        "LOCAL_ROOT": args.local_root,
        "PROFILE": args.profile,
        "UID": args.uid,
        "OUTPUT": args.output,
        "GID": args.gid,
    }
    overrides = {
        "BATOCERA_GOW_" + key: str(value)
        for key, value in supplied.items()
        if value is not None
    }
    if args.infrastructure_container is not None:
        overrides["BATOCERA_GOW_INFRASTRUCTURE_CONTAINERS"] = " ".join(
            args.infrastructure_container
        )
    return HostSettings.resolve(env_file=args.env_file, overrides=overrides)


def resolve_cli_settings(
    args: IntegrationArguments, settings: HostSettings
) -> tuple[SSHConfig | None, ContentRoots | None]:
    """Validate exact effect authorization and native inputs from one snapshot."""
    args.host_root = settings.get("BATOCERA_GOW_HOST_ROOT", "/etc/wolf")
    args.local_root = settings.get("BATOCERA_GOW_LOCAL_ROOT", "/etc/wolf")
    args.wolf_container = settings.get("BATOCERA_GOW_WOLF_CONTAINER", "wolf")
    args.api_socket = settings.get("BATOCERA_GOW_API_SOCKET", "/var/run/wolf/wolf.sock")
    args.profile = settings.get("BATOCERA_GOW_PROFILE", "user")
    args.uid = int(settings.get("BATOCERA_GOW_UID", "1000") or "")
    args.gid = int(settings.get("BATOCERA_GOW_GID", "1000") or "")
    args.render_node = settings.get("BATOCERA_GOW_RENDER_NODE")
    args.video_caps = settings.get("BATOCERA_GOW_VIDEO_CAPS")
    args.infrastructure_container = (
        settings.get("BATOCERA_GOW_INFRASTRUCTURE_CONTAINERS") or ""
    ).split()
    build_value = settings.get("BATOCERA_GOW_BUILD_MANIFEST")
    stock_value = settings.get("BATOCERA_GOW_STOCK_MANIFEST")
    args.build_manifest = (
        Path(build_value)
        if build_value
        else args.project_root / "output/gow-full-x86/build-manifest.json"
    )
    evidence = evidence_directory(args.project_root, args.build_manifest)
    args.stock_manifest = (
        Path(stock_value) if stock_value else evidence / "stock-manifest.json"
    )
    runtime_value = settings.get("BATOCERA_GOW_RUNTIME_ROOT")
    args.runtime_root = Path(runtime_value) if runtime_value else evidence / "runtime"
    args.output = Path(
        settings.get("BATOCERA_GOW_OUTPUT")
        or args.project_root / "output/diagnostics/integration"
    )
    ssh = settings.ssh() if args.target == "ssh" else None
    if (
        args.target == "local"
        and re.fullmatch(
            r"/tmp/gow-native-[a-f0-9]{32}",  # noqa: S108 - validates an explicit private-root contract, never allocates a shared temporary path.
            args.host_root or "",
        )
        is None
    ):
        message = (
            "Local execution requires an explicit fresh /tmp/gow-native-<32hex> root"
        )
        raise NativeError(message)
    if (
        ssh.target if ssh is not None else "local"
    ) != args.native_authorized_target or args.host_root != args.native_authorized_root:
        msg = "Explicit exact target/resource authorization is required"
        raise NativeError(msg)
    if os.environ.get("PYTEST_XDIST_WORKER"):
        msg = "Native execution refuses parallel pytest workers"
        raise NativeError(msg)
    if args.build_manifest is None or args.stock_manifest is None:
        message = "Selected build and stock manifests are required"
        raise NativeError(message)
    selected_build = record(json.loads(args.build_manifest.read_text(encoding="utf-8")))
    selected_image = ImageSelection.from_record(selected_build)
    session_required = any(
        definition.applicable(selected_image)
        and definition.adapter != "device-free-system"
        for definition in resolve_selectors(args.selectors)
    )
    roots = (
        ContentRoots.from_environment(settings.values)
        if session_required
        and (
            settings.get("BATOCERA_GOW_ROMS_ROOT")
            or settings.get("BATOCERA_GOW_BIOS_ROOT")
        )
        else None
    )
    if session_required and (args.render_node is None or args.video_caps is None):
        message = "Selected session cases require installed render-node/video-caps"
        raise NativeError(message)
    return ssh, roots


def _cli_selections(
    *,
    args: IntegrationArguments,
    definitions: tuple[CaseDefinition, ...],
    image_selection: ImageSelection,
) -> tuple[
    dict[str, object] | None,
    dict[str, dict[str, object]],
    dict[str, dict[str, object]],
]:
    """Admit explicit reproduction and replay inputs for the selected inventory."""
    if args.replay_from is not None and (
        args.reproduce_selection is not None or args.case_selection
    ):
        message = "replay-conflicting-explicit-inputs"
        raise NativeError(message)
    if (
        args.reproduce_selection is not None
        and sum(
            definition.probe == "emulator" and definition.applicable(image_selection)
            for definition in definitions
        )
        != 1
    ):
        message = "replay-ambiguous-global-selection"
        raise NativeError(message)
    selection = (
        read_reproduction_record(args.reproduce_selection)
        if args.reproduce_selection is not None
        else None
    )
    case_selections: dict[str, dict[str, object]] = {}
    replay_origins: dict[str, dict[str, object]] = {}
    if args.replay_from is not None:
        replay_inputs = load_replay(
            path=args.replay_from, definitions=definitions, selection=image_selection
        )
        case_selections.update(
            {name: replay.requested for name, replay in replay_inputs.items()}
        )
        replay_origins.update(
            {name: replay.private_record() for name, replay in replay_inputs.items()}
        )
    for argument in args.case_selection:
        name, separator, filename = argument.partition("=")
        definition = get_case(name)
        if definition.probe != "emulator":
            message = "Replay selection requires an exact emulator case"
            raise NativeError(message)
        if definition.id not in {selected.id for selected in definitions}:
            message = "Replay input does not belong to a selected case"
            raise NativeError(message)
        if not separator or not filename or name in case_selections:
            msg = "Per-case reproduction must be a unique CASE=RECORD"
            raise NativeError(msg)
        case_selections[name] = read_reproduction_record(Path(filename))
    return selection, case_selections, replay_origins


def cli_configuration(
    args: IntegrationArguments,
    budgets: Budgets,
    roots: ContentRoots | None,
    settings: HostSettings,
) -> tuple[NativeConfig, BuildSnapshot, dict[str, dict[str, object]]]:
    """Bind explicit CLI inputs to the successful immutable local build snapshot."""
    if (
        args.build_manifest is None
        or args.stock_manifest is None
        or args.host_root is None
        or args.uid is None
        or args.gid is None
        or args.infrastructure_container is None
    ):
        message = "Native CLI settings must be resolved before build assembly"
        raise NativeError(message)
    debug = "1" if args.debug == "on" else "0"
    runtime = (
        args.runtime_root
        or evidence_directory(args.project_root, args.build_manifest) / "runtime"
    )
    snapshot = BuildSnapshot.verify(
        args.project_root,
        args.build_manifest,
        runtime,
        DockerImages(docker_command(settings.values)),
    )
    image, source, stock, inventory = load_integrity(
        args.build_manifest, args.stock_manifest, tuple(args.selectors)
    )
    build_record = record(json.loads(args.build_manifest.read_text(encoding="utf-8")))
    if image != snapshot.image or build_record.get("build_id") != snapshot.build_id:
        msg = "Selected build record changed while preparing native configuration"
        raise NativeError(msg)
    image_selection = ImageSelection.from_record(build_record)
    if (
        args.image_profile is not None
        and profile_selection(args.image_profile) != image_selection
    ):
        msg = "Explicit image profile differs from selected build"
        raise NativeError(msg)
    definitions = resolve_selectors(args.selectors)
    require_cli_applicability(selection=image_selection, definitions=definitions)
    selection, case_selections, replay_origins = _cli_selections(
        args=args, definitions=definitions, image_selection=image_selection
    )
    config = NativeConfig(
        image=image,
        source=source,
        stock_sha256=stock,
        roots=roots,
        target_kind=args.target,
        target=settings.ssh().target if args.target == "ssh" else "local",
        target_identity=_local_identity() if args.target == "local" else None,
        inventory=inventory,
        render_node=args.render_node,
        video_caps=args.video_caps,
        infrastructure=tuple(args.infrastructure_container),
        host_root=args.host_root,
        local_root=args.local_root,
        wolf_container=args.wolf_container,
        api_socket=args.api_socket,
        profile=args.profile,
        uid=args.uid,
        gid=args.gid,
        selectors=tuple(args.selectors),
        budgets=budgets,
        selection=selection,
        case_selections=case_selections,
        debug=debug,
        replay_origins=replay_origins,
        execution_mode=args.mode,
        image_byte_limit=image_byte_limit(
            args.image_byte_limit
            if args.image_byte_limit is not None
            else int(
                settings.get("BATOCERA_GOW_IMAGE_BYTE_LIMIT", str(IMAGE_BYTE_CEILING))
                or ""
            )
        ),
        project_root=args.project_root,
        image_selection=image_selection,
        build_id=text(build_record.get("build_id")),
        session_required=any(
            definition.applicable(image_selection)
            and definition.adapter != "device-free-system"
            for definition in resolve_selectors(args.selectors)
        ),
        catalog=load_catalog(
            args.project_root
            / "tests/assets/media"
            / StockContract(image_selection).catalog_asset,
            selection=image_selection,
        ),
    )
    return config, snapshot, case_selections


def _local_identity() -> dict[str, str]:
    """Observe this local machine without importing coordinator dependencies."""
    return local_transport.local_target_identity()


def cli_transport(ssh: SSHConfig | None) -> DeliveredTransport:
    """Choose only the configured SSH or fixed local checked helper."""
    payload = checked_source("remote_payload/native/request.py")
    if ssh is not None:
        return SSHTransport(ssh, payload)
    return local_transport.LocalTransport(payload)
