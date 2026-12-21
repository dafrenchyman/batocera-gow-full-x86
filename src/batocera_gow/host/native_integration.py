# pyright: reportImportCycles=false
# CLI imports NativeSession/LocalTransport and Coordinator imports its system
# adapter only at invocation, after their shared native definitions initialize.
"""Opt-in native frontend, receiver and selected stock-emulator verification.

Host tests inject transport and clock at the lifecycle boundary. Actual native
runs deliver native_remote.py unchanged to sudo Python over stdin, without an
installed helper or saved private request.
"""

import argparse
import base64
import binascii
import errno
import json
import os
import re
import shlex
import signal
import stat
import struct
import sys
import time
import uuid
import zlib
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import asdict, dataclass, field, replace
from importlib.resources import files
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol, cast

from batocera_gow.host.audio_health import (
    AudioObservationError,
    PulseRoutePresentError,
    PulseSample,
    require_absent_pulse_route,
    require_inspected_pulse_route,
    require_pulse_case_preservation,
    require_running_pulse_route,
    require_service_health,
)
from batocera_gow.host.common import docker_command
from batocera_gow.host.development_snapshot import validate_development_mounts
from batocera_gow.host.execution_context import observe as observe_host_context
from batocera_gow.host.integration_results import (
    RunContext,
    admit_launcher_refusal,
    admit_source_log_containment,
    admit_source_log_settlement,
    aggregate_status,
    failure_record,
    reduce_case,
)
from batocera_gow.host.integration_retention import (
    DiagnosticEvidenceExpiredError,
    RetentionPolicy,
    RetirementIncompleteError,
    admit_retired_report,
    preview_retention,
    protect_evidence,
    refuse_new_review,
    review_artifacts,
    workflow_retention,
)
from batocera_gow.host.media_qualification import (
    CaseIdentity,
    NativeObservations,
    Qualification,
    evaluate_qualification,
)
from batocera_gow.host.native_artifacts import (
    Artifacts,
    read_private_artifact,
    retain_emergency_failure,
)
from batocera_gow.host.native_delivery import deliver_image
from batocera_gow.host.native_freshness import (
    BuildSnapshot,
    DockerImages,
    LocalImages,
    stock_inspection_scope,
)
from batocera_gow.host.native_image_archive import IMAGE_BYTE_CEILING, image_byte_limit
from batocera_gow.host.native_matrix import (
    CONTEXT_FIELDS,
    MRBOOM_CAPTURES,
    NO_MEDIA,
    XEMU_CAPTURES,
    XEMU_CASE,
    XENIA_CAPTURES,
    XENIA_CASE,
    QualifiedInput,
    advertised_coverage,
    aggregate_regression,
    case_identity,
    outcome_counts,
    review_mrboom_report,
    review_xemu_report,
    review_xenia_report,
    validate_legacy_stock_completion,
    validate_mrboom_evidence,
    validate_native_final_route,
    validate_stock_game_stop,
    visual_cases,
)
from batocera_gow.host.native_remote import (
    EMULATOR_BOUNDARY_FILES,
    MAX_TRANSPORT_STDERR_BYTES,
    STOCK_GAME_RECEIPT_CASES,
    TRANSPORT_STDERR_FILES,
    XENIA_WINEBUS_EVIDENCE,
    InspectionError,
    NativeError,
    StorageAdmissionError,
    number,
    operation_failure,
    record,
    required_stock_game_receipt_phases,
    sequence,
    startup_observation,
    text,
    text_number,
)
from batocera_gow.host.native_replay import load_replay
from batocera_gow.host.native_request import (
    MAX_RECOVERY_TIMEOUT_SECONDS,
    Exchange,
    RecoveryDeadline,
    RequestError,
    exchange,
    sample,
)
from batocera_gow.host.native_transport import (
    validate_duckstation_provider,
    validate_native_transport,
)
from batocera_gow.host.output_retention import evidence_directory
from batocera_gow.host.qualification_checks import (
    retained_parent_input,
)
from batocera_gow.host.renderer_provider_observation import (
    ObservationResult,
    ProviderCommandTransport,
    ProviderObservation,
    ProviderObservationError,
)
from batocera_gow.host.renderer_provider_remote import PROVIDER_UNAVAILABLE_REASONS
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA, PRESERVATION_SCHEMA
from batocera_gow.runtime.diagnostics.renderer_provider_contract import ProviderError
from batocera_gow.runtime.diagnostics.xenia import observed_input
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    RECEIVER_CASES,
    CaseDefinition,
    admit_manifest_case,
    get_case,
    native_session_command,
    resolve_selectors,
)
from batocera_gow.runtime.integration_logs import SOURCE_LOG_BYTES, SOURCE_LOG_ROOT
from batocera_gow.runtime.media_catalog import (
    DUCKSTATION_PACKAGE_SOURCE,
    EMULATOR_CASES,
    XEMU_HDD_USE,
    XEMU_PACKAGE_SOURCE,
    Catalog,
    EmulatorCase,
    emulator_case,
    load_catalog,
)
from batocera_gow.runtime.mounted_media import (
    XISO_SECTOR_SIZE,
    XISO_VOLUME_OFFSET,
    ContentRoots,
    EffectiveMount,
    MediaError,
)
from batocera_gow.runtime.native_transport_diagnostic import TRANSPORT_CASES
from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection, profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from batocera_gow.runtime.xenia_install import selected_canary_command

if TYPE_CHECKING:
    from batocera_gow.host.cleanup import WorkflowCleanup
    from batocera_gow.host.native_preparation import NativeSession

UINT32_MAX = (1 << 32) - 1
DEVICE_ID_FIELDS = 2
INODE_ID_FIELDS = 3
BIOS_REGION_PATH_FIELDS = 2
INPUT_DEVICE_MAJOR = 13
SECCOMP_FILTER = 2
MIN_EMULATOR_LIVE_SECONDS = 2
MAX_GAMEPADS = 64
PNG_SIGNATURE_SIZE = 8
PNG_HEADER_SIZE = 13
MAX_CAPTURE_DIMENSION = 8192
MAX_STARTUP_OBSERVATIONS = 16
FRONTEND_RECEIVER_CASES = ("frontend", "receivers")
STOCK_DBUS_PAIR_FIELDS = 2
KEYBOARD_EVENT_FIELDS = 3
KEYBOARD_LIVE_PHASES = 3
KEYBOARD_AFTER_CAPTURES = 2
KEYBOARD_FINAL_CREATORS = 2
KEY_SPACE = 57
MAX_TRANSPORT_PROOF_BYTES = 65536
MAX_TRANSPORT_PUBLICATIONS = 11
_NATIVE_REPORT_SCHEMA = 3
_MAX_RETENTION_RESOURCES = 1024
_XEMU_CONFIG_PATH = "/userdata/system/configs/xemu/xemu.toml"

EMULATOR_CONTROLS = (
    "none",
    "withhold-readiness",
    "withhold-chord",
    "wrong-window",
    "pre-chord-death",
    "launcher-error",
    "early-native-exit",
)
ENTRYPOINT = [
    "/usr/bin/python3",
    "/opt/gow-full-x86/startup.py",
    "--",
    "/opt/gow-full-x86/entrypoint.sh",
]
LIMITS = [
    (
        "Discovery polling has a detection race; it is not atomic server reservation "
        "or strict shared-kernel input isolation."
    ),
    (
        "Exact local image preflight does not disable stock Wolf's automatic-pull "
        "fallback after concurrent external image removal."
    ),
    (
        "Synthetic server input and authenticated server pixels do not prove physical "
        "Moonlight forwarding, decoded client video or heard audio."
    ),
    (
        "Gameplay and other shortcuts remain untested; MrBoom menus require explicit "
        "review. Smoke is not the full selected-release gate; graceful source removal "
        "is not abrupt crash-recovery proof."
    ),
    (
        "Observed shortcut exit does not qualify graceful shutdown, save persistence "
        "or frontend recovery; stock-log classification is diagnostic only."
    ),
    (
        "A dispatched create without observed running owned container has no "
        "qualified finite cancellation barrier; unresolved state is retained."
    ),
    (
        "Missing-startup diagnostics add read-only observation latency; "
        "a later success does not establish that a timing-sensitive startup "
        "failure is repaired."
    ),
]


def proc_ids_match(value: object, expected: int) -> bool:
    """Accept exactly four proc UID/GID IDs separated by ASCII spaces or tabs."""
    return (
        isinstance(value, str)
        and re.fullmatch(r"[ \t]*[0-9]+(?:[ \t]+[0-9]+){3}[ \t]*", value) is not None
        and all(int(identifier) == expected for identifier in value.split())
    )


class Transport(Protocol):
    """The bounded delivered-request seam, not a deployment client."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return a validated response or fail without echoing private bytes."""
        ...


class Clock(Protocol):
    """Monotonic scheduling injected for deterministic boundary tests."""

    def now(self) -> float:
        """Return monotonic seconds."""
        ...

    def sleep(self, seconds: float) -> None:
        """Advance or wait without exceeding the caller's remaining budget."""
        ...


class SystemClock:
    """The real entrypoint's monotonic clock."""

    def now(self) -> float:
        """Return monotonic seconds."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        """Wait a bounded observation interval, never retry an assertion."""
        time.sleep(seconds)


class DeliveredTransport(ABC):
    """One checked request protocol shared by SSH and fixed local delivery."""

    def __init__(self) -> None:
        """Start with no borrowed process exchange or inferred target authority."""
        self.last_exchange: Exchange | None = None

    @abstractmethod
    def observation_command(self) -> list[str]:
        """Require a concrete checked-helper command from the target transport."""
        raise NotImplementedError

    def control_prefix(self) -> bytes:
        """Return checked source framing, empty for the fixed local loader."""
        return b""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Require a bounded payload, actual child exit, both EOFs and settlement."""
        return self._request(value, timeout)

    def request_before(
        self, value: dict[str, object], deadline: RecoveryDeadline
    ) -> dict[str, object]:
        """Use only the remaining recovery budget for the helper and settlement."""
        self.last_exchange = None
        return self._request(
            value={**value, "timeout": deadline.helper_timeout()},
            timeout=deadline.remaining(),
            recovery_deadline=deadline,
        )

    def _request(
        self,
        value: dict[str, object],
        timeout: float,
        *,
        recovery_deadline: RecoveryDeadline | None = None,
    ) -> dict[str, object]:
        self.last_exchange = None
        try:
            result = exchange(
                command=self.observation_command(),
                payload=self.control_prefix() + json.dumps(value).encode("utf-8"),
                timeout=timeout,
                recovery_deadline=recovery_deadline,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            raise
        try:
            response = record(json.loads(result.stdout))
        except (ValueError, NativeError) as error:
            retained = Exchange(
                stdout=sample(result.stdout),
                stderr=result.stderr,
                facts={**result.facts, "control_lost": True},
            )
            self.last_exchange = retained
            message = "Missing or malformed delivered-helper response"
            raise RequestError(message, retained) from error
        result = Exchange(
            stdout=sample(result.stdout),
            stderr=result.stderr,
            facts={**result.facts, "payload_received": True},
        )
        self.last_exchange = result
        if result.facts.get("returncode") != 0 or response.get("ok") is not True:
            if "storage_failure" in response:
                message = "Native storage admission refused"
                raise StorageAdmissionError(
                    message,
                    record(response["storage_failure"]),
                )
            if value.get("action") == "integrity" and response.get("ok") is False:
                try:
                    failure = InspectionError(
                        record(response.get("inspection_failure"))
                    )
                except NativeError:
                    pass
                else:
                    raise failure
            if "operation_failure" in response:
                failure_details = operation_failure(response["operation_failure"])
                description = (
                    text(failure_details["category"])
                    + "/"
                    + text(failure_details["code"])
                )
                if failure_details["errno"] is not None:
                    description += " errno=" + str(failure_details["errno"])
                raise RequestError(
                    "Native operation failed closed: " + description,
                    result,
                    record(response.get("private_failure", {})),
                )
            message = "Native operation failed closed"
            raise RequestError(
                message,
                result,
                record(response.get("private_failure", {})),
            )
        return record(response.get("result"))

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Deliver one admitted exact local image through maintained SSH framing."""
        if not isinstance(images, DockerImages):
            message = "Continuous delivery requires the configured local Docker owner"
            raise NativeError(message)
        return deliver_image(
            producer=[*images.command, "image", "save", text(value.get("image"))],
            receiver=self.observation_command(),
            request=value,
            timeout=timeout,
            control_prefix=self.control_prefix(),
        )


class SSHTransport(DeliveredTransport):
    """Deliver maintained modules through the configured exact SSH boundary."""

    target_kind = "ssh"
    target_identity = None

    def __init__(self, config: SSHConfig, payload: str) -> None:
        """Borrow validated SSH settings and checked sources, never request code."""
        super().__init__()
        self.config = config
        self.target = config.target
        self.payload = payload
        resources = files("batocera_gow.host")
        runtime = files("batocera_gow.runtime")
        bundle = {
            "helper": payload,
            "qualification_process": resources.joinpath(
                "qualification_process.py"
            ).read_text(encoding="utf-8"),
            "parent_input_remote": resources.joinpath(
                "parent_input_remote.py"
            ).read_text(encoding="utf-8"),
            "development_remote": resources.joinpath("development_remote.py").read_text(
                encoding="utf-8"
            ),
            "audio_health": resources.joinpath("audio_health.py").read_text(
                encoding="utf-8"
            ),
            "native_image_archive": resources.joinpath(
                "native_image_archive.py"
            ).read_text(encoding="utf-8"),
            "output_references": resources.joinpath("output_references.py").read_text(
                encoding="utf-8"
            ),
            "cleanup_target": resources.joinpath("cleanup_target.py").read_text(
                encoding="utf-8"
            ),
            "selection": runtime.joinpath("selection.py").read_text(encoding="utf-8"),
            "integration_cases": runtime.joinpath("integration_cases.py").read_text(
                encoding="utf-8"
            ),
            "renderer_provider_contract": files("batocera_gow.runtime.diagnostics")
            .joinpath("renderer_provider_contract.py")
            .read_text(encoding="utf-8"),
            "renderer_provider": files("batocera_gow.runtime.diagnostics")
            .joinpath("renderer_provider.py")
            .read_text(encoding="utf-8"),
            "renderer_provider_remote": resources.joinpath(
                "renderer_provider_remote.py"
            ).read_text(encoding="utf-8"),
        }
        encoded = base64.b64encode(zlib.compress(json.dumps(bundle).encode("utf-8")))
        if len(encoded) + 1 > 4 * 1024**2:
            message = "Checked native source frame exceeds its finite bound"
            raise NativeError(message)
        self.source_frame = b"GOWSRC1\n" + len(encoded).to_bytes(4, "big") + encoded
        loader = resources.joinpath("native_payload.py").read_text(encoding="utf-8")
        self.remote_command = (
            "sudo -n python3 -I -B -c " + shlex.quote(loader) + " --stdin-bundle"
        )

    def observation_command(self) -> list[str]:
        """Use the same checked SSH loader for requests and owned observers."""
        return [*self.config.argv(), self.remote_command]

    def control_prefix(self) -> bytes:
        """Deliver checked modules on stdin before private control/image bytes."""
        return self.source_frame


@dataclass(frozen=True)
class Budgets:
    """Finite operator-selected seconds, pending native qualification."""

    call: float = 15
    create: float = 30
    startup: float = 120
    scenario: float = 180
    evidence: float = 30
    cleanup: float = 90
    poll: float = 0.5
    lease: float = 10
    invocation: float = 86400

    def __post_init__(self) -> None:
        """Require finite deadlines and leases longer than observation intervals."""
        for value in self.as_dict().values():
            number(value)
        if self.lease <= self.poll or self.call < self.poll:
            msg = "Lease/call budgets must exceed the observation interval"
            raise NativeError(msg)

    def as_dict(self) -> dict[str, float]:
        """Expose selected budgets independently of observed timings."""
        return {
            "call": self.call,
            "create": self.create,
            "startup": self.startup,
            "scenario": self.scenario,
            "evidence": self.evidence,
            "cleanup": self.cleanup,
            "poll": self.poll,
            "lease": self.lease,
            "invocation": self.invocation,
        }


@dataclass(frozen=True)
class NativeConfig:
    """Only settings required for owned native frontend/receiver execution."""

    image: str
    source: str
    stock_sha256: str
    roots: ContentRoots | None
    inventory: dict[str, object]
    render_node: str | None
    video_caps: str | None
    infrastructure: tuple[str, ...] = ()
    host_root: str = "/etc/wolf"
    local_root: str | None = "/etc/wolf"
    wolf_container: str | None = "wolf"
    api_socket: str | None = "/var/run/wolf/wolf.sock"
    profile: str | None = "user"
    uid: int = 1000
    gid: int = 1000
    selectors: tuple[str, ...] = ("frontend/full", "receivers")
    budgets: Budgets = Budgets()
    selection: dict[str, object] | None = None
    negative_control: str = "none"
    case_selections: dict[str, dict[str, object]] = field(default_factory=dict)
    replay_origins: dict[str, dict[str, object]] = field(default_factory=dict)
    qualified_inputs: dict[str, QualifiedInput] = field(default_factory=dict)
    project_root: Path = field(kw_only=True)
    image_selection: ImageSelection = field(kw_only=True)
    build_id: str = field(kw_only=True)
    catalog: Catalog = field(kw_only=True)
    target_kind: str = field(kw_only=True)
    target: str = field(kw_only=True)
    target_identity: Mapping[str, str] | None = field(kw_only=True)
    local_namespace: dict[str, object] | None = field(default=None, kw_only=True)
    receiver_case: str | None = None
    requested_mode: ProducerMode = field(
        default_factory=lambda: ProducerMode(width=1280, height=720, refresh=60)
    )
    frontend_scope: str = field(default="full", kw_only=True)
    mrboom_display: str = field(default="", kw_only=True)
    retained_review: bool = field(default=False, kw_only=True)
    session_required: bool = field(default=True, kw_only=True)
    debug: str = field(default="0", kw_only=True)
    execution_mode: str = field(default="packaged", kw_only=True)
    development_snapshot: str | None = field(default=None, kw_only=True)
    development_mounts: tuple[dict[str, str], ...] = field(default=(), kw_only=True)
    image_byte_limit: int = field(default=IMAGE_BYTE_CEILING, kw_only=True)

    def context_record(self) -> dict[str, object]:
        """Capture exact private cleanup inputs, never an activation grant."""
        return {
            "image": self.image,
            "source": self.source,
            "stock_sha256": self.stock_sha256,
            "build_id": self.build_id,
            "target_kind": self.target_kind,
            "target": self.target,
            "target_identity": dict(self.target_identity)
            if self.target_identity is not None
            else None,
            "local_namespace": self.local_namespace,
            **self.image_selection.record(),
            "inventory": self.inventory,
            "selectors": list(self.selectors),
            "debug": self.debug,
            "execution_mode": self.execution_mode,
            "development_snapshot": self.development_snapshot,
            "development_mounts": list(self.development_mounts),
            "roots": {"roms": self.roots.roms, "bios": self.roots.bios}
            if self.roots is not None
            else None,
            "render_node": self.render_node,
            "video_caps": self.video_caps,
            "host_root": self.host_root,
            "local_root": self.local_root,
            "wolf_container": self.wolf_container,
            "api_socket": self.api_socket,
            "infrastructure": list(self.infrastructure),
            "profile": self.profile,
            "uid": self.uid,
            "gid": self.gid,
            "session_required": self.session_required,
            "image_byte_limit": self.image_byte_limit,
            "catalog": asdict(self.catalog),
            "budgets": self.budgets.as_dict(),
            "project_root": str(self.project_root),
        }

    def _validate_paths(self) -> None:
        """Require canonical literal paths without interpreting source authority."""
        for value in (
            self.host_root,
            self.local_root,
            self.api_socket,
            self.render_node,
        ):
            if value is None:
                continue
            path = Path(value)
            text(value)
            if not path.is_absolute() or str(path) != value or ".." in path.parts:
                msg = "Native paths must be canonical absolute literals"
                raise NativeError(msg)

    def _validate_identity(self) -> None:
        """Require exact build identity, literal paths and non-root execution."""
        if (
            not re.fullmatch(r"sha256:[a-f0-9]{64}", self.image)
            or not re.fullmatch(r"(?:[a-f0-9]{40}|worktree)", self.source)
            or not re.fullmatch(r"[a-f0-9]{64}", self.stock_sha256)
        ):
            msg = "Exact image/source/stock provenance required"
            raise NativeError(msg)
        if re.fullmatch(r"[a-f0-9]{32}", self.build_id) is None:
            msg = "Selected image build ID required"
            raise NativeError(msg)
        if type(self.session_required) is not bool:
            message = "Explicit image or session admission is required"
            raise NativeError(message)
        try:
            image_byte_limit(self.image_byte_limit)
        except ValueError as error:
            message = "Invalid native invocation image byte envelope"
            raise NativeError(message) from error
        if self.session_required and any(
            value is None
            for value in (
                self.local_root,
                self.wolf_container,
                self.api_socket,
                self.profile,
                self.render_node,
                self.video_caps,
            )
        ):
            message = "Session admission requires its real display and Wolf settings"
            raise NativeError(message)
        self._validate_paths()
        if self.uid <= 0 or self.gid <= 0:
            message = "Non-root integration identity required"
            raise NativeError(message)
        if not self.selectors and self.session_required:
            message = "At least one integration selector is required"
            raise NativeError(message)
        required = self.minimum_invocation_seconds(self.selectors)
        if self.budgets.invocation < required:
            message = (
                "Foreground invocation limit cannot fit selected "
                "preparation, cases and settlement"
            )
            raise NativeError(message)

    def minimum_invocation_seconds(self, selectors: Sequence[str]) -> float:
        """Admit serial phase ceilings without extending any scenario deadline."""
        required = 900.0 + 3 * self.budgets.call
        for definition in resolve_selectors(selectors) if selectors else ():
            if not definition.applicable(self.image_selection):
                continue
            required += (
                900.0 + self.budgets.evidence + self.budgets.cleanup
                if definition.adapter == "parent-input"
                else 3 * self.budgets.call
                + self.budgets.create
                + self.budgets.startup
                + self.budgets.scenario
                + self.budgets.evidence
                + self.budgets.cleanup
            )
        return required

    def _validate_matrix_selection(self) -> None:
        """Require declared private replay inputs and paired renderer identity."""
        paired = []
        for identifier, selection in self.case_selections.items():
            definition = get_case(identifier)
            if definition.probe != "emulator":
                message = "Replay selection requires an exact emulator case"
                raise NativeError(message)
            declaration = emulator_case(definition.legacy_name)
            if (
                selection.get("schema") != 1
                or selection.get("system") != declaration.system
            ):
                message = "Per-case reproduction differs from selected backend"
                raise NativeError(message)
            if definition.legacy_name in ("psx-duckstation", "psx-duckstation-vulkan"):
                paired.append(selection)
        if paired and any(selection != paired[0] for selection in paired[1:]):
            message = "Full DuckStation variants require the same selected media"
            raise NativeError(message)

    def _validate_selection(self) -> None:
        """Bind replay and qualified inputs to actual stock declarations."""
        if self.mrboom_display not in ("wayland", "x11"):
            msg = "MrBoom display route must be wayland or x11"
            raise NativeError(msg)
        if (
            self.image_selection.display_backend == "xwayland-openbox"
            and self.mrboom_display != "x11"
        ):
            msg = "Legacy MrBoom requires the selected X11 display route"
            raise NativeError(msg)
        if self.negative_control not in EMULATOR_CONTROLS:
            message = "Unknown emulator refusal control"
            raise NativeError(message)
        selected = [
            case
            for case in resolve_selectors(self.selectors)
            if case.applicable(self.image_selection) and case.probe == "emulator"
        ]
        for definition in selected:
            declaration = emulator_case(definition.legacy_name)
            stock_declaration = self.catalog.system(declaration.system)
            if (
                declaration.backend,
                declaration.core,
            ) not in stock_declaration.backends:
                message = "Implemented case differs from stock declaration"
                raise NativeError(message)
        if self.selection is not None and (
            len(selected) != 1
            or self.selection.get("schema") != 1
            or self.selection.get("system")
            != emulator_case(selected[0].legacy_name).system
        ):
            message = "Reproduction requires one exact selected emulator leaf"
            raise NativeError(message)
        self._validate_matrix_selection()

    def _validate_boundary(self) -> None:
        """Validate explicit packaged paths and infrastructure identities."""
        if any(
            not re.fullmatch(r"[a-f0-9]{64}", value) for value in self.infrastructure
        ):
            msg = "Infrastructure exemptions require exact immutable Docker IDs"
            raise NativeError(msg)
        if self.video_caps is not None:
            text(self.video_caps)
        if self.profile is not None:
            text(self.profile)
        if not self.inventory:
            msg = "Packaged stock inventory required"
            raise NativeError(msg)
        for name, metadata in self.inventory.items():
            path = Path(name)
            if (
                not path.is_absolute()
                or str(path) != name
                or ".." in path.parts
                or not isinstance(metadata, dict)
            ):
                msg = "Canonical packaged paths and metadata records required"
                raise NativeError(msg)
        if self.wolf_container is not None and self.wolf_container.startswith("-"):
            msg = "Wolf container must be an identity, not an option"
            raise NativeError(msg)
        if self.wolf_container is not None:
            text(self.wolf_container)
        if self.receiver_case is not None and self.receiver_case not in RECEIVER_CASES:
            message = "Unknown receiver scenario"
            raise NativeError(message)

    def __post_init__(self) -> None:
        """Reject invalid frozen native configuration before transport effects."""
        debug_value({"GOW_DEBUG": self.debug})
        if (
            self.target_kind not in ("local", "ssh")
            or not self.target
            or (
                self.target_kind == "ssh"
                and (
                    self.target_identity is not None or self.local_namespace is not None
                )
            )
            or (
                self.target_kind == "local"
                and (
                    self.target != "local"
                    or self.target_identity is None
                    or set(self.target_identity) != {"machine_id"}
                    or re.fullmatch(r"[a-f0-9]{32}", self.target_identity["machine_id"])
                    is None
                )
            )
        ):
            message = "Invalid explicit target boundary"
            raise NativeError(message)
        if self.target_identity is not None:
            object.__setattr__(
                self, "target_identity", MappingProxyType(dict(self.target_identity))
            )
        if self.execution_mode not in ("packaged", "development"):
            message = "Unknown integration execution mode"
            raise NativeError(message)
        if self.execution_mode == "packaged" and (
            self.development_snapshot or self.development_mounts
        ):
            message = "Packaged execution refuses development mounts"
            raise NativeError(message)
        if bool(self.development_snapshot) != bool(self.development_mounts):
            message = "A coherent snapshot requires its full generated mount set"
            raise NativeError(message)
        if self.mrboom_display == "":
            object.__setattr__(
                self,
                "mrboom_display",
                "x11"
                if self.image_selection.display_backend == "xwayland-openbox"
                else "wayland",
            )
        if self.frontend_scope not in ("full", "display") or (
            self.frontend_scope == "display"
            and self.image_selection.display_backend != "stock-labwc"
        ):
            msg = "Frontend scope requires full, or display with stock-labwc"
            raise NativeError(msg)
        self._validate_identity()
        if self.catalog.catalog_id != (
            self.image_selection.release
            + ":"
            + self.image_selection.cpu_variant
            + ":stock-catalog"
        ):
            message = "Native catalog differs from selected stock release"
            raise NativeError(message)
        if self.session_required:
            self._validate_selection()
        self._validate_boundary()


@dataclass(frozen=True)
class RetainedEvidence:
    """Borrow an evidence directory without publication or execution authority."""

    path: Path

    def put(
        self,
        name: str,  # noqa: ARG002 - required publication protocol keyword.
        data: bytes,  # noqa: ARG002 - read-only implementation refuses all writes.
    ) -> None:
        """Refuse publication during local-only evidence consumption."""
        msg = "Historical evidence validation cannot publish artifacts"
        raise NativeError(msg)

    def request(
        self,
        value: dict[str, object],  # noqa: ARG002 - required transport keyword.
        timeout: float,  # noqa: ARG002 - read-only implementation refuses requests.
    ) -> dict[str, object]:
        """Refuse any attempt to turn historical validation into native execution."""
        msg = "Historical evidence validation cannot execute native operations"
        raise NativeError(msg)

    def close(self) -> None:
        """Refuse closing a borrowed historical evidence directory."""
        msg = "Historical evidence validation owns no publication descriptor"
        raise NativeError(msg)


def read_reproduction_record(path: Path) -> dict[str, object]:
    """Read a private bounded JSON replay record without following symlinks.

    Native mounted-media validation still rechecks its complete selected member
    identity immediately before use. This local reader never opens media itself.
    """
    return record(json.loads(read_private_artifact(path, 1024 * 1024)))


def sanitize(value: object, *, media: bool = False) -> object:
    """Discard sensitive logs and private media references before publication."""
    forbidden = re.compile(
        r"(?i)(authorization|bearer\s|access[_ -]?token|password|pairing|"
        r"aes[_ -]?(?:key|iv)|client[_ -]?secret|private[_ -]?key|"
        r"gh[pousr]_[A-Za-z0-9]+|BEGIN .*PRIVATE KEY)"
    )
    if media and not isinstance(value, dict):
        return (
            value
            if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{32}", value)
            else None
        )
    if isinstance(value, str):
        return "\n".join(
            "[redacted sensitive log line]" if forbidden.search(line) else line
            for line in value.splitlines()
        )
    if isinstance(value, dict):
        return {
            str(k): sanitize(v, media=str(k) == "media")
            for k, v in value.items()
            if not forbidden.search(str(k))
            and str(k) not in ("environment", "wrapper", "token")
            and (
                str(k) != "argv"
                or (
                    value.get("injection_kind") == "stock43-send-helper-source"
                    and v
                    == ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]
                )
            )
            and not (str(k) == "arguments" and value.get("event") == "gameStop")
            and (
                not (
                    (media and str(k) == "identity")
                    or str(k) in ("media_identity", "dvd_identity")
                )
                or (isinstance(v, str) and re.fullmatch(r"[a-f0-9]{32}", v))
            )
        }
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    return value


def _mrboom_probe_evidence(
    probe: dict[str, object],
    retained: dict[str, object],
) -> dict[str, object]:
    """Retain fixed nonsecret stock receipts, including malformed failure history.

    Complete fixed-route receipts stay private for independently replayed cases.
    Summary reports remain sanitized and the independent root artifact is separate.
    """
    for key in (
        "legacy_default_context",
        "legacy_stock_completion",
        "legacy_reset_helper",
        "first_use_operation",
        "backend_identity",
    ):
        if isinstance(probe.get(key), dict):
            retained[key] = probe[key]
    transition = probe.get("transition")
    if isinstance(transition, dict):
        interaction = transition.get("interaction")
        if isinstance(interaction, dict) and isinstance(
            interaction.get("hook_receipt"), dict
        ):
            retained_transition = record(retained["transition"])
            retained_interaction = record(retained_transition["interaction"])
            retained_interaction["hook_receipt"] = interaction["hook_receipt"]
            retained_transition["interaction"] = retained_interaction
            retained["transition"] = retained_transition
    completion = probe.get("stock_completion")
    if isinstance(completion, dict) and isinstance(
        completion.get("hook_receipt"), dict
    ):
        retained_completion = record(retained["stock_completion"])
        retained_completion["hook_receipt"] = completion["hook_receipt"]
        retained["stock_completion"] = retained_completion
    consumption = probe.get("native_device_consumption")
    if isinstance(consumption, dict) and isinstance(
        consumption.get("final_route"), dict
    ):
        retained_consumption = record(retained["native_device_consumption"])
        retained_consumption["final_route"] = consumption["final_route"]
        retained["native_device_consumption"] = retained_consumption
    if isinstance(probe.get("menu_chords"), list):
        retained["menu_chords"] = probe["menu_chords"]
    chord = probe.get("chord")
    if isinstance(chord, dict) and isinstance(chord.get("ordinary_forwarding"), dict):
        retained_chord = record(retained["chord"])
        retained_chord["ordinary_forwarding"] = chord["ordinary_forwarding"]
        retained["chord"] = retained_chord
    return retained


def _xenia_session_evidence(probe: dict[str, object]) -> list[object]:
    """Retain each session's private fixed-route proof without adding metadata."""
    sessions: list[object] = []
    for value in sequence(probe.get("xenia_sessions")):
        original = record(value)
        session = selected_probe_evidence({**original, "backend": "xenia-session"})
        if "backend" in original:
            session["backend"] = original["backend"]
        else:
            session.pop("backend", None)
        sessions.append(_mrboom_probe_evidence(original, session))
    return sessions


def _selected_consumer_environment(
    environment: dict[str, object], backend: object
) -> dict[str, object]:
    """Keep only validated nonsecret values from the selected stock environment."""
    selected: dict[str, object] = {}
    guid = environment.get("sdl_mapping_guid")
    if isinstance(guid, str) and re.fullmatch(r"[a-f0-9]{32}", guid):
        selected["sdl_mapping_guid"] = guid
    consumed = environment.get("suite_mapping_consumed")
    if type(consumed) is bool:
        selected["suite_mapping_consumed"] = consumed
    if backend in ("xenia-canary", "xenia-session"):
        selected.update(
            {
                key: expected
                for key, expected in (
                    ("WINEPREFIX", "/userdata/system/wine-bottles/xbox360"),
                    ("WINEARCH", "win64"),
                    ("SDL_JOYSTICK_HIDAPI", "0"),
                )
                if environment.get(key) == expected
            }
        )
    for key, expected in (
        ("XDG_CONFIG_HOME", "/userdata/system/configs"),
        ("SDL_JOYSTICK_HIDAPI", "0")
        if backend == "duckstation"
        else ("LC_NUMERIC", "C"),
    ):
        if environment.get(key) == expected:
            selected[key] = environment[key]
    return selected


def selected_probe_evidence(probe: dict[str, object]) -> dict[str, object]:
    """Retain complete selected consumer proof without arbitrary environment data.

    The summary sanitizer stays deliberately lossy. Only the final emulator-probe
    capture retains the fixed, nonsecret SDL observations required by the native
    validators. Invalid values are omitted, never replaced with expected values.
    Failed producers may not have session data; preserve their original failure.
    Missing observations therefore still fail validation on replay.
    """
    retained = record(sanitize(probe))
    if probe.get("system") == "mrboom" and probe.get("backend") == "libretro":
        return _mrboom_probe_evidence(probe, retained)
    if probe.get("backend") in ("duckstation", "xemu", "xenia-canary"):
        # Complete route/chord observations stay in owner-only case evidence.
        # Public summary serialization still applies the normal sanitizer.
        retained = _mrboom_probe_evidence(probe, retained)
        if probe.get("backend") == "xenia-canary" and (
            probe.get("status") == "passed"
            or isinstance(probe.get("xenia_sessions"), list)
        ):
            retained["xenia_sessions"] = _xenia_session_evidence(probe)
    consumption = probe.get("native_device_consumption")
    if not isinstance(consumption, dict):
        return retained
    environment = consumption.get("environment")
    backend = probe.get("backend")
    if not isinstance(environment, dict) or backend not in (
        "duckstation",
        "xemu",
        "xenia-canary",
        "xenia-session",
    ):
        return retained
    selected = _selected_consumer_environment(environment, backend)
    retained_consumption = record(retained["native_device_consumption"])
    retained_consumption["environment"] = selected
    retained["native_device_consumption"] = retained_consumption
    return retained


def _retain_xemu_config_paths(
    probe: dict[str, object], retained: dict[str, object]
) -> None:
    """Preserve only the original fixed path in the two Xbox proof fields."""
    for section, key in (
        ("disposable_state", "config"),
        ("native_device_consumption", "config_path"),
    ):
        original, projected = probe.get(section), retained.get(section)
        if not isinstance(original, dict) or not isinstance(projected, dict):
            continue
        observed = original.get(key)
        if observed == _XEMU_CONFIG_PATH:
            projected[key] = observed
        else:
            projected.pop(key, None)


def _private_probe_evidence(probe: dict[str, object]) -> dict[str, object]:
    """Project private structured proof while retaining original error causes."""
    retained = selected_probe_evidence(probe)

    def project(value: object, parent: str = "") -> object:
        if isinstance(value, list):
            return [project(item, parent) for item in value]
        if not isinstance(value, dict):
            return value
        if parent == "environment":
            return value
        return {
            str(key): project(item, str(key))
            for key, item in value.items()
            if not (
                re.search(
                    r"(?i)(?:^|_)(?:env(?:iron(?:ment)?)?|config(?:uration)?|settings)(?:$|_)",
                    str(key),
                )
                and not isinstance(item, (bool, int, float))
                and not (key == "environment" and parent == "native_device_consumption")
            )
        }

    for key in (
        "errors",
        "original_failure",
        "diagnostic_failures",
        "cleanup_failures",
    ):
        if key in probe:
            retained[key] = probe[key]
    retained = record(project(retained))
    if probe.get("system") == "mrboom" and probe.get("backend") == "libretro":
        # This disposable launch selects the generated config with no appends.
        # Admit the original ordered stack, never arbitrary configuration paths.
        timing = probe.get("session_timing")
        inspection = timing.get("inspection") if isinstance(timing, dict) else None
        expected = ["/userdata/system/configs/retroarch/retroarchcustom.cfg"]
        if isinstance(inspection, dict) and inspection.get("config_files") == expected:
            retained_timing = record(retained["session_timing"])
            retained_inspection = record(retained_timing["inspection"])
            retained_inspection["config_files"] = inspection["config_files"]
            retained_timing["inspection"] = retained_inspection
            retained["session_timing"] = retained_timing
    elif probe.get("system") == "xbox" and probe.get("backend") == "xemu":
        _retain_xemu_config_paths(probe, retained)
    return retained


def _png_dimensions(chunk: bytes) -> tuple[int, int]:
    """Validate the exact supported RGB PNG header and bounded dimensions."""
    width, height, depth, colour, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", chunk
    )
    if (
        not 0 < width <= MAX_CAPTURE_DIMENSION
        or not 0 < height <= MAX_CAPTURE_DIMENSION
        or (depth, colour, compression, filtering, interlace) != (8, 2, 0, 0, 0)
    ):
        msg = "Unsupported capture PNG encoding"
        raise NativeError(msg)
    return width, height


def _png_pixels(compressed: bytearray, width: int, height: int) -> None:
    """Require one complete RGB pixel stream within its declared dimensions."""
    try:
        decoder = zlib.decompressobj()
        pixels = decoder.decompress(compressed, height * (width * 3 + 1) + 1)
    except zlib.error as error:
        msg = "Capture PNG has invalid compressed data"
        raise NativeError(msg) from error
    if len(pixels) != height * (width * 3 + 1) or not decoder.eof:
        msg = "Capture PNG has invalid pixel data"
        raise NativeError(msg)


def png_identity(data: bytes) -> tuple[int, int]:
    """Validate actual PNG structure/CRCs rather than accepting a named file."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        msg = "Capture is not PNG"
        raise NativeError(msg)
    offset, width, height, compressed, ended = 8, 0, 0, bytearray(), False
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        kind = data[offset + 4 : offset + 8]
        chunk = data[offset + 8 : offset + 8 + length]
        if (
            offset + length + 12 > len(data)
            or zlib.crc32(kind + chunk) & UINT32_MAX
            != struct.unpack(">I", data[offset + 8 + length : offset + 12 + length])[0]
        ):
            msg = "Malformed capture PNG chunk"
            raise NativeError(msg)
        if kind == b"IHDR":
            if offset != PNG_SIGNATURE_SIZE or length != PNG_HEADER_SIZE:
                msg = "Malformed capture PNG header"
                raise NativeError(msg)
            width, height = _png_dimensions(chunk)
        elif kind == b"IDAT":
            compressed.extend(chunk)
        elif kind == b"IEND":
            ended = length == 0 and offset + 12 == len(data)
            break
        offset += length + 12
    if not width or not height or not ended or not compressed:
        msg = "Incomplete capture PNG"
        raise NativeError(msg)
    _png_pixels(compressed, width, height)
    return width, height


@dataclass
class NativeCase:
    """Observed ownership and lifecycle evidence for exactly one native home."""

    name: str
    case_id: str
    token: str
    payload: dict[str, object]
    runner: dict[str, object]
    pin: dict[str, object] | None = None
    lobby_id: str | None = None
    container_id: str | None = None
    create_dispatched: bool = False
    pulse_inspection: dict[str, object] | None = None
    pulse_absence: dict[str, object] | None = None
    pulse_exits: list[dict[str, object]] = field(default_factory=list)
    startup_resolved: bool = False
    gate_open: bool = False
    report: dict[str, object] | None = None
    startup_observations: list[dict[str, object]] = field(default_factory=list)
    startup_observations_truncated: bool = False
    captures: dict[str, str] = field(default_factory=dict)
    evidence_directory: Path | None = None
    source_bytes: dict[str, bytes] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    cleanup: dict[str, object] = field(
        default_factory=lambda: {"status": "not-run", "attempts": []}
    )
    isolation: dict[str, object] | None = None
    keyboard_binding: dict[str, object] | None = None
    keyboard_observation: dict[str, object] | None = None
    transport_binding: dict[str, object] | None = None
    transport_observation: dict[str, object] | None = None
    transport_consumers: dict[str, object] | None = None
    transport_checks: list[dict[str, object]] = field(default_factory=list)
    transport_expected: dict[str, object] = field(default_factory=dict)
    stock_game_stop_receipt: dict[str, object] | None = None
    interruption: str | None = None
    canonical_id: str | None = None
    reached_stages: list[str] = field(default_factory=list)
    original_failure: dict[str, object] | None = None
    diagnostic_failures: list[dict[str, object]] = field(default_factory=list)
    blocked_reason: str | None = None
    behavior_passed: bool = False
    provider_observer: ProviderObservation | None = None
    provider_settled: bool = False


class Coordinator:
    """Own finite frontend/receiver transitions and independent bounded cleanup."""

    def __init__(  # noqa: PLR0913 - Recovery shares time across separate coordinators.
        self,
        config: NativeConfig,
        transport: Transport,
        clock: Clock,
        artifacts: Artifacts | RetainedEvidence,
        run_id: str,
        *,
        recovery_deadline: RecoveryDeadline | None = None,
    ) -> None:
        """Borrow lifecycle boundaries and own this run's observations."""
        self.config: NativeConfig
        self.transport: Transport
        self.clock: Clock
        self.artifacts: Artifacts | RetainedEvidence
        self.run_id: str
        self._recovery_deadline: RecoveryDeadline | None = recovery_deadline
        self.config, self.transport, self.clock, self.artifacts, self.run_id = (
            config,
            transport,
            clock,
            artifacts,
            run_id,
        )
        self.report_artifact_root: Path = artifacts.path
        self.wolf_id: str | None = None
        self.service_health_observations: list[str] = []
        self._pulse_samples: list[PulseSample] = []
        self._previous_pulse_sample: PulseSample | None = None
        self.service_health: dict[str, object] = {}
        self.interrupted: str | None = None
        self.replay_selections: dict[str, dict[str, object]] = dict(
            config.case_selections
        )
        self.phase: str = "configuration"
        self.timings: list[dict[str, object]] = []
        self.cases: list[NativeCase] = []
        self.preflight: dict[str, object] = {}
        self.parent_input: dict[str, object] | None = None
        self.parent_input_evidence: str | None = None
        self.parent_input_environment: Mapping[str, str] = dict(os.environ)
        self.context: RunContext | None = None
        self.retention_snapshot: dict[str, object] | None = None
        self.original_retention: dict[str, object] | None = None
        self.original_retention_upload: dict[str, object] | None = None
        self.active_definition: CaseDefinition | None = None
        self.invocation_deadline = clock.now() + config.budgets.invocation

    def selection_for(self, identifier: str) -> dict[str, object] | None:
        """Resolve a canonical recipe's request without collapsing shared backends."""
        definition = get_case(identifier)
        if definition.probe != "emulator":
            return None
        qualified = self.config.qualified_inputs.get(definition.legacy_name)
        if qualified is not None:
            return qualified.selection
        if identifier in self.replay_selections:
            return self.replay_selections[identifier]
        if definition.legacy_name in ("psx-duckstation", "psx-duckstation-vulkan"):
            paired = next(
                (
                    selection
                    for case_id, selection in self.replay_selections.items()
                    if get_case(case_id).legacy_name
                    in ("psx-duckstation", "psx-duckstation-vulkan")
                ),
                None,
            )
            if paired is not None:
                return paired
        return self.config.selection

    def _qualified_case_row(
        self, path: Path, identity: CaseIdentity
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Verify immutable historical success and the exact selected row."""
        report_bytes = read_private_artifact(path.parent / "report.json")
        report = record(json.loads(report_bytes))
        if (
            report.get("schema") != _NATIVE_REPORT_SCHEMA
            or report.get("status") not in ("passed", "failed", "visual review pending")
            or report.get("cleanup_complete") is not True
            or report.get("image") != self.config.image
            or report.get("build_id") != self.config.build_id
            or report.get("publication_error")
            or report.get("interruption")
            or report.get("errors")
        ):
            msg = "Qualified run evidence is nonpassing"
            raise NativeError(msg)
        rows = [
            record(row)
            for row in sequence(report.get("cases"))
            if record(row).get("legacy_name", record(row).get("name")) == identity.case
        ]
        if len(rows) != 1:
            msg = "Qualified case is missing or duplicated"
            raise NativeError(msg)
        row = rows[0]
        summary = record(row.get("report"))
        if (
            row.get("status") != "passed"
            or record(row.get("cleanup")).get("status") != "passed"
        ):
            msg = "Qualified case behavior or cleanup is nonpassing"
            raise NativeError(msg)
        if identity.case in visual_cases(self.config.image_selection) and (
            report.get("acceptance_complete") is not True
            or record(report.get("visual_acceptance")).get("status") != "accepted"
            or row.get("visual_acceptance") != "accepted"
            or record(row.get("visual_review")).get("status") != "accepted"
        ):
            msg = "Qualification lacks independent reviewed capture acceptance"
            raise NativeError(msg)
        return row, summary

    def _qualified_probe(
        self,
        path: Path,
        identity: CaseIdentity,
        row: dict[str, object],
        summary: dict[str, object],
    ) -> tuple[dict[str, object], dict[str, str]]:
        """Read retained artifacts and recover complete native proof."""
        captures = record(row.get("captures"))
        relative = Path(text(row.get("artifact_directory")))
        if relative.is_absolute() or ".." in relative.parts:
            message = "Qualified artifacts escape their original case"
            raise NativeError(message)
        directory = path.parent / relative
        probe_name = identity.case + "-emulator-probe.json"
        if probe_name not in captures:
            msg = "Required qualified final emulator-probe capture missing"
            raise NativeError(msg)
        probe: dict[str, object] | None = None
        verified: dict[str, str] = {}
        for name in captures:
            if not re.fullmatch(r"[a-z0-9_-]+\.(json|png|log)", name):
                msg = "Invalid qualified artifact identity"
                raise NativeError(msg)
            data = read_private_artifact(directory / name)
            if name.endswith(".png"):
                png_identity(data)
            verified[name] = name
            if name == probe_name:
                probe = record(json.loads(data))
        if probe is None or probe != summary:
            msg = "Qualified final probe differs from persisted summary"
            raise NativeError(msg)
        if emulator_case(identity.case).backend in (
            "duckstation",
            "xemu",
            "xenia-canary",
        ) and (
            not isinstance(
                record(probe.get("native_device_consumption")).get("environment"), dict
            )
        ):
            msg = (
                "Qualified final probe lacks selected native-consumption environment; "
                "legacy lossy evidence cannot authorize replay"
            )
            raise NativeError(msg)
        return probe, verified

    def _retired_qualification(
        self,
        path: Path,
        identity: CaseIdentity,
        row: dict[str, object],
        summary: dict[str, object],
        admitted: dict[str, object],
    ) -> QualifiedInput:
        """Admit only originally approved retired exact-input qualification."""
        context = record(
            json.loads(read_private_artifact(path.parent / "run-context.json"))
        )
        if (
            admit_retired_report(
                path=path.parent / "report.json", report=admitted, context=context
            )
            is None
        ):
            message = "Qualified retired evidence lacks original approval"
            raise NativeError(message)
        relative = Path(text(row.get("artifact_directory")))
        if relative.is_absolute() or ".." in relative.parts:
            message = "Qualified case escapes original evidence"
            raise NativeError(message)
        selection = read_reproduction_record(
            path.parent / relative / (identity.case + "-selection.json")
        )
        if (
            case_identity(
                name=identity.case,
                probe=summary,
                image=self.config.image,
                selection=self.config.image_selection,
                build_id=self.config.build_id,
            )
            != identity
            or selection.get("identity") != identity.media
            or selection.get("system") != identity.system
        ):
            message = "Retired qualification differs from its original exact input"
            raise NativeError(message)
        return QualifiedInput(identity, selection, summary, str(path))

    def load_qualification(self, path: Path) -> QualifiedInput:
        """Revalidate a selected private proof and every retained evidence artifact.

        The historical report's retained final probe capture
        supplies the complete selected native assertions; the persisted row is
        only a sanitized summary. Both must agree before the unchanged validator
        and exact-input identity derivation can authorize replay.
        """
        proof_bytes = read_private_artifact(path, 1024 * 1024)
        proof = record(json.loads(proof_bytes))
        qualification = record(proof.get("qualification"))
        value = record(qualification.get("identity"))
        identity = CaseIdentity(
            **{key: text(value.get(key)) for key in CaseIdentity.__dataclass_fields__}
        )
        if (
            proof.get("schema") != 1
            or qualification.get("status") != "qualified"
            or identity.image != self.config.image
            or identity.build_id != self.config.build_id
            or identity.catalog != self.config.catalog.catalog_id
            or proof.get("report") != "report.json"
        ):
            msg = "Qualification does not match the selected image and build"
            raise NativeError(msg)
        if any(
            name not in self.config.inventory
            for name in emulator_case(identity.case).inventory_paths(
                self.config.image_selection
            )
        ):
            msg = "Selected stock backend inventory is incomplete"
            raise NativeError(msg)
        report_path = path.parent / "report.json"
        from batocera_gow.host.integration_report import validate_saved_run  # noqa: PLC0415 - saved admission reuses the coordinator for retained native proof.

        admitted = validate_saved_run(report_path)
        row, summary = self._qualified_case_row(path, identity)
        if (path.parent / "retention-completion.json").exists():
            return self._retired_qualification(
                path=path,
                identity=identity,
                row=row,
                summary=summary,
                admitted=admitted,
            )
        probe, verified = self._qualified_probe(path, identity, row, summary)
        if identity.case == XENIA_CASE or (
            identity.case == XEMU_CASE
            and self.config.image_selection.display_backend == "stock-labwc"
        ):
            validate_retained_review(
                report_path=path.parent / "original-report.json",
                reviewed_path=path.parent / "report.json",
                stock_inventory=self.config.inventory,
                project_root=self.config.project_root,
            )
        relative = Path(text(row.get("artifact_directory")))
        if relative.is_absolute() or ".." in relative.parts:
            message = "Qualified case escapes original evidence"
            raise NativeError(message)
        directory = path.parent / relative
        historical = NativeCase(
            name=identity.case, case_id="", token="", payload={}, runner={}
        )
        historical.report, historical.captures = probe, verified
        historical.evidence_directory = directory
        if (
            self.config.image_selection.display_backend == "stock-labwc"
            and identity.case
            in (
                "mrboom-mrboom",
                "psx-duckstation",
                "psx-duckstation-vulkan",
                "xbox-xemu",
                XENIA_CASE,
            )
        ):
            historical.stock_game_stop_receipt = record(
                json.loads(
                    read_private_artifact(
                        directory / (identity.case + "-stock-game-stop-receipt.json")
                    )
                )
            )
        self.validate_report(historical)
        if (
            case_identity(
                identity.case,
                probe,
                self.config.image,
                selection=self.config.image_selection,
                build_id=self.config.build_id,
            )
            != identity
        ):
            msg = "Qualification identity differs from observed inputs"
            raise NativeError(msg)
        selection = read_reproduction_record(
            directory / (identity.case + "-selection.json")
        )
        if (
            selection.get("identity") != identity.media
            or selection.get("system") != identity.system
        ):
            msg = "Qualified replay identity differs"
            raise NativeError(msg)
        return QualifiedInput(identity, selection, probe, str(path))

    def _original_retention_request(
        self,
        case: NativeCase,
        request: dict[str, object],
    ) -> dict[str, object] | None:
        """Carry original saved authority, never a freshly relabeled observation."""
        original = self.original_retention
        if original is None and self.context is not None:
            matches = [
                record(value)
                for value in sequence(self.context.state.get("retention_originals", []))
                if record(value).get("case_id") == case.case_id
            ]
            if len(matches) > 1:
                message = "Original resource authority is ambiguous"
                raise NativeError(message)
            original = matches[0] if matches else None
        if original is None or not isinstance(original.get("target_identity"), dict):
            return None
        keys = (
            "case_id",
            "token",
            "pin",
            "root_pin",
            "image",
            "build_id",
            "host_root",
            "target_kind",
            "target",
        )
        if any(original.get(key) != request.get(key) for key in keys):
            message = "Original resource authority differs from its saved request"
            raise NativeError(message)
        return original

    def _retention_upload_request(self, case: NativeCase) -> dict[str, object] | None:
        """Keep allocation and completed-upload facts as distinct original epochs."""
        if self.original_retention_upload is not None:
            return self.original_retention_upload
        if self.context is None:
            return None
        snapshot = self.context.state.get("retention_snapshot")
        if not isinstance(snapshot, dict):
            return None
        owners = [
            record(value)
            for value in record(self.context.state.get("owned_requests")).values()
            if record(value).get("case_id") == case.case_id
        ]
        if len(owners) > 1:
            message = "Original upload authority is ambiguous"
            raise NativeError(message)
        return {"request": owners[0], "snapshot": snapshot} if owners else None

    def base(self, action: str, case: NativeCase | None = None) -> dict[str, object]:
        """Assemble only required request fields, never the host environment."""
        c = self.config
        result: dict[str, object] = {
            "action": action,
            "wolf_container": self.wolf_id or c.wolf_container,
            "api_socket": c.api_socket,
            "image": c.image,
            "source": c.source,
            "stock_sha256": c.stock_sha256,
            "build_id": c.build_id,
            **c.image_selection.record(),
            "target_kind": c.target_kind,
            "target": c.target,
            "target_identity": dict(c.target_identity)
            if c.target_identity is not None
            else None,
            "local_namespace": c.local_namespace,
            "image_byte_limit": c.image_byte_limit,
            "image_entry_limit": max(262144, len(c.inventory) * 2),
            "host_root": c.host_root,
            "local_root": c.local_root,
            "uid": c.uid,
            "gid": c.gid,
            "profile": c.profile,
            "root_pin": self.preflight.get("root_pin"),
            "execution_mode": c.execution_mode,
            "development_snapshot": c.development_snapshot,
            "development_mounts": list(c.development_mounts),
        }
        result["render_node"] = c.render_node
        result["content_roots"] = (
            {"roms": c.roots.roms, "bios": c.roots.bios}
            if c.roots is not None and (case is None or case.name != "mrboom-mrboom")
            else None
        )
        if case is not None:
            result.update(
                case_id=case.case_id,
                token=case.token,
                pin=case.pin,
                lobby_id=case.lobby_id,
                container_id=case.container_id,
                runner=case.runner,
                lobby_pin=case.payload.get("pin"),
                startup_resolved=case.startup_resolved or not case.create_dispatched,
                canonical_id=case.canonical_id,
            )
            if action != "retention_inspect":
                original = self._original_retention_request(case, result)
                if original is not None:
                    result["retention_original"] = original
                    upload = self._retention_upload_request(case)
                    if upload is not None:
                        result["retention_upload"] = upload
            if (
                case.name == "frontend"
                and c.image_selection.display_backend == "stock-labwc"
                and c.frontend_scope == "full"
            ):
                result.update(keyboard_diagnostic=True, build_id=c.build_id)
            if case.name == "receivers":
                result.update(
                    transport_diagnostic=True,
                    build_id=c.build_id,
                    transport_binding=case.transport_binding,
                    transport_full=c.receiver_case is None,
                )
        return result

    def _publish_artifact(self, name: str, data: bytes) -> None:
        """Stop new cases on local evidence failure without suppressing cleanup."""
        try:
            self.artifacts.put(name, data)
        except (NativeError, OSError, ValueError):
            self.interrupted = "Private evidence publication failed"
            if self.cases:
                self.cases[-1].interruption = self.interrupted
            raise

    def _exchange_evidence(
        self,
        action: str,
        *,
        failed: bool,
        case: NativeCase | None,
    ) -> dict[str, object]:
        """Retain attributed original protocol/error bytes before another call."""
        captured = getattr(self.transport, "last_exchange", None)
        if not isinstance(captured, Exchange):
            return {}
        facts = dict(captured.facts)
        if not failed and not captured.stderr:
            return facts
        prefix = "operation-" + str(len(self.timings)).zfill(6)
        prefix += "-failed" if failed else "-observed"
        references: dict[str, str] = {}
        failures: list[dict[str, object]] = []
        for stream, payload in (
            ("stdout", captured.stdout if failed else b""),
            ("stderr", captured.stderr),
        ):
            if not payload:
                continue
            name = prefix + "-" + stream + ".log"
            try:
                self._publish_artifact(name, payload)
                references[stream] = name
            except (NativeError, OSError, ValueError) as error:
                failures.append(
                    failure_record(
                        "retain-protocol-" + stream,
                        error,
                        {"operation": action, "source_role": "owned-native-helper"},
                    )
                )
        facts.update(artifacts=references, retention_failures=failures)
        try:
            self._publish_artifact(
                prefix + "-process.json",
                json.dumps(facts, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            failures.append(failure_record("retain-protocol-process", error))
        if case is not None:
            case.diagnostic_failures.extend(failures)
        return facts

    def _adopt_local_namespace(self, result: dict[str, object]) -> None:
        """Keep original returned authority before fallible evidence publication."""
        namespace = record(result.get("local_namespace"))
        if (
            self.config.target_kind != "local"
            or {**namespace, "pin": None} != self.config.local_namespace
            or not isinstance(namespace.get("pin"), dict)
            or result.get("effective_identity") != {"uid": 0, "gid": 0}
        ):
            message = "Local allocation did not return its original root pin"
            raise NativeError(message)
        self.config = replace(self.config, local_namespace=namespace)
        if self.context is not None:
            self.context.state["local_namespace"] = namespace
            self.context.state["local_effective_identity"] = result[
                "effective_identity"
            ]
            self.context.state["configuration"] = self.config.context_record()

    def _remember_retention_resources(self, case: NativeCase) -> None:
        """Commit bounded original pins before mutable resource claims disappear."""
        if self.context is None or not case.pin:
            return
        originals = sequence(self.context.state.get("retention_originals", []))
        if len(originals) >= _MAX_RETENTION_RESOURCES:
            message = "Original retention resource inventory exceeds its bound"
            raise NativeError(message)
        original = self.base("retention_inspect", case)
        original["retention_snapshot"] = self.retention_snapshot
        original["target_identity"] = self.preflight.get(
            "retention_target_identity",
            original.get("target_identity"),
        )
        shared = self.preflight.get("wolf_id")
        if not shared:
            original["local_root"] = original["host_root"]
        original["retention_resources"] = {
            "containers": [case.container_id] if case.container_id else [],
            "lobbies": [case.lobby_id] if case.lobby_id else [],
            "development_snapshot": self.config.development_snapshot,
            "shared_container": shared,
        }
        previous = next(
            (
                record(value)
                for value in originals
                if record(value).get("case_id") == case.case_id
            ),
            None,
        )
        if previous is not None:
            for key in (
                "case_id",
                "token",
                "pin",
                "root_pin",
                "image",
                "build_id",
                "host_root",
                "target_identity",
            ):
                if previous.get(key) != original.get(key):
                    message = "Original retention resource identity changed"
                    raise NativeError(message)
            resources = record(original["retention_resources"])
            old_resources = record(previous.get("retention_resources"))
            for key in ("containers", "lobbies"):
                resources[key] = sorted(
                    {
                        text(value)
                        for value in (
                            *sequence(old_resources.get(key)),
                            *sequence(resources[key]),
                        )
                    }
                )
            originals = [
                value
                for value in originals
                if record(value).get("case_id") != case.case_id
            ]
        originals.append(original)
        self.context.state["retention_originals"] = originals
        self.context.commit()

    def retention_pass(self) -> list[dict[str, object]]:
        """Reconcile owned diagnostics only within this current authorized target."""
        if not isinstance(self.artifacts, Artifacts):
            message = "Retention requires the actual private artifact owner"
            raise NativeError(message)
        return workflow_retention(
            artifacts=self.artifacts,
            project_root=self.config.project_root,
            environment=os.environ,
            request=self.transport.request,
            target=self.config.target,
            target_kind=self.config.target_kind,
            host_root=self.config.host_root,
        )

    def _checkpoint_call(
        self,
        *,
        action: str,
        request: dict[str, object],
        facts: dict[str, object],
        case: NativeCase | None,
        cleanup_action: bool,
    ) -> tuple[dict[str, object] | None, str]:
        """Save original resource requests before dispatching an effect."""
        owners: dict[str, object] | None = None
        role = ""
        if self.context is not None:
            if case is not None:
                saved = self.context.state.setdefault("owned_requests", {})
                if not isinstance(saved, dict):
                    message = "Invalid foreground ownership context"
                    raise NativeError(message)
                owners = saved
                role = (
                    case.name
                    if case.name
                    in (
                        "image-reservation",
                        "image-transfer",
                    )
                    else "session-case"
                )
                owners[role] = {
                    **request,
                    "name": case.name,
                    "canonical_id": case.canonical_id,
                    "payload": case.payload,
                    "create_dispatched": case.create_dispatched,
                    "startup_resolved": case.startup_resolved,
                    "transport_binding": case.transport_binding,
                    "keyboard_binding": case.keyboard_binding,
                    "configuration": self.config.context_record(),
                }
            try:
                self.context.entered(
                    action,
                    stage=self.phase,
                    case_id=case.canonical_id if case else None,
                    facts=facts,
                )
            except (NativeError, OSError, ValueError) as error:
                if not cleanup_action:
                    raise
                if case is not None:
                    case.diagnostic_failures.append(
                        failure_record("checkpoint-cleanup", error)
                    )
        return owners, role

    def _adopt_call_result(
        self,
        action: str,
        result: dict[str, object],
        case: NativeCase | None,
        owners: dict[str, object] | None,
        role: str,
    ) -> None:
        """Adopt returned capabilities before fallible local evidence publication."""
        # Adopt returned capabilities before any fallible local publication.
        if action == "image_local_root_create":
            self._adopt_local_namespace(result)
        if action == "image_development_freeze" and isinstance(
            result.get("retention_snapshot"), dict
        ):
            self.retention_snapshot = record(result["retention_snapshot"])
            if self.context is not None:
                self.context.state["retention_snapshot"] = self.retention_snapshot
        if case is not None:
            if action in ("allocate", "image_allocate"):
                case.pin = record(result.get("pin"))
            if action == "image_system_create":
                case.container_id = text(result.get("container_id"))
            if action == "create":
                case.lobby_id = text(result.get("lobby_id"))
            self._remember_retention_resources(case)
            if owners is not None:
                owner = record(owners[role])
                owner.update(
                    pin=case.pin,
                    container_id=case.container_id,
                    lobby_id=case.lobby_id,
                )
                owner["startup_resolved"] = case.startup_resolved
                owners[role] = owner
                if (
                    action in ("remove_state", "image_remove_state")
                    and result.get("removed") is True
                ):
                    del owners[role]

    def _complete_call(
        self,
        *,
        action: str,
        deadline: float,
        cleanup_action: bool,
        case: NativeCase | None,
        observed: dict[str, object],
    ) -> None:
        """Require timely retained evidence before completing the call checkpoint."""
        self._require_call_deadline(
            action, deadline, case, cleanup_action=cleanup_action
        )
        if observed.get("retention_failures") and not cleanup_action:
            message = "Required private protocol output was not retained"
            raise NativeError(message)
        if self.context is not None:
            try:
                self.context.completed(action, observed)
            except (NativeError, OSError, ValueError) as error:
                if not cleanup_action:
                    raise
                if case is not None:
                    case.diagnostic_failures.append(
                        failure_record("checkpoint-cleanup", error)
                    )

    def _require_call_deadline(
        self,
        action: str,
        deadline: float,
        case: NativeCase | None,
        *,
        cleanup_action: bool,
    ) -> None:
        if self.clock.now() >= deadline:
            if not cleanup_action and self.clock.now() >= self.invocation_deadline:
                self.interrupted = "Foreground invocation deadline expired"
                if case is not None:
                    case.interruption = self.interrupted
            raise NativeError("Deadline expired during " + action)

    def _record_call_failure(
        self,
        action: str,
        error: Exception,
        facts: dict[str, object],
        case: NativeCase | None,
    ) -> None:
        """Preserve original failures before secondary checkpoint errors."""
        facts["process"] = self._exchange_evidence(
            action,
            failed=True,
            case=case,
        )
        if (
            isinstance(error, RequestError)
            and record(error.facts["transport"]).get("control_lost") is True
        ):
            self.interrupted = "Native control stream settlement is unknown"
            if case is not None:
                case.interruption = self.interrupted
        original = failure_record(action, error, facts)
        if case is not None:
            if case.original_failure is None:
                case.original_failure = original
            elif action == "collect" and self.phase.endswith(":cleanup"):
                case.diagnostic_failures.append(original)
        self._checkpoint_failure(action, error, facts)

    def _checkpoint_failure(
        self,
        action: str,
        error: Exception,
        facts: dict[str, object] | None = None,
    ) -> None:
        if self.context is not None:
            try:
                self.context.failed(action, error, facts)
            except (NativeError, OSError, ValueError) as secondary:
                error.add_note("Failure checkpoint also failed: " + str(secondary))

    def call(
        self,
        action: str,
        deadline: float,
        case: NativeCase | None = None,
        **values: object,
    ) -> dict[str, object]:
        """Checkpoint ownership before effects; require independently settled I/O."""
        cleanup_action = self.phase.endswith(":cleanup") or action in (
            "revoke",
            "stop_lobby",
            "stop_container",
            "remove_container",
            "remove_state",
            "image_remove_state",
            "image_system_stop",
            "image_system_cleanup",
            "image_development_retire",
            "image_local_root_remove",
        )
        started = self.clock.now()
        recovery = self._recovery_deadline
        if recovery is not None:
            if action == "collect" and deadline < recovery.expires_at:
                recovery = RecoveryDeadline(deadline)
            deadline = recovery.expires_at
        elif not cleanup_action:
            deadline = min(deadline, self.invocation_deadline)
        remaining = deadline - started
        if remaining <= 0:
            if not cleanup_action and started >= self.invocation_deadline:
                self.interrupted = "Foreground invocation deadline expired"
                if case is not None:
                    case.interruption = self.interrupted
            raise NativeError("Deadline expired before " + action)
        duration = remaining
        if recovery is None:
            per_call = (
                self.config.budgets.create
                if action in ("create", "image_system_create")
                else self.config.budgets.call
            )
            duration = min(remaining, per_call)
        request = self.base(action, case)
        request.update(values)
        if recovery is None:
            request["timeout"] = max(0.001, duration - min(0.5, duration / 10))
        facts: dict[str, object] = {
            "started": started,
            "deadline": deadline,
            "remaining": remaining,
            "call_budget": duration,
            "invocation_deadline": self.invocation_deadline,
            "roles": {
                "state": case.pin,
                "container": case.container_id,
                "lobby": case.lobby_id,
            }
            if case is not None
            else {},
        }
        owners, role = self._checkpoint_call(
            action=action,
            request=request,
            facts=facts,
            case=case,
            cleanup_action=cleanup_action,
        )
        try:
            result = (
                self.transport.request(request, duration)
                if recovery is None
                else recovery.request(self.transport, request)
            )
            call_deadline = (
                deadline if recovery is not None else min(deadline, started + duration)
            )
            # A late response does not settle ownership. Timely capabilities
            # must still be available for cleanup if local retention fails.
            self._require_call_deadline(
                action, call_deadline, case, cleanup_action=cleanup_action
            )
            self._adopt_call_result(
                action=action,
                result=result,
                case=case,
                owners=owners,
                role=role,
            )
            observed = self._exchange_evidence(action, failed=False, case=case)
            self._complete_call(
                action=action,
                deadline=call_deadline,
                cleanup_action=cleanup_action,
                case=case,
                observed=observed,
            )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            self._record_call_failure(
                action=action, error=error, facts=facts, case=case
            )
            raise
        finally:
            self.timings.append(
                {
                    "phase": self.phase,
                    "operation": action,
                    "started": started,
                    "elapsed": self.clock.now() - started,
                    "deadline": deadline,
                    "call_budget": duration,
                }
            )
        return result

    def _snapshot_rows(
        self, deadline: float, case: NativeCase | None
    ) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]]]:
        """Require complete independently observed session, lobby and container rows."""
        snapshot = self.call("snapshot", deadline, case)
        if type(snapshot.get("session_count")) is not int:
            msg = "Incomplete session discovery"
            raise NativeError(msg)
        lobbies = [record(v) for v in sequence(snapshot.get("lobbies"))]
        containers = [record(v) for v in sequence(snapshot.get("containers"))]
        health = record(snapshot.get("health"))
        transition = snapshot.get("pulse_transition")
        if transition is not None:
            self.artifacts.put(
                "pulse-transition-" + uuid.uuid4().hex + ".json",
                json.dumps(record(transition)).encode("utf-8") + b"\n",
            )
        observation = "service-health-" + uuid.uuid4().hex + ".json"
        self.artifacts.put(observation, json.dumps(health).encode("utf-8") + b"\n")
        origin = (
            (self.artifacts.path / observation)
            .relative_to(self.report_artifact_root)
            .as_posix()
        )
        self.service_health_observations.append(origin)
        if (
            self.active_definition is not None
            and self.active_definition.adapter == "session"
        ):
            phase = self.phase.removeprefix(self.active_definition.legacy_name + ":")
            self._pulse_samples.append(PulseSample(phase, origin, health))
        try:
            require_service_health(health)
        except AudioObservationError as error:
            message = "Native Wolf/Pulse health or service identity failed"
            raise NativeError(message) from error
        if health.get("wolf_id") != self.wolf_id or (
            self.service_health
            and any(
                health.get(key) != self.service_health.get(key)
                for key in ("wolf_id", "wolf_started")
            )
        ):
            msg = "Native Wolf/Pulse health or service identity failed"
            raise NativeError(msg)
        self.service_health = health
        return snapshot, lobbies, containers

    def _owned_containers(
        self, containers: list[dict[str, object]], case: NativeCase | None
    ) -> list[dict[str, object]]:
        """Match independent container owner, immutable image and home identities."""
        owned_containers: list[dict[str, object]] = []
        for container in containers:
            if (
                case is not None
                and container.get("owner") == case.token
                and container.get("image") == self.config.image
                and container.get("home")
                == [str(Path(self.config.host_root) / "test-runs" / case.case_id)]
            ):
                owned_containers.append(container)
            elif case is not None and (
                container.get("owner") == case.token
                or container.get("id") == case.container_id
            ):
                msg = "Observed owned container identity changed"
                raise InterruptedError(msg)
        return owned_containers

    def _bind_observed_resources(
        self,
        case: NativeCase,
        owned_lobbies: list[dict[str, object]],
        owned_containers: list[dict[str, object]],
    ) -> None:
        """Bind discovered identities and require observed actual startup."""
        if owned_lobbies:
            observed = text(owned_lobbies[0].get("id"))
            if case.lobby_id is not None and case.lobby_id != observed:
                msg = "Lobby identity changed"
                raise NativeError(msg)
            case.lobby_id = observed
        if owned_containers:
            observed = text(owned_containers[0].get("id"))
            if case.container_id is not None and case.container_id != observed:
                msg = "Container identity changed"
                raise NativeError(msg)
            case.container_id = observed
            if owned_containers[0].get("running") is True:
                # Observing actual startup resolves a lost create response,
                # but an absent instantaneous scan never cancels dispatch.
                case.startup_resolved = True

    @staticmethod
    def _validate_container_activity(containers: list[dict[str, object]]) -> None:
        """Require complete discovery even when foreign activity is permitted."""
        for container in containers:
            if (
                type(container.get("running")) is not bool
                or type(container.get("paused")) is not bool
            ):
                msg = "Incomplete Docker activity discovery"
                raise NativeError(msg)

    def discover(
        self,
        deadline: float,
        case: NativeCase | None,
        *,
        enforce_ownership: bool = True,
    ) -> dict[str, object]:
        """Recover identities from independent markers, never a name alone."""
        if self.clock.now() >= deadline:
            msg = "Discovery phase deadline expired"
            raise NativeError(msg)
        try:
            _snapshot, lobbies, containers = self._snapshot_rows(deadline, case)
        except (NativeError, OSError, ValueError) as error:
            if enforce_ownership:
                self.interrupted = (
                    str(error)
                    if isinstance(error, NativeError)
                    else "Reliable discovery lost"
                )
                raise InterruptedError(self.interrupted) from error
            raise
        owned_lobbies = [
            lobby
            for lobby in lobbies
            if (
                case is not None
                and lobby.get("name") == case.case_id
                and lobby.get("profile") == self.config.profile
                and lobby.get("runner") == case.runner
                and lobby.get("pin_required") is True
            )
        ]
        owned_containers = self._owned_containers(containers, case)
        if len(owned_lobbies) > 1 or len(owned_containers) > 1:
            msg = "Ambiguous owned native resources"
            raise NativeError(msg)
        if case is not None:
            self._bind_observed_resources(case, owned_lobbies, owned_containers)
        unrelated = [v for v in lobbies if v not in owned_lobbies]
        self._validate_container_activity(containers)
        # Foreign family activity remains observed, never stopped or used as an
        # idle gate. Only a collision with this case's independently owned
        # namespace or an external connection to its lobby stops owned work.
        contention = bool(
            case is not None
            and (
                any(v.get("connected") != 0 for v in owned_lobbies)
                or any(v.get("name") == case.case_id for v in unrelated)
                or any(
                    str(Path(self.config.host_root) / "test-runs" / case.case_id)
                    in sequence(v.get("home"))
                    for v in containers
                    if v not in owned_containers
                )
            )
        )
        if contention and case is not None:
            self.interrupted = "Owned native resource collision detected"
            case.interruption = self.interrupted
            if enforce_ownership:
                msg = "Owned native resource collision detected"
                raise InterruptedError(msg)
        if (
            enforce_ownership
            and case is not None
            and owned_lobbies
            and owned_containers
            and owned_containers[0].get("running") is True
        ):
            try:
                require_running_pulse_route(self.service_health, case.lobby_id)
            except AudioObservationError as error:
                self.interrupted = str(error)
                raise InterruptedError(self.interrupted) from error
        self._record_pulse_exit(case, owned_lobbies, owned_containers)
        return {"lobbies": owned_lobbies, "containers": owned_containers}

    def _record_pulse_exit(
        self,
        case: NativeCase | None,
        owned_lobbies: list[dict[str, object]],
        owned_containers: list[dict[str, object]],
    ) -> None:
        """Retain exact Docker exit state from the paired Pulse snapshot."""
        if (
            case is not None
            and self.phase == case.name + ":scenario"
            and owned_lobbies
            and owned_containers
            and (actor := owned_containers[0]).get("running") is False
            and actor.get("paused") is False
            and actor.get("status") == "exited"
        ):
            case.pulse_exits.append(
                {
                    "origin": self.service_health_observations[-1],
                    "lobby_id": owned_lobbies[0]["id"],
                    "container_id": actor["id"],
                    "running": actor["running"],
                    "paused": actor["paused"],
                    "status": actor["status"],
                }
            )

    def _validate_case_requirements(self, name: str) -> None:
        """Refuse unavailable selected-case dependencies before creating identities."""
        if name not in ("frontend", "receivers"):
            emulator_case(name)
        if self.config.roots is None and name not in (
            "frontend",
            "receivers",
            "mrboom-mrboom",
        ):
            msg = "External media roots are required for the selected emulator"
            raise MediaError(msg)

    def _configure_case_options(
        self,
        options: dict[str, object],
        definition: CaseDefinition,
    ) -> None:
        """Declare bounded source logs and the fixed installed dispatcher command."""
        c = self.config
        if definition.source_log_directories:
            host = options["HostConfig"]
            if not isinstance(host, dict):
                message = "Invalid case host configuration"
                raise NativeError(message)
            host["Tmpfs"] = {
                str(SOURCE_LOG_ROOT): (
                    f"rw,noexec,nosuid,nodev,size={SOURCE_LOG_BYTES},"
                    f"uid={c.uid},gid={c.gid},mode=0700"
                ),
            }
        options["Cmd"] = native_session_command(definition.id)

    def make_case(self, name: str) -> NativeCase:
        """Use independent homes and collision-resistant capability identities."""
        if not self.config.session_required:
            message = "Image-only admission cannot create a session case"
            raise NativeError(message)
        self._validate_case_requirements(name)
        c = self.config
        case_id = self.run_id + "-" + str(len(self.cases) + 1).zfill(3) + "-" + name
        token = uuid.uuid4().hex + uuid.uuid4().hex
        env = [
            "LANG=en_US.UTF-8",
            "LC_ALL=en_US.UTF-8",
            "GOW_DEBUG=" + c.debug,
            "GOW_INTEGRATION_MODE=" + c.execution_mode,
            "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
            "GOW_NATIVE_LEASE=/home/retro/.native-control/lease",
            "GOW_NATIVE_FRONTEND_TIMEOUT=" + str(c.budgets.scenario),
        ]
        if c.development_snapshot is not None:
            env.append("GOW_DEVELOPMENT_SNAPSHOT=" + c.development_snapshot)
        if (
            name == "frontend"
            and c.image_selection.display_backend == "stock-labwc"
            and c.frontend_scope == "full"
        ):
            env.extend(
                key + "=" + value
                for key, value in (
                    ("GOW_NATIVE_KEYBOARD", "key-menu-once"),
                    ("GOW_NATIVE_KEYBOARD_RUN", case_id),
                    ("GOW_NATIVE_KEYBOARD_IMAGE", c.image),
                    ("GOW_NATIVE_KEYBOARD_BUILD_ID", c.build_id),
                    ("GOW_NATIVE_KEYBOARD_OWNER", token),
                )
            )
        options: dict[str, object] = {
            "Labels": {"io.gow.integration.owner": token},
            "HostConfig": {
                "IpcMode": "private",
                "Privileged": False,
                "ShmSize": 2 * 1024**3,
                "NetworkMode": "bridge",
                "CapAdd": ["NET_ADMIN", "SYS_NICE", "SYS_PTRACE"],
            },
        }
        definition = self.active_definition
        if definition is None:
            message = "Resolved integration recipe required before allocation"
            raise NativeError(message)
        self._configure_case_options(options, definition)
        if name == "receivers":
            # Scenario selection is owned by the installed shared dispatcher.
            env.extend(
                [
                    "GOW_INPUT_TRIAL_RESULTS=/home/retro/.native-evidence",
                    "GOW_INPUT_TRIAL_GATE=/home/retro/.native-control/lease",
                ]
            )
            env.extend(
                key + "=" + value
                for key, value in (
                    ("GOW_NATIVE_TRANSPORT", "stock-eight"),
                    ("GOW_NATIVE_TRANSPORT_RUN", case_id),
                    ("GOW_NATIVE_TRANSPORT_IMAGE", c.image),
                    ("GOW_NATIVE_TRANSPORT_BUILD_ID", c.build_id),
                    ("GOW_NATIVE_TRANSPORT_OWNER", token),
                )
            )
            if c.receiver_case is not None:
                env.append("GOW_INPUT_TRIAL_CASE=" + c.receiver_case)
        if any(case.identifier == name for case in EMULATOR_CASES):
            env.append("GOW_EMULATOR_NEGATIVE_CONTROL=" + c.negative_control)
            env.append("GOW_EMULATOR_CASE=" + name)
            if name == "mrboom-mrboom":
                env.append("GOW_MRBOOM_DISPLAY=" + c.mrboom_display)
            if self.selection_for(definition.id) is not None:
                env.append("GOW_EMULATOR_REPRODUCE=1")
        runner: dict[str, object] = {
            "type": "docker",
            "name": "GowNative" + self.run_id,
            "image": c.image,
            "mounts": (
                c.roots.wolf_mounts()
                if c.roots is not None and name != "mrboom-mrboom"
                else []
            )
            + [
                mount["source"] + ":" + mount["destination"] + ":ro"
                for mount in c.development_mounts
            ],
            "devices": ["/dev/uinput:/dev/uinput:rwm"],
            "env": env,
            "ports": [],
            "base_create_json": json.dumps(options, separators=(",", ":")),
        }
        payload: dict[str, object] = {
            "profile_id": c.profile,
            "name": case_id,
            "pin": [int(v) for v in str(int(uuid.uuid4().hex[:8], 16)).zfill(10)],
            "multi_user": False,
            "stop_when_everyone_leaves": False,
            "runner_state_folder": "test-runs/" + case_id,
            "runner": runner,
            "video_settings": {
                "width": c.requested_mode.width,
                "height": c.requested_mode.height,
                "refresh_rate": c.requested_mode.refresh,
                "wayland_render_node": c.render_node,
                "runner_render_node": c.render_node,
                "video_producer_buffer_caps": c.video_caps,
            },
            "audio_settings": {"channel_count": 2},
            "client_settings": {"run_uid": c.uid, "run_gid": c.gid},
        }
        return NativeCase(
            name=name,
            case_id=case_id,
            token=token,
            payload=payload,
            runner=runner,
            canonical_id=definition.id,
        )

    def _validate_container_process(
        self, case: NativeCase, container: dict[str, object]
    ) -> None:
        """Validate effective image, command, namespaces and supervisor capabilities."""
        config, host = (
            record(container.get("Config")),
            record(container.get("HostConfig")),
        )
        state = record(container.get("State"))
        if case.canonical_id is None:
            message = "Canonical integration recipe missing"
            raise NativeError(message)
        expected_command = native_session_command(case.canonical_id)
        if (
            config.get("Entrypoint") != ENTRYPOINT
            or config.get("Cmd") != expected_command
            or container.get("Image") != self.config.image
            or state.get("Running") is not True
        ):
            msg = "Effective image/command/supervisor mismatch"
            raise NativeError(msg)
        debug_entries = [
            value
            for value in sequence(config.get("Env", []))
            if text(value).startswith("GOW_DEBUG=")
        ]
        if debug_entries != ["GOW_DEBUG=" + self.config.debug]:
            message = "Effective container debug policy differs from selection"
            raise NativeError(message)
        added_caps = [
            text(v).removeprefix("CAP_") for v in sequence(host.get("CapAdd"))
        ]
        if (
            host.get("Privileged") is not False
            or host.get("PidMode") not in ("", "private")
            or host.get("IpcMode") != "private"
            or host.get("NetworkMode") != "bridge"
            or host.get("ShmSize") != 2 * 1024**3
            or sorted(added_caps) != ["NET_ADMIN", "SYS_NICE", "SYS_PTRACE"]
            or host.get("CapDrop") not in (None, [])
            or host.get("SecurityOpt") not in (None, [], ["no-new-privileges"])
        ):
            msg = "Effective namespace/capability/seccomp/shared-memory mismatch"
            raise NativeError(msg)

    def _validate_content_mounts(
        self,
        case: NativeCase,
        mounts: list[EffectiveMount],
        inspection: dict[str, object],
    ) -> None:
        """Keep shipped content unshadowed and external content read-only."""
        if case.name == "mrboom-mrboom" or self.config.roots is None:
            if inspection.get("content_roots") is not None or any(
                Path(mount.destination).is_relative_to("/home/retro/userdata/roms")
                or Path(mount.destination).is_relative_to("/home/retro/userdata/bios")
                for mount in mounts
            ):
                msg = "Shipped MrBoom content is shadowed by an external mount"
                raise NativeError(msg)
        else:
            canonical_roots = record(inspection.get("content_roots"))
            ContentRoots(
                text(canonical_roots.get("roms")), text(canonical_roots.get("bios"))
            ).validate_mounts(mounts)

    def _validate_container_mounts(  # noqa: C901 - independently refuse every effective mount mismatch.
        self,
        case: NativeCase,
        container: dict[str, object],
        inspection: dict[str, object],
    ) -> None:
        """Require exact homes and read-only content without source shadows."""
        mounts = [
            EffectiveMount.from_docker(v) for v in sequence(container.get("Mounts"))
        ]
        validate_development_mounts(
            mounts=[record(value) for value in sequence(container.get("Mounts"))],
            expected=self.config.development_mounts,
            mode=self.config.execution_mode,
        )
        self._validate_content_mounts(case=case, mounts=mounts, inspection=inspection)
        home = str(Path(self.config.host_root) / "test-runs" / case.case_id)
        for destination, source in (
            ("/home/retro", home),
            ("/run/udev", home + "/udev"),
        ):
            matches = [v for v in mounts if v.destination.rstrip("/") == destination]
            if (
                len(matches) != 1
                or matches[0].kind != "bind"
                or matches[0].source != source
                or matches[0].writable is not True
            ):
                msg = "Automatic native home/udev binding mismatch"
                raise NativeError(msg)
        local_runtime = Path(text(self.preflight.get("runtime_local")))
        host_runtime = Path(text(self.preflight.get("runtime_host")))
        fake_udev = [m for m in mounts if m.destination == "/usr/bin/fake-udev"]
        if (
            len(fake_udev) != 1
            or fake_udev[0].source != self.config.host_root + "/fake-udev"
            or fake_udev[0].kind != "bind"
        ):
            msg = "Automatic installed fake-udev binding missing or changed"
            raise NativeError(msg)
        for mount in mounts:
            destination = mount.destination.rstrip("/")
            if any(
                item["destination"] == destination
                for item in self.config.development_mounts
            ):
                continue
            if destination == str(SOURCE_LOG_ROOT):
                expected = self.active_definition
                declared = record(record(container.get("HostConfig")).get("Tmpfs", {}))
                options = declared.get(str(SOURCE_LOG_ROOT))
                if (
                    expected is None
                    or not expected.source_log_directories
                    or mount.kind != "tmpfs"
                    or mount.writable is not True
                    or options
                    != (
                        f"rw,noexec,nosuid,nodev,size={SOURCE_LOG_BYTES},"
                        f"uid={self.config.uid},gid={self.config.gid},mode=0700"
                    )
                ):
                    message = "Original source logs lack their admitted bounded tmpfs"
                    raise NativeError(message)
                continue
            if destination in (
                "/home/retro",
                "/run/udev",
                "/home/retro/userdata/roms",
                "/home/retro/userdata/bios",
                "/usr/bin/fake-udev",
            ):
                continue
            if destination == "/usr/nvidia":
                driver = record(self.preflight.get("driver_mount"))
                if mount.kind != "volume" or mount.source != driver.get("source"):
                    msg = "Native NVIDIA driver volume mismatch"
                    raise NativeError(msg)
                continue
            target = Path(destination)
            if (
                target.parent == local_runtime
                and re.fullmatch(r"(?:wayland-[0-9]+|pulse-socket)", target.name)
                and mount.kind == "bind"
                and mount.source == str(host_runtime / target.name)
            ):
                continue
            msg = "Unknown effective mount or packaged-source/stock shadow"
            raise NativeError(msg)

    def _validate_container_environment(
        self, case: NativeCase, config: dict[str, object]
    ) -> None:
        """Require exact UID/GID and diagnostic permissions without duplicate keys."""
        environment = [text(v) for v in sequence(config.get("Env"))]
        if (
            environment.count("PUID=" + str(self.config.uid)) != 1
            or environment.count("PGID=" + str(self.config.gid)) != 1
        ):
            msg = "Effective app UID/GID contract mismatch"
            raise NativeError(msg)
        for expected in sequence(record(case.payload.get("runner")).get("env")):
            setting = text(expected)
            key = setting.split("=", 1)[0]
            if [value for value in environment if value.split("=", 1)[0] == key] != [
                setting
            ]:
                msg = "Effective diagnostic permission/evidence environment mismatch"
                raise NativeError(msg)

    def _validate_container_devices(self, host: dict[str, object]) -> None:
        """Validate actual uinput access and the complete native device allowlist."""
        devices = [record(v) for v in sequence(host.get("Devices"))]
        if not any(
            v.get("PathOnHost") == "/dev/uinput"
            and v.get("PathInContainer") == "/dev/uinput"
            and set(text(v.get("CgroupPermissions"))) == set("rwm")
            for v in devices
        ):
            msg = "Effective native input permission missing"
            raise NativeError(msg)
        expected_rules = sorted(
            text(v) for v in sequence(self.preflight.get("device_rules"))
        )
        if (
            sorted(text(v) for v in sequence(host.get("DeviceCgroupRules")))
            != expected_rules
        ):
            msg = "Unknown or incomplete native device cgroup rules"
            raise NativeError(msg)
        device_pattern = (
            r"/dev/(?:uinput|input/event[0-9]+|hidraw[0-9]+|"
            r"dri/(?:card[0-9]+|renderD[0-9]+)|"
            r"nvidia(?:[0-9]+|ctl|-modeset|-uvm(?:-tools)?|"
            r"-caps/nvidia-cap[0-9]+))"
        )
        if any(
            v.get("PathOnHost") != v.get("PathInContainer")
            or not re.fullmatch(device_pattern, text(v.get("PathInContainer")))
            or not set(text(v.get("CgroupPermissions"))).issubset(set("rwm"))
            for v in devices
        ):
            msg = "Unknown native device access"
            raise NativeError(msg)

    def _validate_credentials(
        self, integrity: dict[str, object]
    ) -> list[dict[str, object]]:
        """Require inspected inventory and capability-free app credentials."""
        credentials = [record(v) for v in sequence(integrity.get("credentials"))]
        uinput = sequence(integrity.get("uinput"))
        userdata = record(integrity.get("userdata"))
        if (
            userdata.get("link") != "/home/retro/userdata"
            or len(sequence(userdata.get("identity"))) != INODE_ID_FIELDS
        ):
            msg = "Native userdata binding is not established"
            raise NativeError(msg)
        if (
            integrity.get("inventory") != self.config.inventory
            or integrity.get("supervisor_pid") != 1
            or integrity.get("effective_seccomp") != SECCOMP_FILTER
            or len(uinput) != DEVICE_ID_FIELDS
            or any(type(v) is not int or v < 0 for v in uinput)
        ):
            msg = "Incomplete packaged integrity/input observations"
            raise NativeError(msg)
        if not credentials or any(
            not proc_ids_match(v.get("Uid"), self.config.uid)
            or not proc_ids_match(v.get("Gid"), self.config.gid)
            or any(
                v.get(key) != "0000000000000000"
                for key in ("CapInh", "CapPrm", "CapEff", "CapAmb")
            )
            or v.get("NoNewPrivs") != "1"
            for v in credentials
        ):
            msg = "Incomplete capability-free app identity observations"
            raise NativeError(msg)
        return credentials

    def _validate_actor_lineage(self, actors: list[dict[str, object]]) -> None:
        """Prove all approved input actors descend from one pinned application root."""
        by_pid = {actor["pid"]: actor for actor in actors}
        roots = {actor["application_root_pid"] for actor in actors}
        if len(by_pid) != len(actors) or len(roots) != 1:
            msg = "Incomplete approved native uinput actor observations"
            raise NativeError(msg)
        root = next(iter(roots))
        if root not in by_pid or by_pid[root]["parent_pid"] != 1:
            msg = "Incomplete approved native uinput actor observations"
            raise NativeError(msg)
        for actor in actors:
            ancestor = actor["pid"]
            visited: set[object] = set()
            while ancestor != root:
                if ancestor in visited or ancestor not in by_pid:
                    msg = "Incomplete approved native uinput actor observations"
                    raise NativeError(msg)
                visited.add(ancestor)
                ancestor = by_pid[ancestor]["parent_pid"]

    def _validate_native_uinput(
        self, integrity: dict[str, object], credentials: list[dict[str, object]]
    ) -> None:
        """Require one retained stock creator and no raw input authority."""
        status = record(integrity.get("native_input"))
        sources = sequence(status.get("sources"))
        actors = [record(v) for v in sequence(integrity.get("uinput_actors"))]
        approved = sequence(integrity.get("approved_process_ids"))
        if (
            integrity.get("display_backend") != "stock-labwc"
            or status.get("display_backend") != "stock-labwc"
            or status.get("ready") is not True
            or status.get("worker_connected") is not False
            or status.get("app_uid") != self.config.uid
            or status.get("app_gid") != self.config.gid
            or status.get("route") != "stock-final-keyboard-to-LabWC-libinput"
            or any(
                status.get(key) != "native-parent-seat-to-LabWC-wayland"
                for key in ("parent_keyboard_route", "parent_pointer_route")
            )
            or len(sources) != 1
            or len(actors) != 1
            or not sequence(status.get("input_fds"))
            or approved != [item.get("pid") for item in credentials]
            or any(item.get("CapBnd") != "0000000000000000" for item in credentials)
        ):
            msg = (
                "Native final evdev, parent-seat routes "
                "or confined app observations missing"
            )
            raise NativeError(msg)
        final = record(sources[0])
        actor = actors[0]
        if (
            actor.get("pid") != final.get("source_pid")
            or actor.get("pid") not in approved
            or actor.get("retained_creator") is not True
            or actor.get("raw_node_authority") is not False
            or final.get("role") != "final"
            or final.get("name") != "batocera hotkeys"
            or status.get("compositor_pid") not in approved
        ):
            msg = "Native retained keyboard owner or display ancestry differs"
            raise NativeError(msg)

    def _validate_uinput_actors(
        self, integrity: dict[str, object], credentials: list[dict[str, object]]
    ) -> None:
        """Apply the selected native-retention or legacy raw-authority contract."""
        if self.config.image_selection.display_backend == "stock-labwc":
            self._validate_native_uinput(integrity, credentials)
            return
        approved = sequence(integrity.get("approved_process_ids"))
        actors = [record(v) for v in sequence(integrity.get("uinput_actors"))]
        if (
            not approved
            or any(type(pid) is not int or pid <= 1 for pid in approved)
            or len(set(approved)) != len(approved)
            or not actors
        ):
            msg = "Incomplete approved native uinput actor observations"
            raise NativeError(msg)
        for actor in actors:
            for key in (
                "pid",
                "parent_pid",
                "start_time_ticks",
                "application_root_pid",
            ):
                number = actor.get(key)
                minimum = 1 if key in ("pid", "application_root_pid") else 0
                if type(number) is not int or number <= minimum:
                    msg = "Incomplete approved native uinput actor observations"
                    raise NativeError(msg)
            if (
                actor.get("read_write") is not True
                or actor["pid"] not in approved
                or not any(c.get("pid") == actor["pid"] for c in credentials)
            ):
                msg = "Incomplete approved native uinput actor observations"
                raise NativeError(msg)
        self._validate_actor_lineage(actors)

    def inspect(self, case: NativeCase, deadline: float) -> None:
        """Validate current owned-container isolation and independently live actors."""
        inspection = self.call("inspect", deadline, case)
        container = record(inspection.get("container"))
        config, host = (
            record(container.get("Config")),
            record(container.get("HostConfig")),
        )
        self._validate_container_process(case, container)
        self._validate_container_mounts(case, container, inspection)
        self._validate_container_environment(case, config)
        self._validate_container_devices(host)
        if case.pulse_inspection is None:
            self._capture_pulse_inspection(case, container)
        integrity = self.call(
            "integrity", deadline, case, inventory=self.config.inventory
        )
        credentials = self._validate_credentials(integrity)
        self._validate_uinput_actors(integrity, credentials)
        case.isolation = {
            "private_pid_ipc_network": True,
            "default_seccomp": True,
            "shared_memory_bytes": host.get("ShmSize"),
            "capabilities": host.get("CapAdd"),
            "automatic_home_udev": True,
            "readonly_content": True,
            "effective_mounts": [
                {
                    "destination": mount.destination,
                    "kind": mount.kind,
                    "writable": mount.writable,
                }
                for mount in (
                    EffectiveMount.from_docker(value)
                    for value in sequence(container.get("Mounts"))
                )
            ],
            "packaged_integrity": integrity,
        }

    def _capture_pulse_inspection(
        self, case: NativeCase, container: dict[str, object]
    ) -> None:
        """Retain the owned container's actual Pulse configuration and bind."""
        target = Path(text(self.preflight.get("runtime_local"))) / "pulse-socket"
        mounts = [
            {key: mount.get(key) for key in ("Source", "Destination", "Type")}
            for value in sequence(container.get("Mounts"))
            if (mount := record(value)).get("Destination") == str(target)
        ]
        config = record(container.get("Config"))
        environment = [
            value
            for value in sequence(config.get("Env"))
            if text(value).partition("=")[0]
            in ("PULSE_SERVER", "PULSE_SINK", "PULSE_SOURCE")
        ]
        observation = {
            "container_id": container.get("Id"),
            "lobby_id": case.lobby_id,
            "environment": environment,
            "mounts": mounts,
            "origin": self.service_health_observations[-1],
        }
        case.pulse_inspection = observation
        try:
            require_inspected_pulse_route(
                proof=observation,
                health=self.service_health,
                preflight=self.preflight,
                identities=(case.lobby_id, case.container_id),
            )
        except AudioObservationError as error:
            message = "Pulse route is unproven for the inspected owned container"
            self.interrupted = message
            raise InterruptedError(message) from error

    def _retain_startup_observation(
        self, case: NativeCase, response: dict[str, object]
    ) -> None:
        """Retain bounded safe startup observations and reject fatal codes."""
        observation = startup_observation(response["startup_observation"])
        previous = case.startup_observations
        if not previous or previous[-1]["observation"] != observation:
            row: dict[str, object] = {
                "phase": self.phase,
                "observed": self.clock.now(),
                "observation": observation,
            }
            if len(previous) == MAX_STARTUP_OBSERVATIONS:
                previous[-1] = row
                case.startup_observations_truncated = True
            else:
                previous.append(row)
        if (
            self.phase == case.name + ":startup"
            and observation["container"] == "present"
        ):
            codes = sequence(record(observation["logs"])["failure_codes"])
            if codes:
                raise NativeError(
                    "Native startup failed: " + ", ".join(text(code) for code in codes)
                )

    def _retain_replay_media_failure(
        self, case: NativeCase, probe: dict[str, object]
    ) -> None:
        """Prefer attributable consuming-context refusal over host follow-on errors."""
        if (
            case.canonical_id is None
            or self.selection_for(case.canonical_id) is None
            or probe.get("status") != "failed"
            or "media" in probe
            or "media_consumption" in probe
        ):
            return
        selected_case = next(
            (item for item in EMULATOR_CASES if item.identifier == case.name), None
        )
        if selected_case is None or not self._emulator_identity_matches(
            probe, selected_case, control=self.config.negative_control
        ):
            return
        failure = probe.get("original_failure")
        observation = probe.get("failure_observation")
        if (
            not isinstance(failure, dict)
            or failure.get("class") != "MediaError"
            or failure.get("operation") != "media-selection"
            or not isinstance(observation, dict)
            or observation.get("boundary") != "media-selection"
            or observation.get("category") != "media"
        ):
            return
        if case.original_failure is not None and case.original_failure != failure:
            case.diagnostic_failures.append(case.original_failure)
        case.original_failure = failure

    def _retained_json_bytes(
        self, case: NativeCase, name: str, report_name: str, data: bytes
    ) -> bytes:
        """Project structured reports privately without dumping raw configuration."""
        value = record(json.loads(data))
        if name == report_name:
            case.report = value
            if name == "emulator-probe.json":
                self._retain_replay_media_failure(case, value)
                return (
                    json.dumps(_private_probe_evidence(value), sort_keys=True).encode()
                    + b"\n"
                )
        if name == "native-transport-consumers.json":
            case.transport_consumers = value
        # Separate required child/transport bytes retain their original encoding.
        if name == "integration-manifest.json":
            admit_manifest_case(
                value,
                get_case(text(case.canonical_id)),
                self.config.image_selection,
            )
        return data

    def _validate_capture_geometry(self, data: bytes) -> None:
        """Keep native capture dimensions tied to the immutable producer mode."""
        dimensions = png_identity(data)
        if (
            self.config.image_selection.display_backend == "stock-labwc"
            and dimensions
            != (self.config.requested_mode.width, self.config.requested_mode.height)
        ):
            msg = "Native capture differs from the requested producer geometry"
            raise NativeError(msg)

    def _retain_evidence_file(
        self,
        case: NativeCase,
        name: str,
        encoded: object,
        report_name: str,
        selected: Sequence[str],
    ) -> None:
        """Verify selected file identity before private exclusive publication."""
        if name not in selected:
            msg = "Unrequested remote evidence was returned"
            raise NativeError(msg)
        data = base64.b64decode(text(encoded), validate=True)
        if name in TRANSPORT_STDERR_FILES and len(data) > MAX_TRANSPORT_STDERR_BYTES:
            msg = "Private transport stderr exceeds its byte bound"
            raise NativeError(msg)
        key = case.name + "-" + name
        if key in case.source_bytes and case.source_bytes[key] != data:
            msg = "Published source evidence identity changed"
            raise NativeError(msg)
        case.source_bytes[key] = data
        # Structured producer reports pass the privacy projection before disk.
        # Required raw child streams and independent root receipts stay exact.
        retained = (
            self._retained_json_bytes(case, name, report_name, data)
            if name == report_name
            else data
        )
        if key not in case.captures:
            self._publish_artifact(key, retained)
            case.captures[key] = key
        if name == "native-transport-consumers.json":
            raw_key = case.name + "-native-transport-consumers-raw.json"
            if raw_key not in case.captures:
                self.artifacts.put(raw_key, data)
                case.captures[raw_key] = raw_key
        if name.endswith(".json") and name != report_name:
            self._retained_json_bytes(case, name, report_name, data)
        if name.endswith(".png"):
            self._validate_capture_geometry(data)

    def _append_frontend_collection_files(
        self,
        case: NativeCase,
        captures: list[str],
    ) -> None:
        """Append declared frontend and full receiver diagnostic artifacts."""
        if (
            case.name == "frontend"
            and self.config.image_selection.display_backend == "stock-labwc"
        ):
            captures.append("frontend-returned.png")
            if self.config.frontend_scope == "full":
                captures.extend(
                    (
                        "frontend-keyboard-before.png",
                        "frontend-keyboard-after-1.png",
                        "frontend-keyboard-after-2.png",
                    )
                )
            captures.extend(
                name + suffix
                for name in ("retroarch-wayland", "retroarch-x11")
                for suffix in (".png", ".log")
            )
        if case.name == "receivers" and self.config.receiver_case is None:
            captures.append("native-transport-consumers.json")
            captures.extend(TRANSPORT_STDERR_FILES)

    def _append_emulator_collection_files(
        self,
        case: NativeCase,
        captures: list[str],
    ) -> None:
        """Append bounded emulator, source-log and stock receipts."""
        if (
            self.active_definition is not None
            and self.active_definition.source_log_directories
        ):
            captures.append("source-log-containment.json")
            captures.append("duckstation-source-log-private.json")
        if case.name in ("psx-duckstation", "psx-duckstation-vulkan"):
            captures.append("duckstation-provider-actor.json")
        if any(item.identifier == case.name for item in EMULATOR_CASES):
            captures.append("launcher-output-private.json")
            captures.extend(
                (
                    "retroarch-metadata-private.json",
                    "duckstation-metadata-private.json",
                    "xemu-metadata-private.json",
                )
            )
        if case.name == "xbox360-xenia-canary":
            captures.extend(
                [
                    *(
                        "xenia-" + phase + "-" + name
                        for phase in ("fresh", "cold")
                        for name in EMULATOR_BOUNDARY_FILES
                    ),
                    "xenia-fresh-before-input.png",
                    "xenia-fresh-after-input.png",
                    "xenia-cold-before-input.png",
                    "xenia-cold-after-input.png",
                    "xenia-cold-emulator-before-exit.png",
                    "xenia-fresh-windows-observer.json",
                    "xenia-cold-windows-observer.json",
                    "xenia-fresh-launcher-private.json",
                    "xenia-cold-launcher-private.json",
                    "xenia-first-use-private.json",
                    "xenia-first-use-operation.json",
                ]
            )
            captures.extend(
                [
                    "emulator-failure-selected.png",
                    "xenia-failure-captures.json",
                    "xenia-failure-log-private.json",
                    "xenia-failure-setup-leaf-private.json",
                ]
                if self.config.image_selection.display_backend == "xwayland-openbox"
                else []
            )
        if case.name == "mrboom-mrboom":
            captures.extend([*MRBOOM_CAPTURES, "mrboom-launcher-private.json"])

    def _collection_files(self, case: NativeCase) -> tuple[str, list[str]]:
        """Declare the finite artifact inventory for this selected case and image."""
        report_name = (
            "frontend-probe.json"
            if case.name == "frontend"
            else "emulator-probe.json"
            if any(item.identifier == case.name for item in EMULATOR_CASES)
            else "transport-probe.json"
        )
        captures = (
            ["frontend-ready.png", "frontend-failure.png"]
            if case.name == "frontend"
            else [
                "emulator-before-exit.png",
                "emulator-failure.png",
                "selection.json",
                *(("observed-selection.json",) if case.name == XENIA_CASE else ()),
                *(() if case.name == XENIA_CASE else EMULATOR_BOUNDARY_FILES),
            ]
            if any(item.identifier == case.name for item in EMULATOR_CASES)
            else [*[name + ".png" for name in RECEIVER_CASES], "receiver-failure.png"]
        )
        self._append_emulator_collection_files(case, captures)
        self._append_frontend_collection_files(case, captures)
        if case.canonical_id is not None:
            captures.extend(
                requirement.name
                for requirement in get_case(case.canonical_id).evidence(
                    self.config.image_selection
                )
                if requirement.name == "resolution-contract.json"
                or requirement.name in XENIA_WINEBUS_EVIDENCE
            )
        selected = [
            "startup.json",
            "selected.log",
            "integration-manifest.json",
            report_name,
            *captures,
        ]
        return report_name, selected

    def collect(
        self, case: NativeCase, deadline: float, *, diagnose_missing: bool = False
    ) -> bool:
        """Transfer sanitized diagnostics and complete selected proof before removal."""
        report_name, selected = self._collection_files(case)
        response = self.call(
            "collect",
            deadline,
            case,
            files=selected,
            observe_incomplete=diagnose_missing,
            inventory=self.config.inventory,
        )
        if "startup_observation" in response:
            self._retain_startup_observation(case, response)
        files = record(response.get("files"))
        failures: list[str] = []
        acquisition_failures = sequence(response.get("collection_failures", []))
        if len(acquisition_failures) > len(selected):
            message = "Unbounded remote acquisition failure response"
            raise NativeError(message)
        for value in acquisition_failures:
            acquisition = record(value)
            if acquisition.get("name") not in selected:
                message = "Unrequested remote acquisition failure returned"
                raise NativeError(message)
            case.diagnostic_failures.append(acquisition)
        for unavailable in sequence(response.get("unavailable", [])):
            if unavailable not in selected:
                msg = "Unrequested remote evidence failure was returned"
                raise NativeError(msg)
            failures.append("Selected evidence unavailable: " + text(unavailable))
        # Validate and retain independent files even if the report is malformed.
        # Neither retention nor a structurally valid PNG asserts capture identity.
        for name, encoded in files.items():
            try:
                self._retain_evidence_file(case, name, encoded, report_name, selected)
            except (NativeError, OSError, ValueError, binascii.Error) as error:
                case.diagnostic_failures.append(
                    failure_record("retain-selected-evidence", error, {"name": name})
                )
                # Keep arbitrary JSON/decoder payloads out of the public report.
                failures.append(
                    str(error)
                    if isinstance(error, NativeError)
                    else "Malformed or unavailable selected evidence: " + name
                )
        failures.extend(self._retain_keyboard_observation(case, response))
        failures.extend(self._retain_transport_observation(case, response))
        failures.extend(
            self._retain_stock_game_receipt(
                case=case,
                response=response,
                report_received="emulator-probe.json" in files,
            )
        )
        if failures:
            raise NativeError("; ".join(failures))
        return "startup.json" in files

    def _retain_stock_game_receipt(
        self,
        case: NativeCase,
        response: dict[str, object],
        *,
        report_received: bool,
    ) -> list[str]:
        """Check fresh required receipts and retain available root observations."""
        failure = response.get("stock_game_stop_receipt_failure")
        if isinstance(failure, dict):
            case.diagnostic_failures.append(record(failure))
        available = "stock_game_stop_receipt" in response
        receipt = record(response["stock_game_stop_receipt"]) if available else {}
        applicable = (
            self.config.image_selection.display_backend == "stock-labwc"
            and case.name in STOCK_GAME_RECEIPT_CASES
        )
        missing = False
        if applicable and report_received and case.report is not None:
            definition = get_case(text(case.canonical_id))
            required = required_stock_game_receipt_phases(definition, case.report)
            missing = bool(required) and (
                any(phase not in receipt for phase in required)
                if case.name == XENIA_CASE
                else not available
            )
        if available:
            if case.name not in STOCK_GAME_RECEIPT_CASES:
                msg = "Unexpected stock gameStop receipt for another case"
                raise NativeError(msg)
            key = case.name + "-stock-game-stop-receipt.json"
            data = json.dumps(receipt, indent=2, sort_keys=True).encode() + b"\n"
            if case.stock_game_stop_receipt is not None and (
                case.stock_game_stop_receipt != receipt
            ):
                msg = "Independent stock gameStop receipt changed after publication"
                raise NativeError(msg)
            if key not in case.captures:
                self.artifacts.put(key, data)
                case.captures[key] = key
            case.stock_game_stop_receipt = receipt
        return (
            ["Independent stock gameStop receipt unavailable"]
            if failure is not None or missing
            else []
        )

    def _retain_keyboard_observation(
        self, case: NativeCase, response: dict[str, object]
    ) -> list[str]:
        """Retain separate root-plane evidence only after ordinary files survive."""
        failures: list[str] = []
        if self.config.frontend_scope == "display" and any(
            key in response
            for key in ("keyboard_source", "keyboard_inspection_failure")
        ):
            return ["Unexpected keyboard evidence in display frontend scope"]
        if "keyboard_source" in response:
            observed = record(response["keyboard_source"])
            if (
                case.keyboard_observation is not None
                and observed != case.keyboard_observation
            ):
                failures.append(
                    "Native keyboard root observation changed after completion"
                )
            elif case.keyboard_observation is None:
                case.keyboard_observation = observed
                key = case.name + "-keyboard-root.json"
                data = json.dumps(observed, sort_keys=True, indent=2).encode() + b"\n"
                self.artifacts.put(key, data)
                case.captures[key] = key
        if "keyboard_inspection_failure" in response:
            failures.append("Native keyboard independent root inspection refused")
            failure = response["keyboard_inspection_failure"]
            if isinstance(failure, dict):
                case.diagnostic_failures.append(failure)
                key = case.name + "-keyboard-inspection-failure.json"
                data = json.dumps(failure, sort_keys=True).encode() + b"\n"
                if key not in case.captures:
                    self._publish_artifact(key, data)
                    case.captures[key] = key
        return failures

    def _retain_transport_root_bytes(self, case: NativeCase, data: bytes) -> str:
        """Retain raw bytes before parsing, with finite bytewise deduplication."""
        prefix = case.name + "-native-transport-root-"
        publications = [name for name in case.captures if name.startswith(prefix)]
        previous = next(
            (name for name in publications if case.source_bytes.get(name) == data),
            None,
        )
        if previous is not None:
            return previous
        if len(publications) >= MAX_TRANSPORT_PUBLICATIONS:
            msg = "Root transport publication count exceeds finite phases"
            raise NativeError(msg)
        key = prefix + str(len(publications)) + "-raw.json"
        self.artifacts.put(key, data)
        case.captures[key] = key
        case.source_bytes[key] = data
        return key

    def _store_transport_observation(
        self, case: NativeCase, observed: dict[str, object]
    ) -> None:
        """Retain bounded root bytes before validating their owner-bound receipt."""
        data = base64.b64decode(text(observed.get("bytes_base64")), validate=True)
        if len(data) > MAX_TRANSPORT_PROOF_BYTES:
            msg = "Independent root transport bytes exceed their bound"
            raise NativeError(msg)
        key = self._retain_transport_root_bytes(case, data)
        receipt = record(json.loads(data))
        if (
            receipt != observed.get("receipt")
            or case.transport_binding is None
            or observed.get("binding") != case.transport_binding
            or receipt.get("binding") != case.transport_binding
        ):
            msg = "Independent root transport bytes or owner binding differ"
            raise NativeError(msg)
        previous = case.transport_observation
        if previous is not None:
            old = record(previous.get("receipt"))
            if old != receipt:
                before = sequence(old.get("cases"))
                after = sequence(receipt.get("cases"))
                if old.get("status") in ("passed", "failed", "aborted") or (
                    before != after[: len(before)]
                ):
                    msg = "Independent root transport proof changed after completion"
                    raise NativeError(msg)
        observed.pop("bytes_base64")
        observed["raw_path"] = key
        case.transport_observation = observed

    def _retain_transport_observation(
        self, case: NativeCase, response: dict[str, object]
    ) -> list[str]:
        """Keep independently read root bytes, including a truthful failed prefix."""
        present = any(
            key in response
            for key in ("transport_root", "transport_inspection_failure")
        )
        if not present:
            return []
        if case.name != "receivers":
            return ["Unexpected root transport diagnostic evidence"]
        failures: list[str] = []
        if "transport_root" in response:
            observed = record(response["transport_root"])
            try:
                self._store_transport_observation(case, observed)
            except (NativeError, OSError, ValueError, binascii.Error) as error:
                failures.append(
                    str(error)
                    if isinstance(error, NativeError)
                    else "Malformed independent root transport proof"
                )
        if "transport_inspection_failure" in response:
            failures.append("Independent root transport proof unavailable")
            failure = response["transport_inspection_failure"]
            if isinstance(failure, dict):
                case.diagnostic_failures.append(failure)
                prefix = case.name + "-transport-inspection-failure-"
                data = json.dumps(failure, sort_keys=True).encode() + b"\n"
                existing = [name for name in case.captures if name.startswith(prefix)]
                if not any(case.source_bytes.get(name) == data for name in existing):
                    key = prefix + str(len(existing)) + ".json"
                    self._publish_artifact(key, data)
                    case.source_bytes[key] = data
                    case.captures[key] = key
        return failures

    def validate_xenia(
        self,
        report: dict[str, object],
        consumption: dict[str, object],
        display: dict[str, object],
    ) -> None:
        """Keep Winebus/Linux discovery distinct from real Windows and guest proof."""
        if (
            consumption.get("input_source") != "stock-Winebus-Windows-SDL"
            or consumption.get("stock_exit_context") != "xenia"
            or not sequence(consumption.get("prefix_pad_readers"))
            or consumption.get("windows_samples") != "raw-and-mapped-press-axis-release"
            or record(consumption.get("environment")).get("suite_mapping_consumed")
            is not True
            or record(consumption.get("environment")).get("WINEARCH") != "win64"
            or record(report.get("windows_observer")).get("sampled_press_axis_release")
            is not True
            or any(
                display.get(key) is not True
                for key in ("selected_disc_open", "render_window", "non_dialog")
            )
        ):
            msg = "Xenia selected guest or real Windows sampling evidence incomplete"
            raise NativeError(msg)
        if self.config.image_selection.display_backend == "stock-labwc":
            validate_native_final_route(consumption)
        else:
            validate_legacy_stock_completion(report)

    def validate_duckstation(
        self,
        report: dict[str, object],
        profile: dict[str, object],
        consumption: dict[str, object],
        display: dict[str, object],
    ) -> None:
        """Require actual Qt/SDL observations, not libretro's driver/FD contract."""
        backend = record(report.get("backend_identity"))
        version = record(backend.get("reported_version"))
        tag, branch = version.get("tag"), version.get("branch")
        if (
            backend.get("variant") != "duckstation-qt"
            or backend.get("executable") != "/usr/bin/duckstation-qt"
            or backend.get("package_source")
            != (
                DUCKSTATION_PACKAGE_SOURCE
                if StockContract(self.config.image_selection).legacy
                else None
            )
            or version.get("argument") != "-version"
            or version.get("exit_code") != 1
            or not isinstance(tag, str)
            or not isinstance(branch, str)
            or re.fullmatch(r"[A-Za-z0-9._+-]{0,80}", tag) is None
            or re.fullmatch(r"[A-Za-z0-9._+-]{0,80}", branch) is None
            or version.get("output") != f"DuckStation Version {tag} ({branch})"
        ):
            msg = "Actual DuckStation version/source observation missing"
            raise NativeError(msg)
        renderer = record(report.get("renderer"))
        expected_renderer = emulator_case(text(report.get("case"))).renderer
        visual = renderer.get("visual_argument")
        pinned = record(record(report.get("transition")).get("emulator"))
        visual_valid = (
            (
                isinstance(visual, str)
                and re.fullmatch(r"0x[0-9a-f]+", visual) is not None
                and 0 < int(visual, 16) <= UINT32_MAX
            )
            if expected_renderer == "OpenGL"
            and self.config.image_selection.display_backend != "stock-labwc"
            else visual is None
        )
        if (
            renderer.get("selected") != expected_renderer
            or renderer.get("active")
            not in (
                ("OpenGL", "OpenGLES") if expected_renderer == "OpenGL" else ("Vulkan",)
            )
            or renderer.get("activation")
            != "pinned-open-file-device-context-hw-framebuffer"
            or renderer.get("discovery")
            != (
                "live-egl-x11"
                if expected_renderer == "OpenGL"
                and self.config.image_selection.display_backend != "stock-labwc"
                else "not-run"
            )
            or not visual_valid
            or renderer.get("pid") != pinned.get("pid")
            or renderer.get("start") != pinned.get("start")
        ):
            msg = (
                "DuckStation selected/active renderer or Qt correction evidence differs"
            )
            raise NativeError(msg)
        if self.config.image_selection.display_backend == "stock-labwc" and (
            renderer.get("qt_platform") != "wayland"
            or renderer.get("qt_platform_plugin")
            != "/usr/lib/qt6/plugins/platforms/libqwayland.so"
            or display.get("protocol") != "wayland"
            or display.get("active_toplevel_count") != 1
        ):
            msg = "Actual native DuckStation Qt platform/surface evidence missing"
            raise NativeError(msg)
        bios = record(record(report.get("prerequisites")).get("bios"))
        bios_files = [sequence(value) for value in sequence(bios.get("identity"))]
        topology = record(consumption.get("consumer_topology"))
        environment = record(consumption.get("environment"))
        mapping = record(consumption.get("generated_mapping"))
        index = profile.get("sdl_index")
        if (
            bios.get("status") != "available"
            or not bios_files
            or (
                not StockContract(self.config.image_selection).legacy
                and bios.get("fast_boot") is not True
            )
            or any(
                len(row) != BIOS_REGION_PATH_FIELDS
                or not isinstance(row[0], str)
                or not row[0]
                or not isinstance(row[1], str)
                or not Path(row[1]).is_relative_to("/userdata/bios")
                or ".." in Path(row[1]).parts
                for row in bios_files
            )
            or consumption.get("input_source") != "SDL"
            or consumption.get("stock_exit_context") != "duckstation"
            or type(index) is not int
            or index != 0
            or topology.get("discovered_joysticks") != 1
            or topology.get("configured_player_index") != 0
            or topology.get("index_basis") != "single-observed-suite-pad"
            or sequence(topology.get("opened_joysticks"))
            != [sequence(consumption.get("pad_device"))]
            or environment.get("sdl_mapping_guid") != profile.get("guid")
            or environment.get("SDL_JOYSTICK_HIDAPI") != "0"
            or environment.get("XDG_CONFIG_HOME") != "/userdata/system/configs"
            or environment.get("suite_mapping_consumed") is not True
            or bios.get("stock_configured_route") is not True
            or any(
                mapping.get("InputSources." + key) != value
                for key, value in (
                    ("SDL", "true"),
                    ("Evdev", "false"),
                    ("XInput", "false"),
                    ("RawInput", "false"),
                )
            )
            or mapping.get("Pad1.Type") != "DigitalController"
            or mapping.get("Pad1.Start") != f"SDL-{index}/Start"
            or mapping.get("Pad1.Cross") != f"SDL-{index}/A"
            or any(
                display.get(key) is not True
                for key in ("selected_disc_open", "render_window", "non_dialog")
            )
        ):
            msg = "DuckStation disc/render/firmware/SDL evidence incomplete"
            raise NativeError(msg)

    @staticmethod
    def _validate_native_xemu_display(
        report: dict[str, object],
        consumption: dict[str, object],
        display: dict[str, object],
        version: dict[str, object],
    ) -> None:
        """Require authenticated native surface, actor and owned boot evidence."""
        actor = record(display.get("actor"))
        emulator = record(record(report.get("transition")).get("emulator"))
        compositor = record(display.get("compositor"))
        discovery = record(consumption.get("production_discovery"))
        discovered_actor = record(discovery.get("emulator"))
        if (
            display.get("protocol") != "wayland"
            or display.get("app_id") != "app.xemu.xemu"
            or display.get("title") != "xemu | v" + text(version.get("version"))
            or any(
                type(display.get(key)) is not int or display.get(key) != 1
                for key in (
                    "toplevel_count",
                    "active_toplevel_count",
                    "fullscreen_toplevel_count",
                )
            )
            or display.get("unique_active_fullscreen") is not True
            or display.get("actor_unchanged") is not True
            or actor != emulator
            or consumption.get("display_protocol") != "wayland"
            or discovery.get("status") != "passed"
            or discovery.get("diagnostic_registration") is not False
            or any(
                discovered_actor.get(key) != actor.get(key) for key in ("pid", "start")
            )
            or any(
                type(compositor.get(key)) is not int or number(compositor.get(key)) <= 1
                for key in ("pid", "start")
            )
            or display.get("listener_authentication")
            != "SO_PEERCRED-owned-compositor-listener"
            or display.get("pid_window_join")
            != "not provided by foreign-toplevel protocol"
            or display.get("modal_transient_ancestry")
            != "not provided by foreign-toplevel protocol"
            or "non_dialog" in display
        ):
            msg = "Native xemu surface or independent actor evidence incomplete"
            raise NativeError(msg)
        validate_native_final_route(consumption)
        if consumption.get("boot_fixture") != {
            "setting": "xbox.xemu_bootanim",
            "generated_skip_boot_anim": True,
            "scope": "private disposable userdata only",
        }:
            msg = "Native xemu owned stock fast-boot fixture is missing"
            raise NativeError(msg)

    def validate_xemu(
        self,
        report: dict[str, object],
        consumption: dict[str, object],
        display: dict[str, object],
    ) -> None:
        """Require stock Xbox files and independently observed SDL3 consumption."""
        backend = record(report.get("backend_identity"))
        version = record(backend.get("reported_version"))
        if (
            backend.get("variant") != "xemu"
            or backend.get("executable") != "/usr/bin/xemu"
            or backend.get("package_source")
            != (
                XEMU_PACKAGE_SOURCE
                if StockContract(self.config.image_selection).legacy
                else None
            )
            or version.get("argument") != "-version"
            or type(version.get("exit_code")) is not int
            or version.get("exit_code") != 0
            or version.get("disposable_config") is not True
            or tuple(version.get(key) for key in ("version", "revision", "date"))
            != StockContract(self.config.image_selection).xemu_version
        ):
            msg = "Actual xemu metadata/helper observation missing"
            raise NativeError(msg)
        disc_format = record(display.get("disc_format"))
        image_size = disc_format.get("image_size")
        root_sector = disc_format.get("root_directory_sector")
        root_size = disc_format.get("root_directory_size")
        media_identity = disc_format.get("media_identity")
        if (
            disc_format.get("format") != "xdvdfs"
            or type(disc_format.get("sector_size")) is not int
            or disc_format.get("sector_size") != XISO_SECTOR_SIZE
            or type(disc_format.get("volume_offset")) is not int
            or disc_format.get("volume_offset") != XISO_VOLUME_OFFSET
            or type(image_size) is not int
            or type(root_sector) is not int
            or type(root_size) is not int
            or not isinstance(media_identity, str)
            or media_identity != record(report.get("media")).get("identity")
        ):
            msg = "Selected xemu XISO structure evidence incomplete"
            raise NativeError(msg)
        if (
            image_size < XISO_VOLUME_OFFSET + XISO_SECTOR_SIZE
            or not 0 <= root_sector <= UINT32_MAX
            or not 0 <= root_size <= UINT32_MAX
            or root_sector * XISO_SECTOR_SIZE + root_size > image_size
        ):
            msg = "Selected xemu XISO descriptor/root extent invalid"
            raise NativeError(msg)
        prerequisites = record(report.get("prerequisites"))
        for key, path in (
            ("mcpx", "/userdata/bios/mcpx_1.0.bin"),
            ("bios", "/userdata/bios/Complex_4627.bin"),
        ):
            firmware = record(prerequisites.get(key))
            if (
                firmware.get("status") != "available"
                or firmware.get("readonly") is not True
                or firmware.get("path") != path
            ):
                msg = "Eligible Xbox disc requires read-only firmware"
                raise NativeError(msg)
        hdd = record(prerequisites.get("hdd"))
        state = record(report.get("disposable_state"))
        expected_state = {
            "hdd": "/userdata/saves/xbox/xbox_hdd.qcow2",
            "eeprom": "/userdata/saves/xbox/xemu_eeprom.bin",
            "config": _XEMU_CONFIG_PATH,
            "saves": "/userdata/saves/xbox",
            "cache": "/userdata/system/cache",
        }
        if (
            hdd.get("status") != "available"
            or hdd.get("route") != "stock"
            or hdd.get("source_identity") != "/usr/share/xemu/data/xbox_hdd.qcow2"
            or hdd.get("source_readonly") is not True
            or hdd.get("use_disposition") != XEMU_HDD_USE
            or hdd.get("owned_copy") is not True
            or state.get("identity_verified") is not True
            or state.get("production_state_copied") is not False
            or any(state.get(key) != path for key, path in expected_state.items())
        ):
            msg = "Qualified stock HDD/disposable Xbox state missing"
            raise NativeError(msg)
        environment = record(consumption.get("environment"))
        mapping = record(consumption.get("generated_mapping"))
        files = record(consumption.get("configured_files"))
        sdl = record(consumption.get("sdl_object"))
        topology = record(consumption.get("consumer_topology"))
        gamepads = topology.get("discovered_gamepads")
        guid = environment.get("sdl_mapping_guid")
        native = self.config.image_selection.display_backend == "stock-labwc"
        if native:
            self._validate_native_xemu_display(
                report=report,
                consumption=consumption,
                display=display,
                version=version,
            )
        if (
            consumption.get("input_source") != "SDL3"
            or consumption.get("stock_exit_context") != "xemu"
            or consumption.get("config_path") != expected_state["config"]
            or sdl.get("status") != "mapped"
            or sdl.get("inventory_path")
            != StockContract(self.config.image_selection).sdl3
            or not re.fullmatch(r"[a-f0-9]{32}", text(guid))
            or mapping.get("input.bindings.port1") != guid
            or topology.get("guid") != guid
            or type(gamepads) is not int
            or not 1 <= gamepads <= MAX_GAMEPADS
            or topology.get("matching_guid_gamepads") != 1
            or topology.get("suite_device_matched") is not True
            or environment.get("suite_mapping_consumed") is not True
            or environment.get("XDG_CONFIG_HOME") != "/userdata/system/configs"
            or environment.get("LC_NUMERIC") != "C"
            or files.get("flashrom_path") != "/userdata/bios/Complex_4627.bin"
            or files.get("bootrom_path") != "/userdata/bios/mcpx_1.0.bin"
            or files.get("hdd_path") != expected_state["hdd"]
            or files.get("eeprom_path") != expected_state["eeprom"]
            or files.get("dvd_identity") != record(report.get("media")).get("identity")
            or any(
                display.get(key) is not True
                for key in (
                    ("selected_disc_open", "render_window")
                    if native
                    else ("selected_disc_open", "render_window", "non_dialog")
                )
            )
        ):
            msg = "xemu stock TOML/disc/SDL3 consumer evidence incomplete"
            raise NativeError(msg)

    def _validate_native_consumers(
        self,
        case: NativeCase,
        report: dict[str, object],
        status: dict[str, object],
    ) -> None:
        """Require logical protocols, exact selected contexts and real X11 identity."""
        protocols = (("wayland", "wayland"), ("x11", "gl_sdl"))
        command_prefix = [
            "/usr/bin/retroarch",
            "--menu",
            "--verbose",
            "--config",
            "/etc/retroarch.cfg",
            "--appendconfig",
        ]
        consumers = [record(value) for value in sequence(report.get("consumers"))]
        if len(consumers) != len(protocols):
            msg = "Native Wayland/X11 consumer observations are incomplete"
            raise NativeError(msg)
        for consumer, (protocol, context) in zip(consumers, protocols, strict=True):
            name = "retroarch-" + protocol
            identity = record(consumer.get("process"))
            cleanup = record(consumer.get("cleanup"))
            command = sequence(consumer.get("argv"))
            pid, start = identity.get("pid"), identity.get("start")
            if (
                consumer.get("status") != "passed"
                or consumer.get("name") != name
                or consumer.get("executable") != "/usr/bin/retroarch"
                or command[: len(command_prefix)] != command_prefix
                or len(command) != len(command_prefix) + 1
                or consumer.get("display_protocol") != protocol
                or consumer.get("observed_gl_context") != context
                or consumer.get("capture") != name + ".png"
                or consumer.get("log") != name + ".log"
                or case.name + "-" + name + ".log" not in case.captures
                or identity.get("uid") != self.config.uid
                or identity.get("gid") != self.config.gid
                or identity.get("ancestor") != status.get("compositor_pid")
                or identity.get("capability_free") is not True
                or identity.get("no_new_privileges") is not True
                or type(pid) is not int
                or pid <= 1
                or type(start) is not int
                or start <= 0
                or cleanup.get("owned_group_terminated") is not True
                or type(cleanup.get("returncode")) is not int
                or cleanup.get("natural_game_exit") != "not tested"
            ):
                msg = "Native stock consumer identity, display or cleanup differs"
                raise NativeError(msg)
            if protocol == "x11":
                window = record(consumer.get("x11_window"))
                listener = record(window.get("listener"))
                if (
                    consumer.get("pid_window_join") != "authenticated-X11-window"
                    or window.get("pid") != pid
                    or window.get("start") != start
                    or type(window.get("window")) is not int
                    or number(window.get("window")) <= 0
                    or window.get("active") is not True
                    or listener.get("uid") != self.config.uid
                    or listener.get("gid") != self.config.gid
                    or listener.get("pid") != status.get("compositor_pid")
                    or listener.get("start") != status.get("compositor_start")
                    or listener.get("executable") != "/usr/bin/labwc"
                    or listener.get("authentication")
                    != "SO_PEERCRED-owned-compositor-listener"
                ):
                    msg = (
                        "Native X11 consumer window or owned listener identity differs"
                    )
                    raise NativeError(msg)
            elif (
                consumer.get("pid_window_join")
                != "not provided by foreign-toplevel protocol"
                or consumer.get("x11_window") is not None
            ):
                msg = "Native Wayland consumer window evidence differs"
                raise NativeError(msg)

    @staticmethod
    def _validate_keyboard_mapping(
        details: dict[str, object], node: str, final_pid: object, *, present: bool
    ) -> None:
        """Require actual unchanged stock default-context admission or revocation."""
        context = sequence(details.get("context"))
        mappings = [sequence(item) for item in sequence(details.get("mappings"))]
        if (
            details.get("pid") != final_pid
            or len(context) != STOCK_DBUS_PAIR_FIELDS
            or context[0] != "emulationstation"
            or record(context[1]).get("menu") != KEY_SPACE
            or any(
                len(item) != STOCK_DBUS_PAIR_FIELDS or not sequence(item[0])
                for item in mappings
            )
        ):
            msg = "Native keyboard stock default context differs"
            raise NativeError(msg)
        selected = [item for item in mappings if sequence(item[0])[0] == node]
        if not present and not selected:
            return
        if present and len(selected) == 1:
            association = sequence(selected[0][1])
            if len(association) == STOCK_DBUS_PAIR_FIELDS and record(
                association[1]
            ) == {"139": "menu"}:
                return
        msg = "Native keyboard stock admission or revocation differs"
        raise NativeError(msg)

    @staticmethod
    def _validate_keyboard_edges(observations: dict[str, object], node: str) -> None:
        """Admit exactly the raw139 and same-final57 ordered down/up observations."""
        raw = [sequence(item) for item in sequence(observations.get("raw"))]
        final = [sequence(item) for item in sequence(observations.get("final"))]
        if (
            [item[1:] for item in raw] != [[139, 1], [139, 0]]
            or [item[1:] for item in final] != [[57, 1], [57, 0]]
            or any(
                len(item) != KEYBOARD_EVENT_FIELDS
                or type(item[0]) is not int
                or number(item[0]) <= 0
                for item in (*raw, *final)
            )
            or observations.get("neutral") is not True
        ):
            msg = "Native keyboard raw or same-final edges are incomplete"
            raise NativeError(msg)
        if not (
            number(raw[0][0])
            <= number(final[0][0])
            <= number(raw[1][0])
            <= number(final[1][0])
        ):
            msg = "Native keyboard raw and final edge ordering differs"
            raise NativeError(msg)
        added, removed = (
            record(observations.get("add")),
            record(observations.get("remove")),
        )
        if (
            added.get("action") != "add"
            or removed.get("action") != "remove"
            or added.get("node") != node
            or removed.get("node") != node
            or number(added.get("monotonic_ns")) >= number(removed.get("monotonic_ns"))
        ):
            msg = "Native keyboard matching ADD and REMOVE observations differ"
            raise NativeError(msg)

    def _validate_native_keyboard(
        self, case: NativeCase, report: dict[str, object]
    ) -> None:
        """Join root-authenticated phase evidence to pending, immutable UI samples."""
        challenge = record(report.get("keyboard_source"))
        root = record(case.keyboard_observation)
        receipt = record(root.get("receipt"))
        history = [record(value) for value in sequence(receipt.get("root_phases"))]
        phases = [record(value) for value in sequence(challenge.get("phases"))]
        expected_phases = ["live", "down", "up", "withdrawn"]
        source, final = record(root.get("source")), record(root.get("final"))
        configuration = record(challenge.get("configuration"))
        cleanup = record(receipt.get("cleanup"))
        if (
            case.keyboard_binding is None
            or root.get("binding") != case.keyboard_binding
            or receipt.get("binding") != case.keyboard_binding
            or root.get("phase") != "withdrawn"
            or root.get("source_live") is not False
            or root.get("pending_admission") is True
            or challenge.get("status") != "observed"
            or challenge.get("visual_review") != "pending"
            or challenge.get("shortcut_transition") != "pending-visual-review"
            or challenge.get("expected_transition") != "no MAIN MENU to MAIN MENU"
            or configuration
            != record(record(receipt.get("focus")).get("configuration"))
            or configuration.get("start") != {"type": "key", "id": 32, "value": 1}
            or [item.get("phase") for item in history] != expected_phases
            or [item.get("phase") for item in phases] != expected_phases
            or cleanup.get("errors") != []
            or any(
                cleanup.get(key) is not True
                for key in (
                    "holder_reaped",
                    "creator_absent",
                    "node_absent",
                    "metadata_absent",
                    "sysname_absent",
                    "mapping_absent",
                    "final_neutral",
                    "same_final",
                )
            )
        ):
            msg = (
                "Native keyboard authenticated source, cleanup "
                "or pending UI evidence differs"
            )
            raise NativeError(msg)
        for index, (snapshot, phase) in enumerate(zip(history, phases, strict=True)):
            if (
                snapshot.get("source") != source
                or snapshot.get("final") != final
                or phase.get("final") != final
                or phase.get("binding") != case.keyboard_binding
                or record(phase.get("root_observation")).get("phase")
                != expected_phases[index]
                or snapshot.get("source_live") is not (index < KEYBOARD_LIVE_PHASES)
                or snapshot.get("pending_admission") is True
                or len(sequence(snapshot.get("creators")))
                != KEYBOARD_FINAL_CREATORS + (index < KEYBOARD_LIVE_PHASES)
            ):
                msg = (
                    "Native keyboard phase identity or final evdev preservation differs"
                )
                raise NativeError(msg)
        observations = record(receipt.get("observations"))
        node = text(source.get("node"))
        self._validate_keyboard_edges(observations, node)
        for key, present in (("details_admitted", True), ("details_withdrawn", False)):
            self._validate_keyboard_mapping(
                details=record(observations.get(key)),
                node=node,
                final_pid=final.get("source_pid"),
                present=present,
            )
        before = record(challenge.get("before"))
        after = [record(value) for value in sequence(challenge.get("after"))]
        captures = [record(value) for value in sequence(report.get("captures"))]
        if (
            len(after) != KEYBOARD_AFTER_CAPTURES
            or any(captures.count(item) != 1 for item in (before, *after))
            or not (
                captures.index(before)
                < captures.index(after[0])
                < captures.index(after[1])
            )
            or any(item.get("visual_review") != "pending" for item in (before, *after))
            or not (
                number(before.get("captured_monotonic_ns"))
                < number(history[1].get("monotonic_ns"))
                <= number(history[2].get("monotonic_ns"))
                < number(after[0].get("captured_monotonic_ns"))
                < number(after[1].get("captured_monotonic_ns"))
                < number(history[3].get("monotonic_ns"))
            )
        ):
            msg = (
                "Native keyboard baseline and after snapshots are not fresh and ordered"
            )
            raise NativeError(msg)

    def _validate_native_frontend(
        self, case: NativeCase, report: dict[str, object]
    ) -> list[dict[str, object]]:
        """Validate confined candidate and same-frontend return capture observations."""
        frontend = record(report.get("frontend"))
        status = record(report.get("transport"))
        integrity = record(record(case.isolation).get("packaged_integrity"))
        approved = sequence(integrity.get("approved_process_ids"))
        flag = sequence(frontend.get("ready_flag_identity"))
        expected = [record(item) for item in sequence(report.get("captures"))]
        capture_names: tuple[str, ...] = (
            "frontend-ready",
            "retroarch-wayland",
            "retroarch-x11",
            "frontend-returned",
            "frontend-keyboard-before",
            "frontend-keyboard-after-1",
            "frontend-keyboard-after-2",
        )
        if self.config.frontend_scope == "display":
            capture_names = capture_names[:4]
        if (
            status != integrity.get("native_input")
            or frontend.get("pid") not in approved
            or frontend.get("ancestor") != status.get("compositor_pid")
            or frontend.get("uid") != self.config.uid
            or frontend.get("gid") != self.config.gid
            or frontend.get("capability_free") is not True
            or frontend.get("no_new_privileges") is not True
            or frontend.get("active_app_id") != "emulationstation"
            or frontend.get("pid_window_join")
            != "not provided by foreign-toplevel protocol"
            or frontend.get("executable") != "emulationstation"
            or frontend.get("initialization_candidate") is not True
            or frontend.get("visual_review") != "pending"
            or "completed_initialization" in frontend
            or record(report.get("returned_frontend")) != frontend
            or len(flag) != INODE_ID_FIELDS
            or flag[2] != self.config.uid
            or len(expected) != len(capture_names)
            or expected[0].get("path") != "frontend-ready.png"
            or expected[0].get("width") != self.config.requested_mode.width
            or expected[0].get("height") != self.config.requested_mode.height
            or expected[0].get("producer_refresh") != self.config.requested_mode.refresh
        ):
            msg = (
                "Native frontend candidate, return, producer "
                "or independent identity differs"
            )
            raise NativeError(msg)
        self._validate_native_consumers(case, report, status)
        if self.config.frontend_scope == "full":
            self._validate_native_keyboard(case, report)
        elif (
            "keyboard_source" in report
            or case.keyboard_binding is not None
            or case.keyboard_observation is not None
            or any("keyboard" in name for name in case.captures)
        ):
            msg = "Unexpected keyboard evidence in display frontend scope"
            raise NativeError(msg)
        by_name = {text(capture.get("path")): capture for capture in expected}
        if set(by_name) != {name + ".png" for name in capture_names}:
            msg = "Native consumer capture identities are missing or duplicated"
            raise NativeError(msg)
        positions = {
            text(capture.get("path")): index for index, capture in enumerate(expected)
        }
        overlays = [
            positions[name + ".png"] for name in ("retroarch-wayland", "retroarch-x11")
        ]
        ordered = (
            (
                "frontend-ready",
                "frontend-keyboard-before",
                "frontend-keyboard-after-1",
                "frontend-keyboard-after-2",
            )
            if self.config.frontend_scope == "full"
            else ("frontend-ready",)
        )
        indices = [positions[name + ".png"] for name in ordered]
        if not (
            indices == sorted(indices)
            and indices[-1]
            < min(overlays)
            <= max(overlays)
            < positions["frontend-returned.png"]
        ):
            msg = "Native capture order differs from selected frontend scope"
            raise NativeError(msg)
        if self.config.frontend_scope == "display" and overlays != sorted(overlays):
            msg = "Display scope requires Wayland then X11 capture order"
            raise NativeError(msg)
        for capture in expected:
            if (
                capture.get("width") != self.config.requested_mode.width
                or capture.get("height") != self.config.requested_mode.height
                or capture.get("producer_refresh") != self.config.requested_mode.refresh
            ):
                msg = "Native consumer capture differs from the actual session mode"
                raise NativeError(msg)
        return expected

    def _validate_frontend(self, report: dict[str, object]) -> list[dict[str, object]]:
        """Validate actual frontend readiness and pinned final input ownership."""
        frontend, transport = (
            record(report.get("frontend")),
            record(report.get("transport")),
        )
        if (
            frontend.get("active_window") is not True
            or frontend.get("completed_initialization") is not True
            or frontend.get("pinned_final_source_live") is not True
            or frontend.get("executable") != "emulationstation"
            or len(sequence(frontend.get("ready_flag_identity"))) != INODE_ID_FIELDS
            or transport.get("ready") is not True
            or transport.get("worker_connected") is not True
        ):
            msg = "Normal frontend readiness or final worker evidence missing"
            raise NativeError(msg)
        final = record(transport.get("final"))
        approved = sequence(transport.get("approved_process_ids"))
        flag = sequence(frontend.get("ready_flag_identity"))
        if (
            transport.get("app_uid") != self.config.uid
            or final.get("role") != "final"
            or final.get("name") != "batocera hotkeys"
            or final.get("source_pid") not in approved
            or frontend.get("pid") not in approved
            or flag[2] != self.config.uid
            or not re.fullmatch(r"input[0-9]+", text(final.get("sysname")))
            or not re.fullmatch(r"/dev/input/event[0-9]+", text(final.get("node")))
        ):
            msg = "Pinned frontend/final-source observation is incomplete"
            raise NativeError(msg)
        expected = [record(v) for v in sequence(report.get("captures"))]
        if len(expected) != 1 or expected[0].get("path") != "frontend-ready.png":
            msg = "Normal frontend readiness capture missing"
            raise NativeError(msg)
        return expected

    def _validate_pad_discovery(self, report: dict[str, object]) -> None:
        """Require actual pad classification and mapped stock libraries."""
        profile = record(report.get("profile"))
        discovery = record(report.get("pad_discovery"))
        publication = record(discovery.get("publication"))
        if (
            sequence(discovery.get("event_device"))
            != sequence(profile.get("event_device"))
            or discovery.get("discovery_mode") != {"udev_selected": True}
            or record(publication.get("properties")).get("ID_INPUT") != "1"
            or record(publication.get("properties")).get("ID_INPUT_JOYSTICK") != "1"
            or publication.get("classifier_path") != "/usr/bin/udevadm"
        ):
            msg = "Stock suite-pad classification/discovery evidence missing"
            raise NativeError(msg)
        for key, path in (
            ("sdl_object", StockContract(self.config.image_selection).sdl2),
            ("udev_object", "/lib/libudev.so.1.6.3"),
        ):
            loaded = record(discovery.get(key))
            if loaded.get("status") != "mapped" or loaded.get("inventory_path") != path:
                msg = "Loaded discovery library differs from stock inventory"
                raise NativeError(msg)

    def _validate_native_exit(
        self, case: NativeCase, report: dict[str, object], selected_case: EmulatorCase
    ) -> None:
        """Require causal native input, pinned exit and successful launcher."""
        transition = record(report.get("transition"))
        consumption = record(report.get("native_device_consumption"))
        profile = record(report.get("profile"))
        chord = record(report.get("chord"))
        emulator = record(transition.get("emulator"))
        libretro = selected_case.backend == "libretro"
        final_device = sequence(consumption.get("final_device")) if libretro else []
        pad = sequence(consumption.get("pad_device"))
        opened = sequence(consumption.get("opened_devices"))
        display = record(transition.get("stock_launch_display"))
        termination = record(report.get("termination_observation"))
        launcher = record(termination.get("launcher"))
        ended = record(termination.get("emulator"))
        if (
            transition.get("native_guide_start") is not True
            or transition.get("same_emulator_exited") is not True
            or type(transition.get("launcher_code")) is not int
            or transition.get("launcher_code") != 0
            or termination.get("mechanism") != "pidfd-and-stock-launcher"
            or ended.get("pid") != emulator.get("pid")
            or ended.get("start") != emulator.get("start")
            or ended.get("live") is not False
            or type(launcher.get("code")) is not int
            or launcher.get("code") != 0
            or termination.get("launcher_source")
            != StockContract(self.config.image_selection).launcher_source
            or launcher.get("pid") == emulator.get("pid")
            or transition.get("forced_teardown") is not False
            or number(transition.get("live_before_chord_seconds"))
            < MIN_EMULATOR_LIVE_SECONDS
            or display.get("active_pid") != emulator.get("pid")
            or any(
                display.get(key) is not True
                for key in (
                    "exact_core_loaded" if libretro else "exact_backend_loaded",
                    "rendered_content",
                    "live",
                )
            )
            or profile.get("stock_controller_config_consumed") is not True
            or not sequence(profile.get("qualified_controls"))
            or sequence(profile.get("event_device")) != pad
            or not re.fullmatch(r"[a-f0-9]{32}", text(profile.get("guid")))
            or consumption.get("status") != "passed"
            or len(pad) != DEVICE_ID_FIELDS
            or any(
                type(value) is not int or number(value) < 0
                for value in [*final_device, *pad]
            )
            or pad[0] != INPUT_DEVICE_MAJOR
            or pad not in opened
            or chord.get("route")
            != (
                "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
                if self.config.image_selection.display_backend == "stock-labwc"
                else "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
            )
            or chord.get("pressed") is not True
            or chord.get("released") is not True
            or record(report.get("cleanup")).get("status") != "passed"
            or record(report.get("cleanup")).get("forced_emulator_teardown")
            is not False
            or record(report.get("stock_integrity")).get("unchanged") is not True
            or case.name + "-selection.json" not in case.captures
        ):
            msg = "Stock emulator native launch/observed-exit evidence incomplete"
            raise NativeError(msg)
        for identity in (emulator, launcher):
            if (
                type(identity.get("pid")) is not int
                or type(identity.get("start")) is not int
            ):
                msg = "Pinned emulator/launcher identity missing"
                raise NativeError(msg)
            pid, start = identity["pid"], identity["start"]
            if (
                not isinstance(pid, int)
                or pid <= 1
                or not isinstance(start, int)
                or start <= 0
            ):
                msg = "Pinned emulator/launcher identity invalid"
                raise NativeError(msg)
        if selected_case.backend in ("duckstation", "xemu") and (
            self.config.image_selection.display_backend == "stock-labwc"
        ):
            completion = record(report.get("stock_completion"))
            receipt = case.stock_game_stop_receipt
            if (
                completion.get("window_absent") is not True
                or completion.get("default_context_reset") is not True
                or receipt is None
                or receipt != completion.get("hook_receipt")
            ):
                msg = "Standalone independent stock completion evidence incomplete"
                raise NativeError(msg)
            selected = read_reproduction_record(
                (case.evidence_directory or self.artifacts.path)
                / (case.name + "-selection.json")
            )
            validate_stock_game_stop(
                report,
                receipt,
                arguments=[
                    "gameStop",
                    selected_case.system,
                    selected_case.backend,
                    selected_case.core,
                    "/userdata/roms/" + text(selected.get("entry")),
                ],
            )
            if selected_case.backend == "xemu":
                return
            chord = record(record(report.get("chord")).get("ordinary_forwarding"))
            context = sequence(chord.get("context"))
            if (
                len(context) != CONTEXT_FIELDS
                or context[0] != "duckstation"
                or record(context[1]).get("exit") != [56, 62]
                or sequence(chord.get("expected_keys")) != [56, 62]
                or chord.get("events")
                != [[1, key, value] for value in (1, 0) for key in (56, 62)]
                or chord.get("neutral") is not True
                or chord.get("shortcut_api_used") is not False
            ):
                msg = "DuckStation ordinary Alt+F4 forwarding proof incomplete"
                raise NativeError(msg)

    def _validate_native_input(
        self, report: dict[str, object], selected_case: EmulatorCase
    ) -> None:
        """Validate backend-specific consumption of the actual native input devices."""
        transition = record(report.get("transition"))
        consumption = record(report.get("native_device_consumption"))
        profile = record(report.get("profile"))
        display = record(transition.get("stock_launch_display"))
        libretro = selected_case.backend == "libretro"
        final_device = sequence(consumption.get("final_device")) if libretro else []
        pad = sequence(consumption.get("pad_device"))
        opened = sequence(consumption.get("opened_devices"))
        if libretro:
            source = record(consumption.get("final_source"))
            if (
                consumption.get("input_driver") != "udev"
                or consumption.get("input_joypad_driver") != "udev"
                or record(consumption.get("final_udev")).get("ID_INPUT_KEYBOARD") != "1"
                or source.get("pinned_live") is not True
                or len(final_device) != DEVICE_ID_FIELDS
                or final_device == pad
                or final_device[0] != INPUT_DEVICE_MAJOR
                or (
                    self.config.image_selection.display_backend != "stock-labwc"
                    and final_device not in opened
                )
                or any(
                    type(source.get(key)) is not int or number(source.get(key)) <= 1
                    for key in ("pid", "start")
                )
            ):
                msg = "RetroArch native final-device evidence missing"
                raise NativeError(msg)
            if self.config.image_selection.display_backend == "stock-labwc":
                validate_native_final_route(consumption)
        elif selected_case.backend == "xemu":
            self.validate_xemu(report, consumption, display)
        elif selected_case.backend == "xenia-canary":
            self.validate_xenia(report, consumption, display)
        else:
            self.validate_duckstation(report, profile, consumption, display)

    def _validate_suite_inputs(self, report: dict[str, object]) -> None:
        """Bind controller and selected media identities to inspected suite assets."""
        profile = record(report.get("profile"))
        for key, path in (
            ("definition", "/opt/gow-full-x86/suite-gamepad.json"),
            ("template", "/opt/gow-full-x86/suite-es-input.cfg"),
        ):
            if profile.get(key) != path:
                msg = "Suite asset path differs from the selected package"
                raise NativeError(msg)
        if (
            record(report.get("media")).get("catalog_id")
            != self.config.catalog.catalog_id
        ):
            msg = "Selected media stock catalog identity differs"
            raise NativeError(msg)
        media_reference = record(report.get("media")).get("identity")
        if (
            not isinstance(media_reference, str)
            or re.fullmatch(r"[a-f0-9]{32}", media_reference) is None
        ):
            msg = "Opaque selected media reference missing or invalid"
            raise NativeError(msg)

    def _validate_backend_image(
        self, report: dict[str, object], selected_case: EmulatorCase
    ) -> None:
        """Match observed binaries, cores and versions to stock inventory."""
        backend = record(report.get("backend_identity"))
        libretro = selected_case.backend == "libretro"
        identities = [("executable", selected_case.executable)]
        if libretro:
            identities.extend(
                [
                    ("core_path", selected_case.core_path),
                    ("core_info", selected_case.info_path),
                ]
            )
            if (
                backend.get("core") != selected_case.core
                or backend.get("core_library") != selected_case.library
                or not re.fullmatch(
                    r"[A-Za-z0-9._+-]{1,64}", text(backend.get("retroarch_version"))
                )
                or not re.fullmatch(
                    r"[A-Za-z0-9 ._+()/-]{1,80}", text(backend.get("core_version"))
                )
            ):
                msg = "Actual RetroArch/core version observation missing"
                raise NativeError(msg)
        elif selected_case.backend == "duckstation":
            admit_source_log_settlement(
                report, legacy=self.config.image_selection.release == "43.1"
            )
        for key, path in identities:
            if backend.get(key) != path or path not in self.config.inventory:
                msg = "Actual backend differs from inspected stock inventory"
                raise NativeError(msg)

    def _validate_legacy_wine_process(
        self, report: dict[str, object], selected: dict[str, object]
    ) -> None:
        """Reject source-only43 PE ancestry and cross-release Wine identities."""
        stock = StockContract(self.config.image_selection)
        backend = record(report.get("backend_identity"))
        process = record(backend.get("process"))
        emulator = record(record(report.get("transition")).get("emulator"))
        launcher = record(record(report.get("termination_observation")).get("launcher"))
        observer = record(record(report.get("legacy_stock_completion")).get("observer"))
        argv = sequence(process.get("argv"))
        # Wine's in-place procfs argv rewrite can leave trailing NUL padding.
        while argv and argv[-1] == "":
            argv.pop()
        if (
            backend.get("variant") != "xenia-canary"
            or backend.get("executable") != "/usr/xenia-canary/xenia_canary.exe"
            or backend.get("wine") != stock.wine
            or backend.get("wine_loader") != stock.wine_preloader
            or backend.get("wine_server_parented") is not False
            or backend.get("copied_pe_matches_stock") is not True
            or sequence(backend.get("stock_source"))
            != list(stock.emulator_sources("xenia-canary"))
            or any(process.get(key) != emulator.get(key) for key in ("pid", "start"))
            or process.get("parent") != launcher.get("pid")
            or type(process.get("uid")) is not int
            or process.get("uid") != observer.get("uid")
            or number(process.get("uid")) <= 0
            or process.get("prefix") != "/userdata/system/wine-bottles/xbox360"
            or not all(isinstance(value, str) for value in argv)
            or not selected_canary_command(
                command=[text(value) for value in argv],
                rom="/userdata/roms/" + text(selected.get("entry")),
                selection=self.config.image_selection,
            )
        ):
            msg = (
                "Selected43 original Wine PE process identity or "
                "launcher ancestry differs"
            )
            raise NativeError(msg)

    def _validate_xenia_session(
        self, case: NativeCase, combined: dict[str, object], session: dict[str, object]
    ) -> None:
        """Bind actual session observations to retained captures and Windows samples."""
        phase = text(session.get("phase"))
        response = record(session.get("guest_response"))
        readiness = record(session.get("prefix_readiness"))
        gpu = record(session.get("gpu_libraries"))
        emulator = record(record(session.get("transition")).get("emulator"))
        completion = record(session.get("stock_completion"))
        forwarding = record(record(session.get("chord")).get("ordinary_forwarding"))
        legacy = StockContract(self.config.image_selection).legacy
        route = (
            record(record(session.get("native_device_consumption")).get("final_route"))
            if not legacy
            else {}
        )
        context = sequence(forwarding.get("context"))
        expected = [
            "xenia-" + phase + "-" + point + "-input.png"
            for point in ("before", "after")
        ]
        if (
            response.get("status") != "pending-visual-review"
            or response.get("actions")
            != ["A-plus-left-X", "neutral-release", "Start", "neutral-release"]
            or [response.get("before"), response.get("after")] != expected
            or readiness.get("before_launch")
            != ("absent" if phase == "fresh" else "ready")
            or readiness.get("warm") != "ready"
            or readiness.get("cold_after_exit") is not True
            or session.get("process_observers_closed") is not True
            or completion.get("window_absent") is not True
            or completion.get("default_context_reset") is not True
            or completion.get("autonomous_launcher_exit") is not legacy
            or forwarding.get("status") != "passed"
            or forwarding.get("action") != "exit"
            or forwarding.get("route")
            != (
                "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
                if legacy
                else "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
            )
            or forwarding.get("shortcut_api_used") is not False
            or forwarding.get("neutral") is not True
            or forwarding.get("expected_keys") != [56, 62]
            or forwarding.get("events")
            != [[1, key, value] for value in (1, 0) for key in (56, 62)]
            or len(context) != CONTEXT_FIELDS
            or context[0] != "xenia"
            or record(context[1]).get("exit") != [56, 62]
            or forwarding.get("device")
            != (
                record(session.get("legacy_stock_completion")).get("device_before")
                if legacy
                else route.get("device")
            )
            or forwarding.get("admission")
            != (None if legacy else route.get("admission"))
            or (
                legacy
                and forwarding.get("event_reader")
                != record(session.get("legacy_stock_completion")).get("event_reader")
            )
            or gpu.get("status") != "passed"
            or gpu.get("stock_library_path_replaced") is not True
            or gpu.get("cuda_preload") is not True
            or any(gpu.get(key) != emulator.get(key) for key in ("pid", "start"))
            or any(
                not isinstance(gpu.get(key), str)
                or re.fullmatch(r"lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*", str(gpu[key]))
                is None
                for key in ("cuda", "vulkan_driver")
            )
            or not sequence(gpu.get("injected_dependencies"))
            or any(
                not isinstance(value, str)
                or re.fullmatch(r"lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*", value) is None
                for value in sequence(gpu.get("injected_dependencies"))
            )
        ):
            msg = "Xenia guest, prefix, GPU or process-lifetime observations incomplete"
            raise NativeError(msg)
        captures = [record(value) for value in sequence(combined.get("captures"))]
        for name in expected:
            matches = [capture for capture in captures if capture.get("path") == name]
            if (
                len(matches) != 1
                or matches[0].get("width") != self.config.requested_mode.width
                or matches[0].get("height") != self.config.requested_mode.height
                or case.name + "-" + name not in case.captures
            ):
                msg = "Xenia selected before/after frame evidence incomplete"
                raise NativeError(msg)
        observer_name = case.name + "-xenia-" + phase + "-windows-observer.json"
        if observer_name not in case.captures:
            msg = "Xenia retained real Windows observer evidence missing"
            raise NativeError(msg)
        observer = record(
            json.loads(
                read_private_artifact(
                    (case.evidence_directory or self.artifacts.path) / observer_name,
                    2 * 1024 * 1024,
                )
            )
        )
        payload = base64.b64decode(text(observer.get("stdout_base64")), validate=True)
        state = record(observer.get("output_state"))
        code = observer.get("returncode")
        # The original stream snapshot records byte counts, not the live sample's
        # `available` flag. Require complete accounting against the decoded bytes.
        size = len(payload)
        counts = (
            observer.get("bytes"),
            state.get("observed_bytes"),
            state.get("retained_bytes"),
            state.get("snapshot_bytes"),
        )
        if (
            observer.get("schema") != 1
            or observer.get("truncated") is not False
            or not 0 < size <= 1024 * 1024
            or any(type(count) is not int or count != size for count in counts)
            or type(code) is not int
            or any(
                state.get(key) is not False
                for key in (
                    "overflow",
                    "read_failed",
                    "cancelled",
                    "truncated",
                    "draining",
                )
            )
            or state.get("eof") is not True
        ):
            msg = "Xenia real Windows observer capture is incomplete"
            raise NativeError(msg)
        if observed_input(payload, code) != session.get("windows_observer"):
            msg = "Xenia Windows observer summary differs from retained real samples"
            raise NativeError(msg)

    def _validate_emulator(
        self, case: NativeCase, report: dict[str, object], selected_case: EmulatorCase
    ) -> list[dict[str, object]]:
        """Validate the stock native launch, causal exit and backend observations."""
        self._validate_pad_discovery(report)
        self._validate_native_exit(case, report, selected_case)
        self._validate_native_input(report, selected_case)
        self._validate_suite_inputs(report)
        self._validate_backend_image(report, selected_case)
        if selected_case.backend == "xenia-canary":
            sessions = [
                record(value) for value in sequence(report.get("xenia_sessions"))
            ]
            legacy = StockContract(self.config.image_selection).legacy
            receipts = record(case.stock_game_stop_receipt or {})
            if legacy and case.stock_game_stop_receipt is not None:
                msg = "Legacy Xenia cannot claim a native callback artifact"
                raise NativeError(msg)
            selected = read_reproduction_record(
                (case.evidence_directory or self.artifacts.path)
                / (case.name + "-selection.json")
            )
            if (
                [session.get("phase") for session in sessions] != ["fresh", "cold"]
                or sessions[0].get("prefix_identity")
                != sessions[1].get("prefix_identity")
                or len(sequence(sessions[0].get("prefix_identity"))) != DEVICE_ID_FIELDS
                or record(record(sessions[0].get("transition")).get("emulator"))
                == record(record(sessions[1].get("transition")).get("emulator"))
                or record(
                    record(sessions[0].get("termination_observation")).get("launcher")
                )
                == record(
                    record(sessions[1].get("termination_observation")).get("launcher")
                )
                or any(
                    type(value) is not int or number(value) < 0
                    for value in sequence(sessions[0].get("prefix_identity"))
                )
            ):
                msg = "Xenia same-prefix fresh/cold sessions incomplete"
                raise NativeError(msg)
            for session in sessions:
                phase = text(session.get("phase"))
                combined = {**report, **session}
                receipt = record(receipts.get(phase, {}))
                completion = record(session.get("stock_completion"))
                if session.get("cold_after_exit") is not True or (
                    completion.get("hook_receipt") is not None
                    if legacy
                    else receipt != completion.get("hook_receipt")
                ):
                    msg = "Xenia selected callback or cold boundary differs"
                    raise NativeError(msg)
                self._validate_xenia_session(case, combined, session)
                self._validate_native_exit(case, combined, selected_case)
                self._validate_native_input(combined, selected_case)
                if legacy:
                    validate_legacy_stock_completion(combined)
                    self._validate_legacy_wine_process(combined, selected)
                else:
                    validate_stock_game_stop(
                        combined,
                        receipt,
                        arguments=[
                            "gameStop",
                            "xbox360",
                            "xenia-canary",
                            "xenia-canary",
                            "/userdata/roms/" + text(selected.get("entry")),
                        ],
                    )
            return [record(value) for value in sequence(report.get("captures"))]
        if selected_case.system == "mrboom":
            return validate_mrboom_evidence(
                report,
                record(case.stock_game_stop_receipt or {}),
                stock_inventory=self.config.inventory,
                geometry=(
                    self.config.requested_mode.width,
                    self.config.requested_mode.height,
                ),
                refresh=self.config.requested_mode.refresh,
                display=self.config.mrboom_display,
                selection=self.config.image_selection,
            )
        transition = record(report.get("transition"))
        expected = [record(v) for v in sequence(transition.get("captures"))]
        if [capture.get("path") for capture in expected] != [
            "emulator-before-exit.png",
        ]:
            msg = "Emulator transition captures missing"
            raise NativeError(msg)
        return expected

    def _legacy_transport_credential(
        self,
        case: NativeCase,
        integrity: dict[str, object],
        native: dict[str, object],
    ) -> dict[str, object]:
        """Join authenticated root peer to independent live actor credentials."""
        observation = record(case.transport_observation)
        receipt = record(observation.get("receipt"))
        app = record(case.transport_consumers)
        peer, receiver = record(receipt.get("peer")), record(app.get("receiver"))
        proof = record(integrity.get("legacy_required_hotkeys"))
        creator, session = record(proof.get("creator")), record(proof.get("session"))
        sources = sequence(native.get("sources"))
        pid, start = peer.get("pid"), peer.get("start")
        if (
            case.transport_binding is None
            or any(
                value.get("binding") != case.transport_binding
                for value in (observation, receipt, app)
            )
            or proof.get("init") != case.transport_binding.get("init")
            or type(pid) is not int
            or pid <= 1
            or pid == native.get("worker_pid")
            or type(start) is not int
            or start <= 0
            or any(receiver.get(key) != peer.get(key) for key in ("pid", "start"))
            or peer.get("parent") != session.get("pid")
            or len(sources) != 1
            or creator.get("pid") != record(sources[0]).get("source_pid")
            or creator.get("start") != native.get("final_source_start")
        ):
            msg = "Legacy transport independent receiver or required-role join differs"
            raise NativeError(msg)
        actors = [record(value) for value in sequence(integrity.get("uinput_actors"))]
        for process in (peer, creator, session):
            matches = [
                actor for actor in actors if actor.get("pid") == process.get("pid")
            ]
            if (
                len(matches) != 1
                or any(
                    matches[0].get(actor_key) != process.get(process_key)
                    for actor_key, process_key in (
                        ("start_time_ticks", "start"),
                        ("parent_pid", "parent"),
                    )
                )
                or matches[0].get("application_root_pid") != session.get("pid")
            ):
                msg = (
                    "Legacy transport principal lacks an exact independently "
                    "inspected actor"
                )
                raise NativeError(msg)
        credentials = [
            record(value)
            for value in sequence(integrity.get("credentials"))
            if record(value).get("pid") == pid
        ]
        if len(credentials) != 1:
            msg = "Legacy transport has no sole independent receiver credential"
            raise NativeError(msg)
        return credentials[0]

    def _transport_expected(self, case: NativeCase) -> dict[str, object]:
        """Bind diagnostics to the independently inspected initial application."""
        integrity = record(record(case.isolation).get("packaged_integrity"))
        legacy = StockContract(self.config.image_selection).legacy
        native = record(integrity.get("legacy_input" if legacy else "native_input"))
        observer = "worker" if legacy else "compositor"
        compositor_pid = native.get(observer + "_pid")
        worker = record(native.get("worker")) if legacy else {}
        if legacy and (
            worker.get("pid") != compositor_pid
            or worker.get("start") != native.get("worker_start")
        ):
            msg = "Legacy transport inspected Worker identity differs"
            raise NativeError(msg)
        if legacy and native.get("producer") != asdict(self.config.requested_mode):
            msg = "Legacy transport inspected producer differs from selected mode"
            raise NativeError(msg)
        credential = (
            self._legacy_transport_credential(case, integrity, native)
            if legacy
            else next(
                (
                    record(value)
                    for value in sequence(integrity.get("credentials"))
                    if record(value).get("pid") == compositor_pid
                ),
                {},
            )
        )
        groups = credential.get("Groups")
        if (
            not isinstance(groups, str)
            or (legacy and not groups.split())
            or any(not value.isdecimal() for value in groups.split())
        ):
            msg = "Native transport has no independently inspected application groups"
            raise NativeError(msg)
        sources = sequence(native.get("sources"))
        if len(sources) != 1:
            msg = "Native transport has no sole independently inspected final source"
            raise NativeError(msg)
        pin = record(case.pin)
        return {
            "release": self.config.image_selection.release,
            "backend": "x11" if legacy else "wayland",
            "run_id": case.case_id,
            "image": self.config.image,
            "build_id": self.config.build_id,
            "container_id": case.container_id,
            "home": pin.get("home"),
            "control": pin.get("control"),
            "uid": self.config.uid,
            "gid": self.config.gid,
            "groups": sorted(int(value) for value in groups.split()),
            "final_source": record(sources[0]),
            "final_creator_start": native.get("final_source_start"),
            "initial_input_fds": native.get("input_fds"),
            observer: worker
            if legacy
            else {
                "pid": compositor_pid,
                "start": native.get(observer + "_start"),
            },
            "producer": asdict(self.config.requested_mode),
            "render_node": self.config.render_node,
            **(
                {
                    "display": native.get("display"),
                    "receiver_ancestor": native.get("receiver_ancestor"),
                    "required_hotkeys": integrity.get("legacy_required_hotkeys"),
                }
                if legacy
                else {}
            ),
        }

    def _validate_transport(self, case: NativeCase, report: dict[str, object]) -> None:
        """Join independent root bytes and the exact transferred SDL consumer proof."""
        reference = record(report.get("native_transport"))
        name = "native-transport-consumers.json"
        raw_key = case.name + "-native-transport-consumers-raw.json"
        raw = (
            read_private_artifact(self.artifacts.path / raw_key)
            if raw_key in case.captures
            else None
        )
        if (
            case.transport_binding is None
            or case.transport_observation is None
            or case.transport_consumers is None
            or reference.get("path") != name
            or raw is None
            or raw != case.source_bytes.get(case.name + "-" + name)
            or reference.get("status")
            != (
                "terminal-fault"
                if self.config.image_selection.display_backend == "xwayland-openbox"
                else "passed"
            )
            or reference.get("binding") != case.transport_binding
            or reference.get("bytes") != len(raw)
        ):
            msg = (
                "Eight native input diagnostics lack independent retained "
                "root/consumer evidence"
            )
            raise NativeError(msg)
        root_key = text(case.transport_observation.get("raw_path"))
        if Path(root_key).name != root_key or case.captures.get(root_key) != root_key:
            message = "Independent root transport original path differs"
            raise NativeError(message)
        root_raw = read_private_artifact(self.artifacts.path / root_key)
        if len(root_raw) > MAX_TRANSPORT_PROOF_BYTES or json.loads(
            root_raw
        ) != case.transport_observation.get("receipt"):
            message = "Independent root transport original bytes differ"
            raise NativeError(message)
        case.transport_expected = self._transport_expected(case)
        case.transport_checks = validate_native_transport(
            {
                "binding": case.transport_binding,
                "root": case.transport_observation,
                "consumers": case.transport_consumers,
            },
            expected=case.transport_expected,
        )

    def _validate_receivers(
        self, case: NativeCase, report: dict[str, object]
    ) -> list[dict[str, object]]:
        """Validate only executed receiver trials without claiming unselected rows."""
        rows = [record(v) for v in sequence(report.get("cases"))]
        if (
            [r.get("name") for r in rows]
            != list(
                (self.config.receiver_case,)
                if self.config.receiver_case
                else RECEIVER_CASES
            )
            or any(r.get("status") != "passed" for r in rows)
            or report.get("not_run_cases")
            != (
                [name for name in RECEIVER_CASES if name != self.config.receiver_case]
                if self.config.receiver_case
                else []
            )
            or record(report.get("cleanup")).get("status") != "passed"
            or record(report.get("stock_integrity")).get("unchanged") is not True
        ):
            msg = "Five receiver assertions/integrity/owned probe cleanup incomplete"
            raise NativeError(msg)
        expected = [record(row.get("capture")) for row in rows]
        if any(
            record(row.get("capture")).get("path") != text(row.get("name")) + ".png"
            for row in rows
        ):
            msg = "Receiver checkpoint does not match its assertion"
            raise NativeError(msg)
        if self.config.receiver_case is None:
            self._validate_transport(case, report)
        return expected

    def _validate_captures(
        self, case: NativeCase, expected: list[dict[str, object]]
    ) -> None:
        """Require retained authenticated captures at their declared paths."""
        if not expected:
            msg = "Required captures missing"
            raise NativeError(msg)
        for capture in expected:
            path = text(capture.get("path"))
            key = case.name + "-" + path
            mechanism = (
                "stock grim/wlr-screencopy"
                if self.config.image_selection.display_backend == "stock-labwc"
                else "authenticated-libX11-XGetImage-stock-Pillow"
            )
            if capture.get("mechanism") != mechanism or key not in case.captures:
                msg = "Authenticated probe capture missing"
                raise NativeError(msg)

    def _validate_refusal_report(self, case: NativeCase) -> None:
        """Require the declared fault and its separately retained refusal."""
        report = case.report
        if report is None:
            message = "Refusal probe lacks its original report"
            raise NativeError(message)
        refusal = record(report.get("expected_refusal", {}))
        fault = record(report.get("intentional_fault", {}))
        if (
            report.get("status") != "failed"
            or refusal.get("status") != "observed"
            or refusal.get("control") != self.config.negative_control
            or fault.get("applied") is not True
            or fault.get("control") != self.config.negative_control
            or record(report.get("original_failure", {})).get("class")
            != "TransitionError"
            or record(report.get("cleanup", {})).get("status") != "passed"
            or record(report.get("stock_integrity", {})).get("unchanged") is not True
            or case.name + "-selected.log" not in case.captures
        ):
            message = "Declared refusal boundary was not independently retained"
            raise NativeError(message)
        if self.config.negative_control == "launcher-error":
            if (
                case.stock_game_stop_receipt is not None
                or case.name + "-stock-game-stop-receipt.json" in case.captures
            ):
                message = "Stock launcher refusal unexpectedly reached gameStop"
                raise NativeError(message)
            admit_launcher_refusal(
                probe=report,
                selected=emulator_case(case.name),
                selection=self.config.image_selection,
                directory=case.evidence_directory or self.artifacts.path,
                files=case.captures,
            )

    def _validate_media_absence(
        self,
        case: NativeCase,
        report: dict[str, object],
        selected_case: EmulatorCase,
    ) -> None:
        """Require truthful media absence with retained integrity and cleanup."""
        if selected_case.system == "mrboom":
            msg = "Shipped MrBoom is required and cannot be a media skip"
            raise NativeError(msg)
        if case.name in self.config.qualified_inputs:
            msg = "Qualified exact-input execution cannot become a media skip"
            raise NativeError(msg)
        if (
            report.get("reason") != "Skipped: no compatible mounted media"
            or record(report.get("native_device_consumption")).get("status")
            != "untested"
            or record(report.get("cleanup")).get("status") != "passed"
            or record(report.get("stock_integrity")).get("unchanged") is not True
            or case.name + "-selected.log" not in case.captures
        ):
            msg = "Media absence must retain untested consumption and integrity"
            raise NativeError(msg)

    def _emulator_identity_matches(
        self, report: dict[str, object], selected_case: EmulatorCase, *, control: str
    ) -> bool:
        """Bind a report to the exact consuming emulator recipe and image."""
        return (
            report.get("case") == selected_case.identifier
            and report.get("system") == selected_case.system
            and report.get("backend") == selected_case.backend
            and report.get("core") == selected_case.core
            and report.get("assertions") == "stock-native-observed-exit-v3"
            and report.get("negative_control") == control
            and report.get("image_selection") == self.config.image_selection.record()
        )

    def validate_report(self, case: NativeCase) -> None:
        """Require all independent assertions and their matching real captures."""
        report = case.report
        if case.canonical_id is not None and self.config.negative_control != "none":
            self._validate_refusal_report(case)
            return
        selected_case = next(
            (item for item in EMULATOR_CASES if item.identifier == case.name), None
        )
        if (
            selected_case is not None
            and report is not None
            and not self._emulator_identity_matches(
                report, selected_case, control="none"
            )
        ):
            msg = "Emulator report differs from selected stock case"
            raise NativeError(msg)
        if (
            selected_case is not None
            and report is not None
            and report.get("status") == "skipped-no-media"
        ):
            self._validate_media_absence(
                case=case, report=report, selected_case=selected_case
            )
            return
        if report is None or report.get("status") != "passed":
            msg = "Native probe did not pass"
            raise NativeError(msg)
        if case.name == "frontend":
            expected = (
                self._validate_native_frontend(case, report)
                if self.config.image_selection.display_backend == "stock-labwc"
                else self._validate_frontend(report)
            )
        elif selected_case is not None:
            expected = self._validate_emulator(case, report, selected_case)
        else:
            expected = self._validate_receivers(case, report)
        qualified = self.config.qualified_inputs.get(case.name)
        if (
            qualified is not None
            and case_identity(
                case.name,
                report,
                self.config.image,
                selection=self.config.image_selection,
                build_id=self.config.build_id,
            )
            != qualified.identity
        ):
            msg = "Expanded native result changed qualified input identity"
            raise NativeError(msg)
        case.behavior_passed = True
        if case.name + "-selected.log" not in case.captures:
            message = "Required selected diagnostic log missing"
            raise NativeError(message)
        self._validate_captures(case, expected)
        if selected_case is not None and selected_case.backend == "duckstation":
            self._validate_provider(case, report)

    def _validate_provider(self, case: NativeCase, report: dict[str, object]) -> None:
        """Admit original private producer bytes through live and retained callers."""
        name = case.name + "-duckstation-provider.json"
        reference = case.captures.get(name)
        if reference is None or case.evidence_directory is None:
            message = "Required DuckStation provider evidence is missing"
            raise NativeError(message)
        proof = record(
            json.loads(read_private_artifact(case.evidence_directory / reference))
        )
        prerequisites_name = case.name + "-provider-prerequisites.json"
        prerequisites_ref = case.captures.get(prerequisites_name)
        exchange_ref = case.captures.get(case.name + "-provider-observer-private.json")
        if prerequisites_ref is None or exchange_ref is None:
            message = "DuckStation provider prerequisite/transfer evidence is missing"
            raise NativeError(message)
        prerequisites = record(
            json.loads(
                read_private_artifact(
                    case.evidence_directory / prerequisites_ref,
                )
            )
        )
        expected_device = record(prerequisites.get("device"))
        if (
            proof.get("selected_device")
            != [expected_device.get("major"), expected_device.get("minor")]
            or proof.get("source_roots") != prerequisites.get("sources")
            or prerequisites.get("status") != "available"
        ):
            message = "DuckStation provider selected host device/source differs"
            raise NativeError(message)
        transferred = record(
            json.loads(
                read_private_artifact(
                    case.evidence_directory / exchange_ref,
                )
            )
        )
        exchange_facts = record(transferred.get("exchange"))
        if (
            any(
                exchange_facts.get(key) is not True
                for key in (
                    "payload_received",
                    "exit_observed",
                    "stdout_eof",
                    "stderr_eof",
                    "settled",
                )
            )
            or exchange_facts.get("returncode") != 0
            or exchange_facts.get("stdout_truncated") is not False
            or "failure" in exchange_facts
        ):
            message = "DuckStation provider exchange did not settle completely"
            raise NativeError(message)
        original = record(
            json.loads(
                base64.b64decode(
                    text(transferred.get("stdout_base64")),
                    validate=True,
                )
            )
        )
        if original.get("ok") is not True or original.get("result") != proof:
            message = "DuckStation provider differs from original transferred bytes"
            raise NativeError(message)
        for filename, key in (
            ("duckstation-provider-actor.json", "receipt"),
            ("emulator-before-chord.json", "boundary"),
        ):
            reference = case.captures.get(case.name + "-" + filename)
            if reference is None or record(
                json.loads(
                    read_private_artifact(
                        case.evidence_directory / reference,
                    )
                )
            ) != proof.get(key):
                message = "DuckStation provider original actor/boundary differs"
                raise NativeError(message)
        context = record(proof.get("context"))
        if any(
            context.get(key) != expected
            for key, expected in (
                ("case_id", case.case_id),
                ("token", case.token),
                ("container_id", case.container_id),
                ("image", self.config.image),
                ("build_id", self.config.build_id),
            )
        ):
            message = "DuckStation provider origin differs from the owned case"
            raise NativeError(message)
        try:
            validate_duckstation_provider(proof, report)
            self._validate_provider_stock_ancestry(proof, report)
        except NativeError as error:
            case.diagnostic_failures.append(
                failure_record("admit-renderer-provider", error)
            )
            raise

    @staticmethod
    def _validate_provider_stock_ancestry(
        proof: dict[str, object], report: dict[str, object]
    ) -> None:
        stock = record(record(report.get("termination_observation")).get("launcher"))
        provider = record(record(proof.get("receipt")).get("launcher"))
        supervisor = record(
            record(report.get("source_log_supervision")).get("supervisor")
        )
        if (
            provider.get("pid") != stock.get("pid")
            or provider.get("start") != stock.get("start")
            or provider.get("parent") != supervisor.get("pid")
        ):
            message = "DuckStation provider did not pin the supervised stock launcher"
            raise NativeError(message)

    def _start_provider(self, case: NativeCase) -> None:
        """Start one foreground observer before create, with no input handshake."""
        if case.name not in ("psx-duckstation", "psx-duckstation-vulkan"):
            return
        transport = self.transport
        if not isinstance(transport, ProviderCommandTransport):
            message = "Required renderer-provider host transport is unavailable"
            raise MediaError(message)
        duration = min(
            self.config.budgets.create
            + self.config.budgets.startup
            + self.config.budgets.scenario,
            self.invocation_deadline - self.clock.now(),
        )
        request = self.base("provider-observe", case)
        request["timeout"] = duration
        # Separate child ownership avoids last_exchange races. Host and target
        # monotonic clocks are never subtracted from one another.
        try:
            case.provider_observer = ProviderObservation(
                command=transport.observation_command(),
                request=request,
                deadline=time.monotonic() + duration,
                control_prefix=transport.control_prefix(),
            )
        except ProviderError as error:
            raise NativeError(str(error)) from error

    def _retain_provider_output(
        self,
        *,
        case: NativeCase,
        result: ObservationResult,
        name: str,
    ) -> None:
        """Publish original private bytes before any fallible proof reduction."""
        private: dict[str, object] = {
            "exchange": result["exchange"],
            "stdout_base64": base64.b64encode(result["stdout"]).decode("ascii"),
            "stderr_base64": base64.b64encode(result["stderr"]).decode("ascii"),
        }
        self._publish_artifact(
            name,
            json.dumps(private, sort_keys=True).encode() + b"\n",
        )
        case.captures[name] = name

    def _settle_provider(self, case: NativeCase, *, abort: bool = False) -> None:
        """Retain genuine coverage and independent child/EOF settlement facts."""
        observer = case.provider_observer
        if observer is None or case.provider_settled:
            return
        original: ProviderObservationError | None = None
        try:
            result = observer.finish(
                abort=abort,
                cleanup_timeout=min(5, self.config.budgets.cleanup),
            )
        except ProviderObservationError as error:
            original = error
            result = error.result
        except ProviderError as error:
            raise NativeError(str(error)) from error
        if original is not None or result["exchange"].get("settled") is not True:
            message = "Provider observer settlement is unresolved"
            failure = original or ProviderObservationError(message, result)
            self.interrupted = message
            case.interruption = message
            partial = (
                "provider-observer-cleanup-partial-private.json"
                if abort
                else "provider-observer-partial-private.json"
            )
            try:
                self._retain_provider_output(
                    case=case,
                    result=result,
                    name=case.name + "-" + partial,
                )
            except (NativeError, OSError, ValueError) as publication_error:
                case.diagnostic_failures.append(
                    failure_record("retain-provider-partial-output", publication_error),
                )
            # Publication is a secondary failure, not a replacement for the
            # original owned-observer interruption retained above.
            self.interrupted = message
            case.interruption = message
            case.diagnostic_failures.append(
                failure_record("settle-provider-observer", failure),
            )
            raise NativeError(message) from failure
        case.provider_settled = True
        self._retain_provider_output(
            case=case,
            result=result,
            name=case.name + "-provider-observer-private.json",
        )
        proof = result.get("proof")
        if isinstance(proof, dict):
            name = case.name + "-duckstation-provider.json"
            data = json.dumps(proof, sort_keys=True).encode() + b"\n"
            self._publish_artifact(name, data)
            case.captures[name] = name
            case.source_bytes[name] = data
        if result.get("diagnostics") != "passed" and (
            case.name + "-emulator-before-chord.json" in case.source_bytes
            or (case.report is not None and case.report.get("status") == "passed")
        ):
            case.diagnostic_failures.append(
                {
                    "operation": "acquire-renderer-provider",
                    "exchange": result["exchange"],
                    "reduction_failure": result.get("reduction_failure"),
                }
            )

    def _admit_ready_source_logs(self, case: NativeCase) -> bool:
        """Admit declared source containment before inspecting or granting input."""
        if (
            self.active_definition is not None
            and self.active_definition.source_log_directories
        ):
            source = case.source_bytes.get(case.name + "-source-log-containment.json")
            if source is None:
                return False
            admit_source_log_containment(
                record(json.loads(source)), self.active_definition
            )
        return True

    def _seed_case_inputs(self, case: NativeCase, deadline: float) -> None:
        """Seed admitted input bindings and selections before opening the gate."""
        if (
            case.name == "frontend"
            and self.config.image_selection.display_backend == "stock-labwc"
            and self.config.frontend_scope == "full"
        ):
            armed = self.call("seed_keyboard", deadline, case)
            if armed.get("seeded") is not True:
                msg = "Native keyboard diagnostic request was not armed"
                raise NativeError(msg)
            case.keyboard_binding = record(armed.get("binding"))
        if case.name == "receivers":
            armed = self.call("seed_transport", deadline, case)
            if armed.get("seeded") is not True:
                msg = "Native transport diagnostic request was not armed"
                raise NativeError(msg)
            case.transport_binding = record(armed.get("binding"))
        if case.canonical_id is None:
            msg = "Resolved integration recipe required before seeding"
            raise NativeError(msg)
        selection = self.selection_for(case.canonical_id)
        if selection is not None:
            selected_case = emulator_case(case.name)
            self.call(
                "seed_selection",
                deadline,
                case,
                selection=selection,
                system=selected_case.system,
            )
        qualified = self.config.qualified_inputs.get(case.name)
        if qualified is not None:
            checked = self.call(
                "verify_qualified",
                deadline,
                case,
                expected=qualified.probe,
            )
            if checked.get("matched") is not True:
                msg = "Expanded exact-input prerequisites differ"
                raise NativeError(msg)

    def _ready_case(self, case: NativeCase) -> None:
        """Observe startup and recheck exact inputs before opening the gate."""
        b = self.config.budgets
        self.phase = case.name + ":startup"
        deadline = self.clock.now() + b.startup
        case.reached_stages.append("startup")
        while True:
            observed = self.discover(deadline, case)
            if case.startup_resolved and not any(
                record(container).get("running") is True
                for container in sequence(observed["containers"])
            ):
                msg = "Owned container exited before startup completed"
                raise NativeError(msg)
            if case.container_id is not None and self.collect(case, deadline):
                if not self._admit_ready_source_logs(case):
                    self.pause(deadline)
                    continue
                self.inspect(case, deadline)
                break
            self.pause(deadline)
        self._seed_case_inputs(case, deadline)

    def _completed_lease(
        self, case: NativeCase, deadline: float, renewal: dict[str, object]
    ) -> bool:
        """Collect ordinary completion only after strict withdrawal and revocation."""
        if "completed" in renewal and renewal.get("completed") is not True:
            msg = "Completed lease has invalid completion evidence"
            raise NativeError(msg)
        if renewal.get("completed") is not True:
            return False
        if renewal.get("confirmed") is not False:
            msg = "Completed lease has ambiguous authority"
            raise NativeError(msg)
        self.discover(deadline, case)
        self.collect(case, deadline)
        if case.report is None:
            msg = "Completed owned container lacks its final report"
            raise NativeError(msg)
        if (
            case.name == "frontend"
            and self.config.image_selection.display_backend == "stock-labwc"
        ):
            self.inspect(case, deadline)
        self._settle_provider(case)
        self.validate_report(case)
        return True

    def _renew_live_case(self, case: NativeCase, deadline: float) -> bool:
        """Renew only the current input grant, or consume owned completion."""
        renewal = self.call(
            "lease",
            deadline,
            case,
            lease_seconds=min(self.config.budgets.lease, deadline - self.clock.now()),
        )
        if self._completed_lease(case=case, deadline=deadline, renewal=renewal):
            return True
        if renewal.get("confirmed") is not True:
            msg = "Native input lease was not confirmed"
            raise NativeError(msg)
        case.gate_open = True
        return False

    def _poll_live_case(
        self, *, case: NativeCase, deadline: float, emulator: bool
    ) -> bool:
        """Keep discovery active without transferring bulk emulator evidence."""
        self.discover(deadline, case)
        # The pinned lease request checks emulator completion while the input
        # grant is live. Other session adapters still need their live evidence.
        if not emulator:
            # A snapshot and live collection take separate foreground
            # exchanges. Keep the keyboard holder's grant live between them.
            if (
                case.gate_open
                and case.name == "frontend"
                and self.config.image_selection.display_backend == "stock-labwc"
                and self.config.frontend_scope == "full"
                and self._renew_live_case(case, deadline)
            ):
                return True
            self.collect(case, deadline)
        return False

    def _observe_case(self, case: NativeCase) -> None:
        """Lease only owned native execution until all assertions are observed."""
        b = self.config.budgets
        self.phase = case.name + ":scenario"
        deadline = self.clock.now() + b.scenario
        if case.provider_observer is not None:
            case.provider_observer.limit_deadline(
                time.monotonic() + (deadline - self.clock.now())
            )
        definition = get_case(text(case.canonical_id))
        emulator = definition.adapter == "session" and definition.probe == "emulator"
        case.reached_stages.append("scenario")
        while True:
            if self._poll_live_case(case=case, deadline=deadline, emulator=emulator):
                break
            if (
                case.name == "receivers"
                and self.config.image_selection.display_backend == "xwayland-openbox"
                and case.transport_observation is not None
                and record(
                    record(
                        record(case.transport_observation.get("receipt")).get(
                            "removals", {}
                        )
                    ).get("final", {})
                ).get("lifecycle")
                == "required-daemon-terminal-fault"
            ):
                lifecycle = record(
                    case.transport_observation.get("terminal_lifecycle", {})
                )
                if lifecycle.get("container") == "absent" or (
                    lifecycle.get("container") == "present"
                    and record(lifecycle.get("state")).get("running") is False
                ):
                    case.transport_expected = self._transport_expected(case)
                    case.transport_checks = validate_native_transport(
                        {
                            "binding": case.transport_binding,
                            "root": case.transport_observation,
                            "consumers": case.transport_consumers or {},
                        },
                        expected=case.transport_expected,
                    )
                    if case.report is None:
                        msg = "Legacy terminal shutdown lacks its receiver report"
                        raise NativeError(msg)
                    self.validate_report(case)
                    break
                # A terminal fault never renews the lease or inspects a known
                # destroyed Docker object. Collection uses its pinned home.
                self.pause(deadline)
                continue
            if case.report is not None:
                if (
                    case.name == "frontend"
                    and self.config.image_selection.display_backend == "stock-labwc"
                    and case.report.get("status") == "passed"
                ):
                    # ES can start after the pre-gate app snapshot. Keep that
                    # proof, but join the completed report to a current one.
                    initial = case.isolation
                    self.inspect(case, deadline)
                    case.isolation = dict(record(case.isolation), initial=initial)
                self._settle_provider(case)
                self.validate_report(case)
                break
            if self._renew_live_case(case, deadline):
                break
            self.pause(deadline)

    @staticmethod
    def _provider_unavailability(observed: dict[str, object]) -> str | None:
        """Accept only a positive host view or a typed missing prerequisite."""
        if observed.get("status") == "unavailable":
            reason = text(observed.get("reason"))
            failure = record(observed.get("failure"))
            if (
                reason not in PROVIDER_UNAVAILABLE_REASONS
                or failure.get("operation") != "provider-prerequisites"
                or failure.get("class") != "FileNotFoundError"
                or type(failure.get("errno")) is not int
                or failure.get("errno") != errno.ENOENT
            ):
                message = "Invalid missing renderer-provider prerequisite"
                raise NativeError(message)
            return reason
        if observed.get("status") != "available":
            message = "Invalid renderer-provider preflight disposition"
            raise NativeError(message)
        device = record(observed.get("device"))
        if not (
            type(device.get("major")) is int
            and text_number(device["major"]) > 0
            and type(device.get("minor")) is int
            and text_number(device["minor"]) >= 0
            and sequence(observed.get("sources"))
        ):
            message = "Incomplete renderer-provider preflight observation"
            raise NativeError(message)
        return None

    def _provider_preflight(self, case: NativeCase) -> None:
        """Retain required provider prerequisites before allocating any case state."""
        observed = self.call(
            "provider-preflight", self.clock.now() + self.config.budgets.call, case
        )
        unavailable = self._provider_unavailability(observed)
        prerequisite_name = case.name + "-provider-prerequisites.json"
        self._publish_artifact(
            prerequisite_name,
            json.dumps(observed, sort_keys=True).encode() + b"\n",
        )
        case.captures[prerequisite_name] = prerequisite_name
        if unavailable is not None:
            message = (
                "Required renderer-provider host view is unavailable: " + unavailable
            )
            raise MediaError(message)
        if not isinstance(self.transport, ProviderCommandTransport):
            message = "Required provider observation transport is unavailable"
            raise MediaError(message)

    def run_case(self, case: NativeCase) -> None:
        """Allocate, create once, inspect, lease, observe and always clean up."""
        b = self.config.budgets
        allocation_attempted = False
        try:
            self.phase = case.name + ":preflight"
            self.discover(self.clock.now() + b.call, None)
            if case.name in ("psx-duckstation", "psx-duckstation-vulkan"):
                self._provider_preflight(case)
            allocation_attempted = True
            case.pin = record(
                self.call("allocate", self.clock.now() + b.call, case).get("pin")
            )
            self._start_provider(case)
            self.phase = case.name + ":create"
            case.create_dispatched = True
            response = self.call(
                "create", self.clock.now() + b.create, case, payload=case.payload
            )
            case.lobby_id = text(response.get("lobby_id"))
            self._ready_case(case)
            self._observe_case(case)
        except (
            NativeError,
            MediaError,
            OSError,
            ValueError,
            InterruptedError,
        ) as error:
            case.errors.append(str(error))
            if case.original_failure is None:
                case.original_failure = failure_record(self.phase, error)
                self._checkpoint_failure(self.phase, error)
            elif (
                case.original_failure.get("class") == "MediaError"
                and case.original_failure.get("operation") == "media-selection"
            ):
                case.diagnostic_failures.append(failure_record(self.phase, error))
            if isinstance(error, MediaError):
                case.blocked_reason = str(error)
            if isinstance(error, InterruptedError) or (
                self.phase.endswith((":startup", ":scenario"))
                and "discover" in str(error).lower()
            ):
                self.interrupted = str(error)
                case.interruption = str(error)
        finally:
            try:
                self._settle_provider(case, abort=True)
            except (RuntimeError, OSError, ValueError) as error:
                case.diagnostic_failures.append(
                    failure_record("settle-renderer-provider", error)
                )
            if case.pin is not None:
                self.cleanup_case(case)
            elif allocation_attempted:
                case.cleanup = {
                    "status": "incomplete",
                    "state_relative": "test-runs/" + case.case_id,
                    "reason": (
                        "Allocation identity response unavailable; state is not "
                        "authorized for removal"
                    ),
                }
            else:
                case.cleanup = {"status": "passed", "allocation": "not-started"}

    def pause(self, deadline: float) -> None:
        """Observe within a deadline without an off-by-one boundary action."""
        remaining = deadline - self.clock.now()
        if remaining <= 0:
            msg = "Phase deadline expired"
            raise NativeError(msg)
        self.clock.sleep(min(self.config.budgets.poll, remaining))

    def _cleanup_evidence(self, case: NativeCase) -> None:
        """Retain final independent evidence after startup or scenario failure."""
        evidence_deadline = self.clock.now() + self.config.budgets.evidence
        if self._recovery_deadline is not None:
            # A crashed producer may never publish a report. Preserve the
            # saved teardown window inside the same absolute recovery limit.
            evidence_deadline = min(
                evidence_deadline,
                self._recovery_deadline.expires_at - self.config.budgets.cleanup,
            )
        try:
            while True:
                self.collect(case, evidence_deadline, diagnose_missing=True)
                if case.report is not None:
                    break
                self.pause(evidence_deadline)
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            case.errors.append("Evidence collection: " + str(error))

    @staticmethod
    def _require_resolved_startup(case: NativeCase) -> None:
        """Require observed startup before accepting create cancellation."""
        if not case.startup_resolved:
            msg = "Unresolved dispatched startup has no qualified cancellation barrier"
            raise NativeError(msg)

    def _confirm_absence(
        self,
        case: NativeCase,
        failures: list[str],
        remove_stopped: Callable[[], object],
    ) -> bool:
        """Prove independent absence before authorizing disposable state removal."""
        if not case.create_dispatched:
            return True
        deadline = (
            self._recovery_deadline.expires_at
            if self._recovery_deadline is not None
            else self.clock.now() + self.config.budgets.cleanup
        )
        removal_attempted = False
        try:
            while True:
                observed = self.discover(deadline, case, enforce_ownership=False)
                containers = [record(v) for v in sequence(observed.get("containers"))]
                lobbies = sequence(observed.get("lobbies"))
                if (
                    containers
                    and not removal_attempted
                    and all(
                        v.get("running") is False and v.get("paused") is False
                        for v in containers
                    )
                ):
                    remove_stopped()
                    removal_attempted = True
                if not lobbies and not containers:
                    self._require_resolved_startup(case)
                    return self._settle_service_case(case, deadline)
                self.pause(deadline)
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Absence confirmation: " + str(error))
        return False

    def _settle_service_case(self, case: NativeCase, deadline: float) -> bool:
        """Observe withdrawal using only the remaining owned-absence budget."""
        absent = True
        failure: Exception | None = None
        try:
            while True:
                try:
                    require_absent_pulse_route(self.service_health, case.lobby_id)
                except PulseRoutePresentError:
                    # Wolf can unload the sink after Docker and the lobby are gone.
                    if self.clock.now() < deadline:
                        self.pause(deadline)
                    if self.clock.now() >= deadline:
                        raise
                else:
                    break
                observed = self.discover(deadline, case, enforce_ownership=False)
                absent = not (observed.get("lobbies") or observed.get("containers"))
                if not absent:
                    failure = NativeError(
                        "Owned native resources reappeared during Pulse withdrawal"
                    )
                    break
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failure = error
        if failure is not None:
            self.interrupted = self.interrupted or str(failure)
            case.diagnostic_failures.append(
                failure_record("service-preservation", failure)
            )
        else:
            case.pulse_absence = {
                "origin": self.service_health_observations[-1],
                "lobby_id": case.lobby_id,
                "container_id": case.container_id,
                "lobbies": [],
                "containers": [],
            }
        # Audio failure does not invalidate independent Docker and lobby absence.
        return absent

    def _cleanup_stop_container(
        self,
        case: NativeCase,
        failures: list[str],
        stop: Callable[[], object],
    ) -> None:
        """Stop only an owned container still present after fresh discovery."""
        try:
            observed = self.discover(
                self.clock.now() + self.config.budgets.call,
                case,
                enforce_ownership=False,
            )
            if sequence(observed.get("containers")):
                stop()
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Container stop discovery: " + str(error))

    def cleanup_case(self, case: NativeCase) -> None:
        """Attempt independent teardown steps even after evidence/stop failure."""
        self.phase = case.name + ":cleanup"
        case.reached_stages.append("cleanup")
        attempts: list[object] = []
        failures: list[str] = []

        # Foreground teardown uses independent call and absence budgets. Explicit
        # SSH recovery shares its deadline without inheriting any old clock.
        def attempt(action: str, **values: object) -> dict[str, object] | None:
            try:
                result = self.call(
                    action, self.clock.now() + self.config.budgets.call, case, **values
                )
                observation: dict[str, object] = {
                    "operation": action,
                    "status": "passed",
                }
                if result.get("already_absent") is True:
                    observation["already_absent"] = True
                attempts.append(observation)
            except (NativeError, OSError, ValueError, InterruptedError) as error:
                failures.append(action + ": " + str(error))
                attempts.append({"operation": action, "status": "failed"})
                return None
            else:
                return result

        attempt("revoke")
        self._cleanup_evidence(case)
        # Recover even a lost create response using the exact runner record, profile,
        # label, immutable image and effective state evidence. Never retry create.
        try:
            self.discover(
                self.clock.now() + self.config.budgets.call,
                case,
                enforce_ownership=False,
            )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Ownership recovery: " + str(error))
        if case.lobby_id is not None:
            attempt("stop_lobby")
        if case.container_id is not None:
            # A stop may race Wolf's own removal. Fresh discovery distinguishes
            # confirmed absence from a failed inspect before another operation.
            self._cleanup_stop_container(
                case, failures, lambda: attempt("stop_container")
            )
        absent = self._confirm_absence(
            case, failures, lambda: attempt("remove_container")
        )
        removed = False
        if absent:
            removed = attempt("remove_state") is not None
        else:
            failures.append(
                "Disposable state retained because native absence/startup is unresolved"
            )
        case.cleanup = {
            "status": "passed" if absent and removed and not failures else "incomplete",
            "attempts": attempts,
            "errors": failures,
            "lobby_absent": absent,
            "container_absent": absent,
            "state_removed": removed,
            "startup_resolved": case.startup_resolved,
            "known_lobby_id": case.lobby_id,
            "known_container_id": case.container_id,
            "state_relative": "test-runs/" + case.case_id,
        }

    def qualification_observations(self, case: NativeCase) -> NativeObservations:
        """Summarize validated native assertions and both independent cleanup gates.

        Revalidate the final collected probe before publishing reusable proof.
        Device consumption is backend-specific: SDL/SDL3 observations are actual
        consumption, not an inferred RetroArch final-keyboard check.
        """
        self.validate_report(case)
        probe = record(case.report)
        transition = record(probe.get("transition"))
        display = record(transition.get("stock_launch_display"))
        chord = record(probe.get("chord"))
        consumption = record(probe.get("native_device_consumption"))
        renderer = record(probe.get("renderer") or {})
        probe_cleanup = record(probe.get("cleanup"))
        return NativeObservations(
            stock_launch_display=(
                display.get("rendered_content") is True and display.get("live") is True
            ),
            live_before_chord=number(transition.get("live_before_chord_seconds"))
            >= MIN_EMULATOR_LIVE_SECONDS,
            native_guide_start=(
                transition.get("native_guide_start") is True
                and chord.get("pressed") is True
                and chord.get("released") is True
            ),
            same_emulator_exited=transition.get("same_emulator_exited") is True,
            launcher_completed=(
                type(transition.get("launcher_code")) is int
                and transition.get("launcher_code") == 0
            ),
            native_device_consumed=(
                consumption.get("status") == "passed" if consumption else None
            ),
            stock_integrity=record(probe.get("stock_integrity")).get("unchanged")
            is True,
            evidence_retained=bool(case.captures) and not case.errors,
            cleanup_complete=(
                probe_cleanup.get("status") == "passed"
                and probe_cleanup.get("forced_emulator_teardown") is False
                and transition.get("forced_teardown") is False
                and case.cleanup.get("status") == "passed"
                and all(
                    case.cleanup.get(key) is True
                    for key in ("lobby_absent", "container_absent", "state_removed")
                )
            ),
            renderer_selected=(
                text(renderer["selected"])
                if renderer.get("selected") is not None
                else None
            ),
            renderer_active=(
                text(renderer["active"]) if renderer.get("active") is not None else None
            ),
        )

    def _transport_dispositions(
        self, case: NativeCase | None
    ) -> list[dict[str, object]]:
        """Separate absent phases from reported but independently unqualified facts."""
        if case is not None and case.transport_checks:
            return case.transport_checks
        reported: dict[str, dict[str, object]] = {}
        proofs: dict[str, object] = {}
        if case is not None:
            proofs["consumer"] = case.transport_consumers
            if case.transport_observation is not None:
                proofs["root"] = case.transport_observation.get("receipt")
        for plane, value in proofs.items():
            if not isinstance(value, dict):
                continue
            rows = record(value).get("cases")
            if not isinstance(rows, list):
                continue
            for item in rows:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    row = record(item)
                    reported.setdefault(text(row["name"]), {})[plane] = row.get(
                        "status"
                    )
        return [
            {
                "name": name,
                "status": "failed" if name in reported else "not-run",
                "consumer_reported": reported.get(name, {}).get("consumer"),
                "root_reported": reported.get(name, {}).get("root"),
                "reason": "Independent root/consumer reduction incomplete"
                if name in reported
                else "No phase receipt",
            }
            for name in TRANSPORT_CASES
        ]

    def _case_rows(self, names: list[str]) -> list[dict[str, object]]:
        """Keep behavior, capture, cleanup and ownership dispositions separate."""
        rows: list[dict[str, object]] = []
        for name in names:
            case = next((c for c in reversed(self.cases) if c.name == name), None)
            if case is None:
                rows.append(
                    {
                        "name": name,
                        "status": "not-run",
                        "reason": self.interrupted
                        or "Prerequisite or previous cleanup barrier failed",
                    }
                )
            else:
                rows.append(
                    {
                        "name": name,
                        "status": "interrupted"
                        if case.interruption
                        else "failed"
                        if case.errors or case.report is None
                        else "skipped-no-media"
                        if case.report is not None
                        and case.report.get("status") == "skipped-no-media"
                        else "passed",
                        "reason": NO_MEDIA
                        if case.report is not None
                        and case.report.get("status") == "skipped-no-media"
                        else case.interruption
                        or "; ".join(case.errors)
                        or "Validated requested assertions",
                        "errors": case.errors,
                        "startup_observations": case.startup_observations,
                        "startup_observations_truncated": (
                            case.startup_observations_truncated
                        ),
                        "isolation": case.isolation,
                        "captures": case.captures,
                        "visual_acceptance": (
                            "unreviewed"
                            if name in visual_cases(self.config.image_selection)
                            else "not-required"
                        ),
                        "evidence": {
                            "transfer_status": "retained"
                            if case.captures
                            else "missing",
                            "assertions_validated": not case.errors
                            and case.report is not None,
                            "files": case.captures,
                        },
                        "cleanup": case.cleanup,
                        "report": (
                            _private_probe_evidence(case.report)
                            if case.report is not None
                            and case.name not in ("frontend", "receivers")
                            else case.report
                        ),
                        "native_transport": {
                            "binding": sanitize(case.transport_binding),
                            "root": sanitize(case.transport_observation),
                            "consumers": sanitize(case.transport_consumers),
                            "expected": sanitize(case.transport_expected),
                            "checks": case.transport_checks,
                        }
                        if name == "receivers"
                        else None,
                    }
                )
                rows[-1]["ownership"] = self._case_ownership(case)
        return rows

    @staticmethod
    def _case_ownership(case: NativeCase) -> dict[str, object]:
        return {
            "case_id": case.case_id,
            "state_identity": case.pin,
            "create_dispatched": case.create_dispatched,
            "startup_resolved": case.startup_resolved,
            "lobby_id": case.lobby_id,
            "container_id": case.container_id,
        }

    def _assemble_report(
        self, names: list[str], errors: list[str], selected_case: EmulatorCase | None
    ) -> dict[str, object]:
        """Assemble maintained gates without inflating skips or smoke subsets."""
        rows = self._case_rows(names)
        passed = (
            not errors
            and not self.interrupted
            and len(self.cases) == len(names)
            and all(
                not c.errors
                and c.report is not None
                and c.cleanup.get("status") == "passed"
                for c in self.cases
            )
        )
        report: dict[str, object] = {
            "schema": 1,
            "run_id": self.run_id,
            "selectors": list(self.config.selectors),
            "status": "passed" if passed else "failed",
            "diagnostic_only": self.config.frontend_scope == "display",
            "image": self.config.image,
            "source": self.config.source,
            "stock_sha256": self.config.stock_sha256,
            "render_node": self.config.render_node,
            "video_caps": self.config.video_caps,
            "requested_mode": {
                "width": self.config.requested_mode.width,
                "height": self.config.requested_mode.height,
                "refresh": self.config.requested_mode.refresh,
            },
            "mrboom_display": self.config.mrboom_display,
            **self.config.image_selection.record(),
            "build_id": self.config.build_id,
            "frontend_scope": self.config.frontend_scope,
            "frontend_keyboard": (
                "not-run"
                if self.config.frontend_scope == "display"
                else "required-for-stock-labwc-frontend"
            ),
            "service_health": self.service_health,
            "service_health_observations": list(self.service_health_observations),
            "budgets_seconds": self.config.budgets.as_dict(),
            "phase": self.phase,
            "timings": self.timings,
            "errors": errors,
            "interruption": self.interrupted,
            "cases": rows,
            "required_receiver_checks": list(RECEIVER_CASES),
            "required_native_transport_checks": list(TRANSPORT_CASES),
            "limits": LIMITS,
            "emulator_exit_coverage": (
                selected_case.label + " native Guide+Start observed exit"
                if selected_case is not None
                and passed
                and any(row.get("status") == "passed" for row in rows)
                else "No emulator exit coverage"
            ),
            "preflight": {k: v for k, v in self.preflight.items() if k != "snapshot"},
        }
        report["full_frontend_receiver_gate"] = (
            all(
                row.get("status") == "passed"
                for row in rows
                if row["name"] in ("frontend", "receivers")
            )
            and sum(row["name"] in FRONTEND_RECEIVER_CASES for row in rows)
            == len(FRONTEND_RECEIVER_CASES)
            and not errors
            and not self.interrupted
        )
        report["counts"] = outcome_counts(rows)
        receiver = next((case for case in self.cases if case.name == "receivers"), None)
        observed_rows = (
            [record(v) for v in sequence(receiver.report.get("cases"))]
            if receiver is not None
            and receiver.report is not None
            and isinstance(receiver.report.get("cases"), list)
            else []
        )
        report["receiver_checks"] = [
            next(
                (row for row in observed_rows if row.get("name") == name),
                {"name": name, "status": "not-run"},
            )
            for name in RECEIVER_CASES
        ]
        report["native_transport_checks"] = self._transport_dispositions(receiver)
        evidence_complete = not errors and all(
            not case.errors and case.report is not None for case in self.cases
        )
        cleanup_complete = all(
            case.cleanup.get("status") == "passed" for case in self.cases
        ) and (
            self.parent_input is None
            or self.parent_input.get("cleanup_complete") is True
        )
        report["full_frontend_receiver_gate"] = bool(
            report["full_frontend_receiver_gate"]
            and evidence_complete
            and cleanup_complete
        )
        report["evidence_complete"] = evidence_complete
        report["cleanup_complete"] = cleanup_complete
        report["catalog_id"] = self.config.catalog.catalog_id
        report["layout"] = "src/batocera_gow"
        if self.parent_input is not None:
            report["parent_input"] = self.parent_input
            report["parent_input_evidence"] = self.parent_input_evidence
        report["full_regression_gate"] = False
        if "all" in self.config.selectors:
            report.update(
                aggregate_regression(
                    rows,
                    [record(value) for value in sequence(report["receiver_checks"])],
                    evidence_complete=evidence_complete,
                    cleanup_complete=cleanup_complete,
                    interrupted=self.interrupted is not None,
                    selection=self.config.image_selection,
                    parent_input=self.parent_input,
                    image=self.config.image,
                    build_id=self.config.build_id,
                )
            )
        visual_selected = any(
            case.name in visual_cases(self.config.image_selection)
            for case in self.cases
        )
        report["visual_acceptance"] = (
            "unreviewed" if visual_selected else "not-required"
        )
        report["acceptance_complete"] = (
            passed and evidence_complete and cleanup_complete and not visual_selected
        )
        if visual_selected:
            report["full_regression_gate"] = False
        if self.config.frontend_scope == "display":
            report["full_frontend_receiver_gate"] = False
            report["full_regression_gate"] = False
        if len(names) > 1:
            exit_cases = [
                case.name
                for case in self.cases
                if case.name not in ("frontend", "receivers")
                and not case.errors
                and case.report is not None
                and case.report.get("status") == "passed"
                and case.cleanup.get("status") == "passed"
            ]
            report["emulator_exit_cases"] = exit_cases
            report["emulator_exit_coverage"] = (
                "Native Guide+Start observed exit: " + ", ".join(exit_cases)
                if exit_cases
                else "No emulator exit coverage"
            )
        report["assertions"] = {
            "frontend": {
                "expected": "Normal frontend visible and final native transport ready",
                "observed": next(
                    (row["status"] for row in rows if row["name"] == "frontend"),
                    "not-run",
                ),
            },
            "receivers": {
                "expected": list(RECEIVER_CASES),
                "observed": report["receiver_checks"],
            },
            "native_transport": {
                "expected": report["required_native_transport_checks"],
                "observed": report["native_transport_checks"],
            },
            "emulator": {
                "expected": "stock-native-observed-exit-v3",
                "requires": [
                    "stock launch and rendered output",
                    "same live pinned emulator",
                    "native Guide+Start press/release",
                    "pinned emulator ended",
                    "stock launcher code zero",
                    "applicable native-device consumption",
                    "stock integrity",
                    "retained authenticated evidence",
                    "owned cleanup",
                ],
                "observed": [
                    {
                        "case": row["name"],
                        "status": row["status"],
                        "reason": row.get("reason"),
                    }
                    for row in rows
                    if row["name"] not in ("frontend", "receivers")
                ],
            },
        }
        return report

    def _qualifications(
        self, report: dict[str, object]
    ) -> dict[str, tuple[Qualification, NativeObservations]]:
        """Revalidate complete native success before publishing reusable proof."""
        qualifications: dict[str, tuple[Qualification, NativeObservations]] = {}
        if report.get("cleanup_complete") is True and not self.interrupted:
            for case in self.cases:
                rows = [
                    record(value)
                    for value in sequence(report.get("cases"))
                    if record(value).get("case_id") == case.canonical_id
                ]
                if len(rows) != 1 or rows[0].get("status") != "passed":
                    continue
                definition = get_case(text(case.canonical_id))
                if (
                    definition.adapter != "session"
                    or definition.control != "none"
                    or "@" in definition.id
                ):
                    continue
                if sum(other.name == case.name for other in self.cases) != 1:
                    continue
                if (
                    case.name in ("frontend", "receivers")
                    or case.name in visual_cases(self.config.image_selection)
                    or record(case.report).get("status") != "passed"
                ):
                    continue
                observations = self.qualification_observations(case)
                identity = case_identity(
                    case.name,
                    record(case.report),
                    self.config.image,
                    selection=self.config.image_selection,
                    build_id=self.config.build_id,
                )
                qualified = evaluate_qualification(
                    identity,
                    Qualification("unqualified", None),
                    observations,
                    use_authorized=True,
                    distributed=False,
                    distribution_cleared=False,
                )
                if qualified.status != "qualified":
                    msg = "Validated native case could not qualify"
                    raise NativeError(msg)
                qualifications[case.name] = (qualified, observations)
        return qualifications

    def _publish_report(self, report: dict[str, object], names: list[str]) -> None:
        """Publish image-bound proof; downgrade every gate if publication fails."""
        try:
            qualifications = self._qualifications(report)
            if len(names) > 1:
                report["coverage"] = advertised_coverage(
                    tuple(qualifications),
                    tuple(
                        name for name in names if name not in ("frontend", "receivers")
                    ),
                    project_root=self.config.project_root,
                    selection=self.config.image_selection,
                )
            report_bytes = json.dumps(report, indent=2, sort_keys=True).encode() + b"\n"
            for name, (qualified, observations) in qualifications.items():
                self.artifacts.put(
                    name + "-qualification.json",
                    json.dumps(
                        {
                            "schema": 1,
                            "report": "report.json",
                            "qualification": asdict(qualified),
                            "observations": asdict(observations),
                            "limits": list(LIMITS),
                        },
                        indent=2,
                        sort_keys=True,
                    ).encode()
                    + b"\n",
                )
            self.artifacts.put("report.json", report_bytes)
        except (NativeError, OSError, ValueError, TypeError) as error:
            report["status"] = "failed"
            report["full_regression_gate"] = False
            report["full_frontend_receiver_gate"] = False
            report["evidence_complete"] = False
            report["publication_error"] = str(error)
            report["publication_failure"] = failure_record("publish-report", error)
            if len(names) > 1:
                report["coverage"] = advertised_coverage(
                    (),
                    tuple(
                        name for name in names if name not in ("frontend", "receivers")
                    ),
                    project_root=self.config.project_root,
                    selection=self.config.image_selection,
                )
            raise

    def run(self) -> dict[str, object]:
        """Protect original qualified inputs throughout all effectful consumption."""
        paths = tuple(
            Path(value.proof_path) for value in self.config.qualified_inputs.values()
        )
        with protect_evidence(paths):
            for value in self.config.qualified_inputs.values():
                if self.load_qualification(Path(value.proof_path)) != value:
                    message = "Qualified evidence changed before authorized use"
                    raise NativeError(message)
            try:
                result = self._run_owned()
                self.retention_pass()
                return result
            finally:
                if self.context is not None:
                    self.context.close()

    def _run_definitions(self, initial: NativeConfig) -> tuple[CaseDefinition, ...]:
        """Admit the selected recipes and execution owner before any run effects."""
        if initial.retained_review or not initial.selectors:
            message = "This configuration cannot authorize session execution"
            raise NativeError(message)
        if initial.execution_mode == "development" and (
            not initial.development_snapshot or not initial.development_mounts
        ):
            message = "Development execution requires a prepared coherent snapshot"
            raise NativeError(message)
        definitions = resolve_selectors(initial.selectors)
        if not initial.session_required and any(
            definition.applicable(initial.image_selection)
            and definition.adapter != "device-free-system"
            for definition in definitions
        ):
            message = "This configuration cannot authorize session execution"
            raise NativeError(message)
        return definitions

    def _run_owned(self) -> dict[str, object]:
        """Execute the manifest union serially with common admission and cleanup."""
        initial = self.config
        definitions = self._run_definitions(initial)
        if not isinstance(self.artifacts, Artifacts):
            message = "Execution requires the private artifact owner"
            raise NativeError(message)
        self.context = RunContext(
            self.artifacts,
            {
                "run_id": self.run_id,
                "image": initial.image,
                "build_id": initial.build_id,
                "selection": initial.image_selection.record(),
                "selectors": list(initial.selectors),
                "inventory": [
                    case.record(initial.image_selection) for case in definitions
                ],
                "target": initial.target,
                "target_kind": initial.target_kind,
                "target_identity": dict(initial.target_identity)
                if initial.target_identity is not None
                else None,
                "local_namespace": initial.local_namespace,
                "host_root": initial.host_root,
                "artifact_directory": str(self.artifacts.path),
                "configuration": initial.context_record(),
                "mode": initial.execution_mode,
                "retention_snapshot": self.retention_snapshot,
            },
        )
        self.retention_pass()
        rows: list[dict[str, object]] = []
        errors: list[dict[str, object]] = []
        for definition in definitions:
            if not definition.applicable(initial.image_selection):
                rows.append(
                    {
                        "case_id": definition.id,
                        "name": definition.id,
                        "status": "inapplicable",
                    }
                )
                continue
            if self.interrupted or any(
                case.cleanup.get("status") != "passed" for case in self.cases
            ):
                rows.append(
                    {
                        "case_id": definition.id,
                        "name": definition.id,
                        "status": "not-run",
                    }
                )
                continue
            if definition.adapter == "device-free-system":
                from batocera_gow.host.integration_system import run_system_definition  # noqa: PLC0415 - the adapter borrows this coordinator without an import cycle.

                rows.append(run_system_definition(self, definition, initial))
                self.retention_pass()
                continue
            if definition.adapter != "session":
                message = (
                    "Selected recipe requires the maintained explicit host adapter"
                )
                raise NativeError(message)
            rows.append(self._run_session_definition(definition, initial))
            self.retention_pass()
        self.config = initial
        status = aggregate_status(rows)
        cleanup = all(case.cleanup.get("status") == "passed" for case in self.cases)
        summary_names = list(
            dict.fromkeys(
                definition.legacy_name
                for definition in definitions
                if definition.adapter == "session"
            )
        )
        selected_case = (
            emulator_case(definitions[0].legacy_name)
            if len(definitions) == 1 and definitions[0].probe == "emulator"
            else None
        )
        summary: dict[str, object] = (
            self._assemble_report(summary_names, [], selected_case)
            if summary_names
            else {"full_frontend_receiver_gate": False}
        )
        if len(definitions) == 1:
            recipe = definitions[0]
            summary.update(
                frontend_scope=recipe.frontend_scope,
                diagnostic_only=recipe.frontend_scope == "display",
                requested_mode={
                    "width": recipe.width,
                    "height": recipe.height,
                    "refresh": recipe.refresh,
                },
                mrboom_display=recipe.display or initial.mrboom_display,
            )
            if recipe.frontend_scope == "display":
                summary["full_frontend_receiver_gate"] = False
        report: dict[str, object] = {
            **summary,
            "schema": 3,
            "manifest_version": MANIFEST_VERSION,
            "run_id": self.run_id,
            "selectors": list(initial.selectors),
            "image": initial.image,
            "build_id": initial.build_id,
            **initial.image_selection.record(),
            "status": status,
            "cases": rows,
            "errors": errors,
            "cleanup_complete": cleanup,
            "evidence_complete": all(
                row.get("diagnostics") != "failed" for row in rows
            ),
            "counts": outcome_counts(rows),
            "acceptance_complete": status == "passed",
            "full_regression_gate": status == "passed"
            and "all" in initial.selectors
            and initial.execution_mode == "packaged",
            "debug": initial.debug,
            "mode": initial.execution_mode,
            "development_snapshot": initial.development_snapshot,
            "packaged_acceptance": initial.execution_mode == "packaged"
            and status == "passed",
            "interruption": self.interrupted,
        }
        try:
            self._publish_report(report, summary_names)
            self.context.settled(
                text(report.get("status")),
                cleanup_complete=cleanup,
                keep_foreground=True,
            )
        except (NativeError, OSError, ValueError, TypeError) as error:
            report.update(
                status="failed",
                evidence_complete=False,
                acceptance_complete=False,
                full_regression_gate=False,
                publication_failure=failure_record("publish-report", error),
            )
        return report

    def _admit_launcher_stage(self, case: NativeCase, owned: Artifacts) -> None:
        """Record only a retained positively identified original launcher role."""
        for filename in case.captures:
            if not filename.endswith(
                ("launcher-private.json", "launcher-output-private.json")
            ):
                continue
            try:
                launcher = record(
                    record(
                        json.loads(read_private_artifact(owned.path / filename))
                    ).get("launcher")
                )
                if (
                    type(launcher.get("pid")) is int
                    and text_number(launcher["pid"]) > 0
                    and type(launcher.get("start")) is int
                    and text_number(launcher["start"]) > 0
                ):
                    case.reached_stages.append("launcher")
                    break
            except (NativeError, OSError, ValueError) as error:
                case.diagnostic_failures.append(
                    failure_record("admit-launcher-role", error)
                )

    def _execute_session_case(
        self,
        case: NativeCase,
        definition: CaseDefinition,
        owned: Artifacts,
    ) -> None:
        """Retain requested inputs and original preflight failure semantics."""
        name = definition.legacy_name
        try:
            requested = self.selection_for(definition.id)
            if requested is not None:
                owned.put(
                    name + "-requested-selection.json",
                    json.dumps(requested, sort_keys=True).encode() + b"\n",
                )
            if definition.probe == "emulator":
                origin = self.config.replay_origins.get(
                    definition.id,
                    {
                        "original_requested": requested,
                        "original_observed": None,
                        "comparison": (
                            "explicit-request-unobserved"
                            if requested is not None
                            else "additional-content"
                        ),
                    },
                )
                owned.put(
                    name + "-replay-origin.json",
                    json.dumps(origin, sort_keys=True).encode() + b"\n",
                )
            self._execute_preflight()
            self.run_case(case)
        except (
            NativeError,
            MediaError,
            OSError,
            ValueError,
            InterruptedError,
        ) as error:
            case.errors.append(str(error))
            case.original_failure = case.original_failure or failure_record(
                self.phase, error
            )
            if not case.create_dispatched and case.pin is None:
                case.cleanup = {"status": "passed", "allocation": "not-started"}
            if isinstance(error, InterruptedError) or self.phase == "preflight":
                self.interrupted = str(error)
        if case.report is not None and case.report.get("status") == "passed":
            case.reached_stages.append("rendered")

    def _reduce_session_case(
        self,
        case: NativeCase,
        definition: CaseDefinition,
        owned: Artifacts,
        row: dict[str, object],
    ) -> dict[str, object]:
        """Reduce the whole original case and preserve its paired renderer request."""
        name = definition.legacy_name
        observed_exchange = getattr(self.transport, "last_exchange", None)
        if isinstance(observed_exchange, Exchange):
            row["process_settlement"] = {
                **observed_exchange.facts,
                "payload_received": case.report is not None,
                "source_role": "owned-maintained-control-helper",
            }
        row["evidence"] = {
            "files": {
                "case-context.json": "case-context.json",
                "case-observations.json": "case-observations.json",
                **{
                    key.removeprefix(name + "-"): value
                    for key, value in case.captures.items()
                },
            }
        }
        reduced = reduce_case(
            definition,
            row,
            selection=self.config.image_selection,
            directory=owned.path,
        )
        if (
            name in ("psx-duckstation", "psx-duckstation-vulkan")
            and name + "-selection.json" in case.captures
        ):
            prepared = read_reproduction_record(owned.path / (name + "-selection.json"))
            intended = self.selection_for(definition.id)
            if intended is not None and prepared != intended:
                message = "DuckStation renderers used different selected media"
                raise NativeError(message)
            self.replay_selections[definition.id] = prepared
        return reduced

    def _run_session_definition(
        self, definition: CaseDefinition, initial: NativeConfig
    ) -> dict[str, object]:
        """Give every independent recipe its own publisher and disposable state."""
        parent = self.artifacts
        if not isinstance(parent, Artifacts):
            message = "Session execution requires an owned artifact publisher"
            raise NativeError(message)
        self.active_definition = definition
        self.config = replace(
            initial,
            selectors=(definition.id,),
            negative_control=definition.control,
            receiver_case=definition.id.removeprefix("receivers/")
            if definition.probe == "receivers"
            else None,
            frontend_scope=definition.frontend_scope,
            mrboom_display=definition.display or initial.mrboom_display,
            requested_mode=ProducerMode(
                width=definition.width,
                height=definition.height,
                refresh=definition.refresh,
            ),
        )
        if self.context is not None and "configuration" not in self.context.state:
            self.context.state["configuration"] = initial.context_record()
            self.context.commit()
        try:
            with Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id=definition.id
            ) as owned:
                self.artifacts = owned
                declaration = definition.record(initial.image_selection)
                owned.put(
                    "case-context.json",
                    json.dumps(
                        {
                            "case_id": definition.id,
                            "contract_version": definition.contract_version,
                            "declaration": declaration,
                            "image": initial.image,
                            "build_id": initial.build_id,
                            "debug": initial.debug,
                            "mode": initial.execution_mode,
                            "development_snapshot": initial.development_snapshot,
                            "selection": initial.image_selection.record(),
                        },
                        sort_keys=True,
                    ).encode()
                    + b"\n",
                )
                name = definition.legacy_name
                try:
                    case = self.make_case(name)
                except (NativeError, MediaError, OSError, ValueError) as error:
                    blocked = {
                        "case_id": definition.id,
                        "name": definition.id,
                        "image": initial.image,
                        "build_id": initial.build_id,
                        "selection": initial.image_selection.record(),
                        "debug": initial.debug,
                        "contract_version": definition.contract_version,
                        "declaration": declaration,
                        "status": "blocked"
                        if isinstance(error, MediaError)
                        else "failed",
                        "original_failure": failure_record("case-prerequisites", error),
                        "cleanup": {"status": "passed", "allocation": "not-started"},
                        "artifact_directory": owned.path.relative_to(
                            parent.path
                        ).as_posix(),
                        "reached_stages": ["preparation"],
                        "evidence": {
                            "files": {"case-context.json": "case-context.json"}
                        },
                    }
                    return reduce_case(
                        definition,
                        blocked,
                        selection=initial.image_selection,
                        directory=owned.path,
                    )
                case.canonical_id = definition.id
                case.evidence_directory = owned.path
                case.reached_stages.append("preparation")
                self.cases.append(case)
                self._execute_session_case(
                    case=case, definition=definition, owned=owned
                )
                self._admit_session_pulse(case)
                self._admit_launcher_stage(case, owned)
                observations = {
                    "schema": 1,
                    "case_id": definition.id,
                    "resource_case_id": case.case_id,
                    "token": case.token,
                    "configuration": self.config.context_record(),
                    "payload": case.payload,
                    "runner": case.runner,
                    "pin": case.pin,
                    "pulse_inspection": case.pulse_inspection,
                    "pulse_absence": case.pulse_absence,
                    "pulse_exits": case.pulse_exits,
                    "container_id": case.container_id,
                    "lobby_id": case.lobby_id,
                    "isolation": case.isolation,
                    "transport_binding": case.transport_binding,
                    "transport_observation": case.transport_observation,
                    "transport_consumers": case.transport_consumers,
                    "transport_expected": case.transport_expected,
                    "transport_checks": case.transport_checks,
                    "keyboard_observation": case.keyboard_observation,
                    "keyboard_binding": case.keyboard_binding,
                    "stock_game_stop_receipt": case.stock_game_stop_receipt,
                }
                self._publish_artifact(
                    "case-observations.json",
                    json.dumps(observations, sort_keys=True).encode() + b"\n",
                )
                row = self._case_rows([name])[0]
                row.update(
                    case_id=definition.id,
                    name=definition.id,
                    legacy_name=name,
                    image=initial.image,
                    build_id=initial.build_id,
                    selection=initial.image_selection.record(),
                    debug=initial.debug,
                    contract_version=definition.contract_version,
                    declaration=declaration,
                    reached_stages=case.reached_stages,
                    original_failure=case.original_failure,
                    diagnostic_failures=case.diagnostic_failures,
                    child_action_attempted=case.create_dispatched,
                    artifact_directory=owned.path.relative_to(parent.path).as_posix(),
                    behavior=(
                        "blocked"
                        if case.blocked_reason
                        or (
                            case.report is not None
                            and case.report.get("status") == "skipped-no-media"
                        )
                        else "passed"
                        if case.behavior_passed
                        else row["status"]
                    ),
                )
                return self._reduce_session_case(
                    case=case,
                    definition=definition,
                    owned=owned,
                    row=row,
                )
        finally:
            self.artifacts = parent
            self.config = initial

    def _admit_session_pulse(self, case: NativeCase) -> None:
        """Apply the common preservation gate once, after owned cleanup settles."""
        samples, self._pulse_samples = self._pulse_samples, []
        if self.interrupted or case.cleanup.get("status") != "passed":
            return
        if not samples and not case.create_dispatched:
            return
        try:
            require_pulse_case_preservation(
                samples,
                preflight=self.preflight,
                previous=self._previous_pulse_sample,
                case={"ownership": self._case_ownership(case), "cleanup": case.cleanup}
                if case.create_dispatched
                else None,
                witnesses={
                    "pulse_inspection": case.pulse_inspection,
                    "pulse_absence": case.pulse_absence,
                    "pulse_exits": case.pulse_exits,
                },
            )
        except AudioObservationError as error:
            self.interrupted = str(error)
            case.diagnostic_failures.append(
                failure_record("service-preservation", error)
            )
        else:
            self._previous_pulse_sample = samples[-1]

    def _execute_preflight(self) -> None:
        """Admit shared session infrastructure before each independent case."""
        self.phase = "preflight"
        self.preflight = self.call(
            "preflight",
            self.clock.now() + self.config.budgets.call,
            protected=[
                str(Path(self.config.host_root) / "profile-data"),
                *(
                    [self.config.roots.roms, self.config.roots.bios]
                    if self.config.roots is not None
                    else []
                ),
            ],
        )
        self.wolf_id = text(self.preflight.get("wolf_id"))
        self.discover(self.clock.now() + self.config.budgets.call, None)


def _capture_origins(report: dict[str, object]) -> dict[str, Path]:
    """Bind every retained review byte to one explicit original case directory."""
    origins: dict[str, Path] = {}
    for value in sequence(report.get("cases")):
        row = record(value)
        relative = (
            Path()
            if report.get("schema") == 1
            else Path(text(row.get("artifact_directory")))
        )
        if relative.is_absolute() or ".." in relative.parts:
            message = "Reviewed artifacts escape their original case"
            raise NativeError(message)
        names = set(record(row.get("captures", {})))
        names.update(
            text(name)
            for name in record(
                record(row.get("evidence", {})).get("files", {})
            ).values()
        )
        for name in names:
            if re.fullmatch(r"[a-z0-9_-]+\.(json|png|log)", name) is None:
                message = "Unsafe reviewed artifact name"
                raise NativeError(message)
            origin = relative / name
            if name in origins and origins[name] != origin:
                message = "Ambiguous complete case review origins"
                raise NativeError(message)
            origins[name] = origin
    return origins


def _admit_review_case(
    report_path: Path,
    report: dict[str, object],
    *,
    read_current: Callable[[Path], dict[str, object]] | None = None,
) -> None:
    """Historical review stays historical; current review needs current evidence."""
    if report.get("schema") == _NATIVE_REPORT_SCHEMA:
        from batocera_gow.host.integration_report import validate_saved_run  # noqa: PLC0415 - retained admission depends on this coordinator.

        reader = validate_saved_run if read_current is None else read_current
        if reader(report_path) != report:
            message = "Current review origin changed during admission"
            raise NativeError(message)


def _review_blobs(report_path: Path, report: dict[str, object]) -> dict[str, bytes]:
    """Read every declared owner-only artifact, with bounded PNG validation."""
    if (
        report.get("schema") == 1
        and "all" in sequence(report.get("selectors", []))
        and ImageSelection.from_record(report).display_backend == "stock-labwc"
    ):
        relative = Path(text(report.get("parent_input_evidence")))
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not relative.parts
            or not (report_path.parent / relative)
            .resolve()
            .is_relative_to(report_path.parent.resolve())
        ):
            message = "Invalid original parent-input evidence reference"
            raise NativeError(message)
        parent = retained_parent_input(
            report_path.parent / relative,
            image=text(report.get("image")),
            build_id=text(report.get("build_id")),
        )
        if parent != report.get("parent_input") or parent.get("status") != "passed":
            message = "Original normal parent-input regression failed"
            raise NativeError(message)
    blobs: dict[str, bytes] = {}
    for name, relative in _capture_origins(report).items():
        data = read_private_artifact(report_path.parent / relative)
        if name.endswith(".png"):
            png_identity(data)
        blobs[name] = data
    return blobs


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


def _prepare_guest_review(  # noqa: PLR0913 - retained evidence, stock authority and independent review inputs stay explicit.
    report_path: Path,
    stock_inventory: dict[str, object],
    *,
    reviewer: str,
    name: str,
    judgments: dict[str, object],
    project_root: Path,
    read_current: Callable[[Path], dict[str, object]] | None = None,
) -> tuple[dict[str, object], dict[str, bytes], Qualification, NativeObservations]:
    """Replay the maintained native reducer before accepting independent review."""
    report = record(json.loads(read_private_artifact(report_path)))
    _admit_review_case(report_path, report, read_current=read_current)
    blobs = _review_blobs(report_path, report)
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
        probe if report.get("schema") == _NATIVE_REPORT_SCHEMA else sanitize(probe)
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
    retained = RetainedEvidence(report_path.parent)
    coordinator = Coordinator(
        config=config,
        transport=retained,
        clock=SystemClock(),
        artifacts=retained,
        run_id=text(report.get("run_id")),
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
    observations = coordinator.qualification_observations(case)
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


def _prepare_mrboom_review(
    report_path: Path,
    stock_inventory: dict[str, object],
    *,
    reviewer: str,
    accepted: Sequence[str],
    read_current: Callable[[Path], dict[str, object]] | None = None,
) -> tuple[dict[str, object], dict[str, bytes]]:
    """Read independent captures and validate machine gates before visual review."""
    original = read_private_artifact(report_path)
    report = record(json.loads(original))
    _admit_review_case(report_path, report, read_current=read_current)
    blobs = _review_blobs(report_path, report)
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


def _mrboom_review_qualification(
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


def review_mrboom_artifacts(
    report_path: Path,
    stock_manifest: Path,
    *,
    reviewer: str,
    accepted: Sequence[str],
) -> Path:
    """Publish separately reviewed evidence locally without touching raw history."""
    with protect_evidence((report_path,), exclusive=True):
        refuse_new_review(report_path.parent)
        reviewed, blobs = _prepare_mrboom_review(
            report_path=report_path,
            stock_inventory=_review_stock_inventory(stock_manifest),
            reviewer=reviewer,
            accepted=accepted,
        )
        probe = record(json.loads(blobs["mrboom-mrboom-emulator-probe.json"]))
        qualified, observations = _mrboom_review_qualification(reviewed, probe)
        return _publish_native_review(
            report_path=report_path,
            name="mrboom-mrboom",
            reviewed=reviewed,
            blobs=blobs,
            qualified=qualified,
            observations=observations,
        )


def review_xenia_artifacts(
    report_path: Path,
    stock_manifest: Path,
    *,
    reviewer: str,
    judgments: dict[str, object],
    project_root: Path,
) -> Path:
    """Publish independently reviewed fresh/cold proof without native operations."""
    with protect_evidence((report_path,), exclusive=True):
        refuse_new_review(report_path.parent)
        reviewed, blobs, qualified, observations = _prepare_guest_review(
            report_path=report_path,
            stock_inventory=_review_stock_inventory(stock_manifest),
            reviewer=reviewer,
            name=XENIA_CASE,
            judgments=judgments,
            project_root=project_root,
        )
        return _publish_native_review(
            report_path=report_path,
            name=XENIA_CASE,
            reviewed=reviewed,
            blobs=blobs,
            qualified=qualified,
            observations=observations,
        )


def review_xemu_artifacts(
    report_path: Path,
    stock_manifest: Path,
    *,
    reviewer: str,
    judgments: dict[str, object],
    project_root: Path,
) -> Path:
    """Publish selected-guest xemu review only after all native gates replay."""
    with protect_evidence((report_path,), exclusive=True):
        refuse_new_review(report_path.parent)
        reviewed, blobs, qualified, observations = _prepare_guest_review(
            report_path=report_path,
            stock_inventory=_review_stock_inventory(stock_manifest),
            name=XEMU_CASE,
            reviewer=reviewer,
            judgments=judgments,
            project_root=project_root,
        )
        return _publish_native_review(
            report_path=report_path,
            name=XEMU_CASE,
            reviewed=reviewed,
            blobs=blobs,
            qualified=qualified,
            observations=observations,
        )


def _review_stock_inventory(stock_manifest: Path) -> dict[str, object]:
    """Read the selected complete stock inventory for native proof replay."""
    return record(record(json.loads(stock_manifest.read_bytes())).get("entries"))


def _publish_native_review(  # noqa: PLR0913 - keep raw, derived and exact qualification authorities explicit.
    *,
    report_path: Path,
    name: str,
    reviewed: dict[str, object],
    blobs: dict[str, bytes],
    qualified: Qualification,
    observations: NativeObservations,
) -> Path:
    """Use one private review publication transaction for every reviewed case."""
    reviewed_bytes = json.dumps(reviewed, indent=2, sort_keys=True).encode() + b"\n"
    origins = _capture_origins(reviewed)
    with ExitStack() as stack:
        context: RunContext | None = None
        if reviewed.get("schema") == _NATIVE_REPORT_SCHEMA:
            artifacts, context = stack.enter_context(
                review_artifacts(report_path, name)
            )
        else:
            artifacts = stack.enter_context(
                Artifacts(report_path.parent, uuid.uuid4().hex)
            )
        for artifact_name, data in blobs.items():
            artifacts.put_relative(origins[artifact_name].as_posix(), data)
        artifacts.put("original-report.json", read_private_artifact(report_path))
        if reviewed.get("schema") == _NATIVE_REPORT_SCHEMA:
            for value in sequence(reviewed.get("service_health_observations", [])):
                relative = Path(text(value))
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or not relative.parts
                ):
                    message = "Reviewed health origin escapes its original run"
                    raise NativeError(message)
                artifacts.put_relative(
                    relative.as_posix(),
                    read_private_artifact(report_path.parent / relative),
                )
            original_context = read_private_artifact(
                report_path.parent / "run-context.json"
            )
            artifacts.put("original-run-context.json", original_context)
        artifacts.put(
            name + "-qualification.json",
            json.dumps(
                {
                    "schema": 1,
                    "report": "report.json",
                    "qualification": asdict(qualified),
                    "observations": asdict(observations),
                    "limits": LIMITS,
                },
                indent=2,
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        artifacts.put("report.json", reviewed_bytes)
        if context is not None:
            context.settled(
                text(reviewed.get("status")),
                cleanup_complete=True,
                keep_foreground=True,
            )
        return artifacts.path


def consume_native_review(
    report_path: Path,
    reviewed_path: Path,
    stock_manifest: Path,
    *,
    project_root: Path | None = None,
) -> dict[str, object]:
    """Revalidate a review against exact original bytes and every retained proof.

    This read-only operation neither replays a case nor publishes another review.
    Only the explicitly reviewed visual disposition may differ from raw evidence.
    Xenia requires an explicit project root for its selected stock catalog.
    """
    return validate_retained_review(
        report_path=report_path,
        reviewed_path=reviewed_path,
        stock_inventory=_review_stock_inventory(stock_manifest),
        project_root=project_root,
    )


def validate_retained_review(
    *,
    report_path: Path,
    reviewed_path: Path,
    stock_inventory: dict[str, object],
    project_root: Path | None,
    read_current: Callable[[Path], dict[str, object]] | None = None,
) -> dict[str, object]:
    """Recompute a saved review against the already selected stock inventory.

    A report consumer may supply its own reader to keep nested validation in the
    same saved-run traversal. This operation never publishes or replays a case.
    """
    reviewed = record(json.loads(read_private_artifact(reviewed_path)))
    if reviewed.get("schema") == _NATIVE_REPORT_SCHEMA:
        context = record(
            json.loads(read_private_artifact(reviewed_path.parent / "run-context.json"))
        )
        retired = admit_retired_report(
            path=reviewed_path, report=reviewed, context=context
        )
        if retired is not None:
            from batocera_gow.host.integration_report import validate_saved_run  # noqa: PLC0415 - current report admission reuses this consumer for nonretired reviews.

            reader = validate_saved_run if read_current is None else read_current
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
        expected, blobs, qualified, observations = _prepare_guest_review(
            report_path=report_path,
            stock_inventory=stock_inventory,
            name=name,
            reviewer=text(visual.get("reviewer")),
            judgments=record(visual.get("judgments")),
            project_root=project_root,
            read_current=read_current,
        )
    elif name == "mrboom-mrboom":
        expected, blobs = _prepare_mrboom_review(
            report_path=report_path,
            stock_inventory=stock_inventory,
            reviewer=text(visual.get("reviewer")),
            accepted=tuple(record(visual.get("judgments"))),
            read_current=read_current,
        )
        probe = record(json.loads(blobs[name + "-emulator-probe.json"]))
        qualified, observations = _mrboom_review_qualification(expected, probe)
    else:
        msg = "Unknown native visual review case"
        raise NativeError(msg)
    if (
        reviewed != expected
        or read_private_artifact(reviewed_path.parent / "original-report.json")
        != read_private_artifact(report_path)
        or any(
            read_private_artifact(
                reviewed_path.parent / _capture_origins(expected)[name]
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


def _inspection_metadata(value: object) -> dict[str, object]:
    """Project stock entries to the metadata observed by native diagnostics."""
    entry = record(value)
    common = {name: entry.get(name) for name in ("type", "mode", "uid", "gid")}
    kind = common["type"]
    size = entry.get("size", 0) if kind == stat.S_IFREG else 0
    link = entry.get("target", "") if kind == stat.S_IFLNK else ""
    if (
        any(type(item) is not int for item in common.values())
        or kind not in (stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK)
        or type(size) is not int
        or size < 0
        or not isinstance(link, str)
    ):
        message = "Stock diagnostic metadata is incomplete"
        raise NativeError(message)
    return {**common, "size": size, "link": link}


def load_integrity(
    build_path: Path,
    stock_path: Path,
    selectors: Sequence[str] = ("nes/fceumm",),
) -> tuple[str, str, str, dict[str, object]]:
    """Read selected stock inventory without comparing the current worktree."""
    build = record(json.loads(build_path.read_text(encoding="utf-8")))
    selection = ImageSelection.from_record(build)
    contract = StockContract(selection)
    if (
        build.get("schema") != BUILD_MANIFEST_SCHEMA
        or build.get("status") != "success"
        or build.get("inventory_verified") is not True
        or re.fullmatch(r"[a-f0-9]{32}", text(build.get("build_id"))) is None
    ):
        msg = "Successful exact-image stock inventory evidence required"
        raise NativeError(msg)
    preservation = record(build.get("preservation"))
    if (
        preservation.get("schema") != PRESERVATION_SCHEMA
        or preservation.get("image") != build.get("image_id")
        or preservation.get("build_id") != build.get("build_id")
    ):
        msg = "Selected stock/runtime preservation evidence differs"
        raise NativeError(msg)
    stock = record(
        record(json.loads(stock_path.read_text(encoding="utf-8"))).get("entries")
    )
    required, prefixes = stock_inspection_scope(selection, selectors)
    inventory: dict[str, object] = {
        name: _inspection_metadata(value)
        for name, value in stock.items()
        if (
            name in required
            or name.startswith("/etc/hotkeygen/")
            or (name.startswith(prefixes) and name.endswith(".py"))
        )
    }
    if not required.issubset(inventory) or not any(
        name.startswith(contract.package_root + "/evmapy/") and name.endswith(".py")
        for name in inventory
    ):
        msg = "Stock input/catalog inventory is incomplete"
        raise NativeError(msg)
    return (
        text(build.get("image_id")),
        text(build.get("adapter_revision")),
        text(build.get("input_sha256")),
        inventory,
    )


def _cli_settings(args: "_IntegrationOptions") -> HostSettings:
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


def _resolve_cli_settings(
    args: "_IntegrationOptions", settings: HostSettings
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
    args: "_IntegrationOptions",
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


def _cli_configuration(
    args: "_IntegrationOptions",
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
    _require_cli_applicability(selection=image_selection, definitions=definitions)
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


def _cli_invocation_context(args: "_IntegrationOptions") -> dict[str, object]:
    """Describe requested policy without promoting unobserved inputs to authority."""
    return {
        "run_id": uuid.uuid4().hex,
        "selectors": list(args.selectors),
        "mode": args.mode,
        "effective_debug": "1" if args.debug == "on" else "0",
        "debug_source": "integration-cli",
        "stage": "preparation",
        "actions_began": False,
        "image": None,
        "build_id": None,
        "selection": None,
        "target": None,
        "target_identity": None,
        "host_root": None,
        "host_execution_context": None,
    }


def _cli_failure_summary(operation: str, error: BaseException) -> dict[str, object]:
    """Expose attribution and errno, never original text, operands or environment."""
    return {
        "operation": operation,
        "class": type(error).__name__,
        "errno": error.errno if isinstance(error, OSError) else None,
    }


def _publish_cli_preparation_failure(
    *,
    error: BaseException,
    operation: str,
    context: RunContext | None,
    envelope: dict[str, object],
) -> None:
    """Retain the primary cause, with independent private publication if necessary."""
    envelope["last_entered"] = operation
    public: dict[str, object] = {
        "status": "failed",
        "failure": _cli_failure_summary(operation, error),
        "hint": "Check native invocation inputs; inspect the private failure context",
    }
    publication_failures: list[dict[str, object]] = []
    private_context: Path | None = None
    if context is not None:
        try:
            context.failed(operation=operation, error=error)
            context.settled("failed", cleanup_complete=True)
            private_context = context.artifacts.path / "run-context.json"
        except (NativeError, OSError, ValueError, TypeError) as publication:
            publication_failures.append(
                failure_record("publish-preparation", publication)
            )
        finally:
            context.close()
    if private_context is None:
        try:
            retained = retain_emergency_failure(
                primary_failure=failure_record(operation, error),
                publication_failure=(
                    publication_failures[0] if publication_failures else None
                ),
                original_run=(
                    Path(text(envelope["artifact_directory"]))
                    if "artifact_directory" in envelope
                    else None
                ),
                last_context=context.state if context is not None else envelope,
                preparation={"status": "failed", "actions_began": False},
            )
            private_context = retained / "foreground-failure.json"
        except (NativeError, OSError, ValueError, TypeError) as publication:
            publication_failures.append(
                failure_record("publish-independent-preparation", publication)
            )
    if private_context is not None:
        public["private_failure_context"] = str(private_context)
    else:
        public["private_failure_context_unavailable"] = True
        public["hint"] = (
            "Private evidence publication failed; check local evidence storage"
        )
    if publication_failures:
        public["publication_failures"] = [
            {key: failure.get(key) for key in ("operation", "class", "errno")}
            for failure in publication_failures
        ]
    sys.stderr.write(json.dumps(public, sort_keys=True) + "\n")


def _require_cli_authorization(*, authorized: bool) -> None:
    """Require explicit native opt-in before reading target configuration."""
    if not authorized:
        message = "Explicit --authorize-native is required before target effects"
        raise NativeError(message)


def _prepare_image_cli(args: "_IntegrationOptions") -> int:
    """Prepare one exact image over SSH and report delivery after settlement."""
    # NativeSession imports Coordinator; invocation assembly breaks that cycle.
    from batocera_gow.host.native_preparation import open_native_session  # noqa: PLC0415

    operation = "resolve-settings"
    run_id = uuid.uuid4().hex
    receipt: Path | None = None
    try:
        settings = _cli_settings(args)
        operation = "validate-image-byte-limit"
        image_byte_limit(
            int(
                settings.get("BATOCERA_GOW_IMAGE_BYTE_LIMIT", str(IMAGE_BYTE_CEILING))
                or ""
            )
        )
        root = args.project_root.resolve()
        output = Path(
            settings.get("BATOCERA_GOW_OUTPUT")
            or root / "output/diagnostics/integration"
        )
        receipt = output.absolute() / run_id / "run-context.json"
        operation = "prepare-image"
        with open_native_session(
            settings=settings,
            project_root=root,
            authorized_target=args.native_authorized_target,
            authorized_root=args.native_authorized_root,
            enabled=args.authorize_native,
            worker_environment=os.environ,
            session_required=False,
            run_id=run_id,
            retire_obsolete_images=args.retire_obsolete_images,
        ) as session:
            operation = "finalize-image-preparation"
    except (NativeError, MediaError, OSError, ValueError, TypeError) as error:
        if receipt is not None and receipt.is_file():
            sys.stderr.write(
                json.dumps(
                    {
                        "run_id": run_id,
                        "status": "failed",
                        "failure": _cli_failure_summary(operation, error),
                        "private_failure_context": str(receipt),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        else:
            _publish_cli_preparation_failure(
                error=error,
                operation=operation,
                context=None,
                envelope={"run_id": run_id, "stage": "preparation"},
            )
        return 2

    return _report_image_preparation(session)


def _report_image_preparation(session: "NativeSession") -> int:
    """Reduce delivery independently of the empty runtime-case aggregate."""
    report = session.finish()
    preparation = record(report["preparation"])
    reused = preparation.get("reused")
    delivered = (
        session.prepared
        and preparation.get("status") == "passed"
        and type(reused) is bool
    )
    cleanup = report["cleanup_complete"] is True
    evidence = report["evidence_complete"] is True
    passed = delivered and cleanup and evidence
    summary = {
        "run_id": session.artifacts.path.name,
        "image": session.snapshot.image,
        "build_id": session.snapshot.build_id,
        "status": "passed" if passed else "failed",
        "delivery": ("reused" if reused is True else "loaded") if delivered else None,
        "cleanup_complete": cleanup,
        "evidence_complete": evidence,
        "private_evidence": str(
            session.artifacts.path / "image-preparation-private.json"
        ),
        "private_context": str(session.artifacts.path / "run-context.json"),
    }
    sys.stdout.write(json.dumps(summary, sort_keys=True) + "\n")
    return 0 if passed else 1


def _local_workflow_cleanup(
    args: "_IntegrationOptions", settings: HostSettings, snapshot: BuildSnapshot
) -> "WorkflowCleanup | None":
    """Assemble local cleanup only after the run's selected build is admitted."""
    if args.target != "local":
        return None
    from batocera_gow.host.cleanup import WorkflowCleanup  # noqa: PLC0415 - manual cleanup imports this transport.

    if args.build_manifest is None or args.stock_manifest is None:
        message = "Local cleanup requires the verified build and stock manifests"
        raise NativeError(message)
    return WorkflowCleanup.configured(
        settings=settings,
        snapshot=snapshot,
        manifest=args.build_manifest,
        stock=args.stock_manifest,
    )


def _run_cli(args: "_IntegrationOptions", budgets: Budgets) -> int:
    """Commit private invocation context before fallible native preparation."""
    # NativeSession imports Coordinator; invocation assembly breaks that cycle.
    from batocera_gow.host.native_preparation import NativeSession  # noqa: PLC0415

    envelope = _cli_invocation_context(args)
    context: RunContext | None = None
    artifacts: Artifacts | None = None
    operation = "authorize-native"
    try:
        try:
            _require_cli_authorization(authorized=args.authorize_native)
            operation = "resolve-settings"
            settings = _cli_settings(args)
            args.output = Path(
                settings.get("BATOCERA_GOW_OUTPUT")
                or args.project_root / "output/diagnostics/integration"
            )
            operation = "allocate-private-context"
            artifacts = Artifacts(args.output, text(envelope["run_id"]))
            envelope["artifact_directory"] = str(artifacts.path)
            context = RunContext(artifacts, envelope)
            operation = "observe-host-context"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            envelope["host_execution_context"] = observe_host_context()
            context.state["host_execution_context"] = envelope["host_execution_context"]
            context.completed(operation)
            operation = "resolve-native-settings"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            ssh, roots = _resolve_cli_settings(args, settings)
            context.completed(operation)
            operation = "verify-selected-build"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            config, snapshot, _selections = _cli_configuration(
                args=args, budgets=budgets, roots=roots, settings=settings
            )
            context.completed(operation)
            operation = "assemble-native-session"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            transport = _cli_transport(ssh)
            cleanup = _local_workflow_cleanup(
                args=args, settings=settings, snapshot=snapshot
            )
            artifacts.put(
                "invocation-preparation.json",
                json.dumps(context.state, sort_keys=True).encode() + b"\n",
            )
            context.close()
            envelope.update(context.state)
            context = None
            session = NativeSession(
                snapshot=snapshot,
                config=config,
                transport=transport,
                images=DockerImages(docker_command(settings.values)),
                artifacts=artifacts,
                workflow_cleanup=cleanup,
            )
        except (NativeError, MediaError, OSError, ValueError) as error:
            _publish_cli_preparation_failure(
                error=error, operation=operation, context=context, envelope=envelope
            )
            return 2
        return _execute_cli_session(args=args, session=session)
    finally:
        if context is not None:
            context.close()
        if artifacts is not None:
            artifacts.close()


def _execute_cli_session(
    *, args: "_IntegrationOptions", session: "NativeSession"
) -> int:
    """Execute the prepared canonical owner with borrowed signal handlers."""
    run_id = session.artifacts.path.name

    cancel_signal: int | None = None

    def interrupted(signum: int, _frame: object) -> None:
        nonlocal cancel_signal
        cancel_signal = signum
        raise InterruptedError("Operator signal " + str(signum))

    previous = {
        s: signal.signal(s, interrupted) for s in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        with session:
            session.run(*args.selectors)
        report = session.finish()
        sys.stdout.write(
            json.dumps(
                {
                    "run_id": run_id,
                    "status": report["status"],
                }
            )
            + "\n"
        )
        if cancel_signal is not None:
            return 128 + cancel_signal
        return 0 if report["status"] == "passed" else 1
    except BaseException:
        if session.emergency_contexts:
            sys.stderr.write(
                json.dumps(
                    {
                        "run_id": run_id,
                        "status": "failed",
                        "private_failure_contexts": [
                            str(path) for path in session.emergency_contexts
                        ],
                    }
                )
                + "\n"
            )
        raise
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        session.context.close()


def _require_review_origin(origin: Path | None) -> Path:
    """Require one explicit canonical origin without selecting a fallback."""
    if origin is None:
        message = "Explicit canonical review origin is required"
        raise NativeError(message)
    return origin


def _review_cli(args: "_IntegrationOptions", parser: argparse.ArgumentParser) -> int:
    """Validate and publish an independent local review without native execution."""
    if args.review_case is not None and "/" in args.review_case:
        if (
            not args.reviewer
            or args.judgments is None
            or args.accept_capture
            or args.selectors
            or len(args.from_run) > 1
            or bool(args.from_run) == (args.review_report is not None)
        ):
            parser.error(
                "Canonical review needs one origin, reviewer and "
                "per-capture content judgments"
            )
        from batocera_gow.host.integration_review_session import review_saved_case  # noqa: PLC0415 - local-only review reuses the coordinator reducer.

        try:
            supplied = read_reproduction_record(args.judgments)
            judgments = supplied
            origin = args.from_run[0] if args.from_run else args.review_report
            origin = _require_review_origin(origin)
            reviewed = review_saved_case(
                report_path=origin,
                case_id=args.review_case,
                reviewer=args.reviewer,
                judgments=judgments,
            )
        except (NativeError, OSError, ValueError, KeyError) as error:
            sys.stderr.write(
                "Native content review refused (" + type(error).__name__ + ")\n"
            )
            return 2
        sys.stdout.write(str(reviewed) + "\n")
        return 0
    if (
        args.review_report is None
        or args.stock_manifest is None
        or not args.reviewer
        or args.review_case is None
        or (args.review_case in (XENIA_CASE, XEMU_CASE) and args.judgments is None)
        or (args.review_case in (XENIA_CASE, XEMU_CASE) and args.accept_capture)
        or (args.review_case == "mrboom-mrboom" and args.judgments is not None)
    ):
        parser.error(
            "Review requires report, stock manifest, reviewer, case and its judgments"
        )
    try:
        if args.review_case in (XENIA_CASE, XEMU_CASE):
            if args.judgments is None:
                parser.error("Guest review requires independent judgments")
            review = (
                review_xenia_artifacts
                if args.review_case == XENIA_CASE
                else review_xemu_artifacts
            )
            reviewed_path = review(
                report_path=args.review_report,
                stock_manifest=args.stock_manifest,
                reviewer=args.reviewer,
                judgments=read_reproduction_record(args.judgments),
                project_root=args.project_root,
            )
        else:
            reviewed_path = review_mrboom_artifacts(
                report_path=args.review_report,
                stock_manifest=args.stock_manifest,
                reviewer=args.reviewer,
                accepted=args.accept_capture,
            )
    except (NativeError, OSError, ValueError, KeyError) as error:
        sys.stderr.write("Native review refused: " + str(error) + "\n")
        return 2
    sys.stdout.write(str(reviewed_path / "report.json") + "\n")
    return 0


def _local_identity() -> dict[str, str]:
    """Observe local identity lazily after the host module has loaded."""
    from batocera_gow.host.native_local import local_target_identity  # noqa: PLC0415 - local transport shares this module's delivered protocol.

    return local_target_identity()


def _cli_transport(ssh: SSHConfig | None) -> DeliveredTransport:
    """Choose only the configured SSH or fixed local checked helper."""
    payload = (
        files("batocera_gow.host")
        .joinpath("native_remote.py")
        .read_text(encoding="utf-8")
    )
    if ssh is not None:
        return SSHTransport(ssh, payload)
    from batocera_gow.host.native_local import LocalTransport  # noqa: PLC0415 - local transport inherits the shared protocol.

    return LocalTransport(payload)


class IntegrationArguments(argparse.Namespace):
    """Concrete argparse namespace; the parser alone supplies runtime defaults."""


class _IntegrationOptions(Protocol):
    """Parsed host command fields, separate from stock interpreter policy."""

    operation: str
    selectors: list[str]
    project_root: Path
    env_file: Path | None
    image_profile: str | None
    target: str
    mode: str
    debug: str
    from_run: list[Path]
    recovery_timeout_seconds: float | None
    require: list[str] | None
    export_summary: Path | None
    review_report: Path | None
    reviewer: str | None
    review_case: str | None
    judgments: Path | None
    accept_capture: list[str]
    authorize_native: bool
    native_authorized_target: str | None
    native_authorized_root: str | None
    runtime_root: Path | None
    build_manifest: Path | None
    stock_manifest: Path | None
    output: Path | None
    render_node: str | None
    video_caps: str | None
    ssh_target: str | None
    ssh_identity_file: str | None
    wolf_container: str | None
    api_socket: str | None
    host_root: str | None
    local_root: str | None
    profile: str | None
    uid: int | None
    gid: int | None
    infrastructure_container: list[str] | None
    reproduce_selection: Path | None
    replay_from: Path | None
    case_selection: list[str]
    image_byte_limit: int | None
    retire_obsolete_images: bool


def _argument_parser() -> argparse.ArgumentParser:
    """Declare the single canonical command interface and its existing defaults."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation",
        choices=(
            "list",
            "run",
            "prepare-image",
            "report",
            "review",
            "collect",
            "cleanup",
        ),
        help="prepare-image delivers one explicit build over SSH without running tests",
    )
    parser.add_argument("selectors", nargs="*")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--image-profile", choices=("batocera-v43.1-generic", "batocera-v44-v3")
    )
    parser.add_argument("--target", choices=("ssh", "local"), default="ssh")
    parser.add_argument(
        "--mode", choices=("packaged", "development"), default="packaged"
    )
    parser.add_argument("--debug", choices=("on", "off"), default="on")
    parser.add_argument("--image-byte-limit", type=int)
    parser.add_argument(
        "--retire-obsolete-images",
        action="store_true",
        help="allow guarded Wolf test-image retirement if a cold upload lacks space",
    )
    parser.add_argument("--from-run", type=Path, action="append", default=[])
    parser.add_argument(
        "--recovery-timeout-seconds",
        type=float,
        help="absolute recovery budget for interrupted SSH cleanup --from-run only",
    )
    parser.add_argument("--require", nargs="+")
    parser.add_argument("--export-summary", type=Path)
    parser.add_argument("--replay-from", type=Path)
    parser.add_argument("--authorize-native", action="store_true")
    parser.add_argument("--native-authorized-target")
    parser.add_argument("--native-authorized-root")
    for name in (
        "runtime-root",
        "build-manifest",
        "stock-manifest",
        "output",
        "reproduce-selection",
        "review-report",
        "judgments",
    ):
        parser.add_argument("--" + name, type=Path)
    for name in (
        "render-node",
        "video-caps",
        "ssh-target",
        "ssh-identity-file",
        "wolf-container",
        "api-socket",
        "host-root",
        "local-root",
        "profile",
        "reviewer",
        "review-case",
    ):
        parser.add_argument("--" + name)
    parser.add_argument("--uid", type=int)
    parser.add_argument("--gid", type=int)
    parser.add_argument("--infrastructure-container", action="append")
    parser.add_argument("--case-selection", action="append", default=[])
    parser.add_argument("--accept-capture", action="append", default=[])
    for name, value in Budgets().as_dict().items():
        parser.add_argument("--" + name + "-seconds", type=float, default=value)
    return parser


def _recovery_cli(args: _IntegrationOptions, parser: argparse.ArgumentParser) -> int:
    """Reconcile one explicit saved origin with fresh target and root authorization."""
    if len(args.from_run) != 1 or args.selectors:
        parser.error(
            "collect/cleanup require exactly one --from-run and accept no selectors"
        )
    from batocera_gow.host.integration_recovery import reconcile_run  # noqa: PLC0415 - explicit recovery borrows the coordinator, never test execution.

    overrides = {
        "BATOCERA_GOW_" + name: str(value)
        for name, value in (
            ("SSH_TARGET", args.ssh_target),
            ("SSH_IDENTITY_FILE", args.ssh_identity_file),
            ("HOST_ROOT", args.host_root),
        )
        if value is not None
    }
    settings = HostSettings.resolve(env_file=args.env_file, overrides=overrides)
    ssh = settings.ssh() if args.target == "ssh" else None
    root = settings.get("BATOCERA_GOW_HOST_ROOT", "/etc/wolf") or ""
    report = reconcile_run(
        args.from_run[0],
        operation=args.operation,
        transport=_cli_transport(ssh),
        parent_transport=SSHTransport(
            ssh,
            files("batocera_gow.host")
            .joinpath("parent_input_remote.py")
            .read_text(encoding="utf-8"),
        )
        if ssh is not None
        else None,
        target=ssh.target if ssh is not None else "local",
        authorized_target=args.native_authorized_target,
        host_root=root,
        authorized_root=args.native_authorized_root,
        enabled=args.authorize_native,
        output_root=args.output,
        recovery_timeout_seconds=args.recovery_timeout_seconds,
    )
    sys.stdout.write(
        json.dumps(
            {
                "operation": report["operation"],
                "status": report["status"],
                "acceptance_complete": False,
                "test_execution_resumed": False,
            }
        )
        + "\n"
    )
    return 0 if report["status"] == "completed" else 1


def _retention_summary(paths: Sequence[Path]) -> list[dict[str, object]]:
    """Show only disposition in the order of the explicit saved origins."""
    now = time.time()
    policy = RetentionPolicy()
    result: list[dict[str, object]] = []
    for path in paths:
        try:
            state = preview_retention(path.parent, policy=policy, now=now)
        except (NativeError, OSError, ValueError, TypeError):
            result.append({"eligibility": "unavailable", "retirement": None})
        else:
            retirement = state["retirement"]
            result.append(
                {
                    "eligibility": state["eligibility"],
                    "retirement": record(retirement)["status"]
                    if retirement is not None
                    else None,
                }
            )
    return result


def _report_cli(args: _IntegrationOptions, parser: argparse.ArgumentParser) -> int:
    """Compose explicit complete saved origins without granting native effects."""
    if not args.from_run or args.selectors:
        parser.error(
            "report requires explicit --from-run origins and --require selectors"
        )
    from batocera_gow.host.integration_report import (  # noqa: PLC0415 - read-only admission imports the shared coordinator.
        compose_saved_runs,
        export_public_summary,
        public_summary,
        saved_report_path,
    )

    paths = [saved_report_path(path) for path in args.from_run]
    report: dict[str, object]
    if any(path.name == "progress.json" for path in paths):
        summary: dict[str, object] = {
            "status": "incomplete",
            "acceptance_complete": False,
            "foreground_context": "nonterminal",
        }
        report = summary
    else:
        selected = args.require or tuple(
            dict.fromkeys(
                text(record(row).get("case_id"))
                for path in paths
                for row in sequence(
                    record(json.loads(read_private_artifact(path))).get("cases")
                )
            )
        )
        try:
            report = compose_saved_runs(paths, require=selected)
        except (DiagnosticEvidenceExpiredError, RetirementIncompleteError):
            report = {"status": "incomplete", "acceptance_complete": False}
        summary = public_summary(report)
    if args.export_summary is not None:
        export_public_summary(args.export_summary, report)
    else:
        summary["diagnostic_retention"] = _retention_summary(paths)
    sys.stdout.write(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return (
        0
        if summary.get("status") == "passed"
        and summary.get("acceptance_complete") is True
        else 1
    )


class NoApplicableCasesError(NativeError):
    """Every resolved case is inapplicable to the selected image."""


def _require_cli_applicability(
    *,
    selection: ImageSelection,
    definitions: tuple[CaseDefinition, ...],
) -> None:
    """Refuse recipes inapplicable to the explicit or actually selected image."""
    if not any(case.applicable(selection) for case in definitions):
        message = "No applicable integration cases for the selected image"
        raise NoApplicableCasesError(message)


def _dispatch_cli(args: _IntegrationOptions, parser: argparse.ArgumentParser) -> int:
    """Dispatch authorized operations before attempting case selection."""
    if args.operation in ("collect", "cleanup"):
        return _recovery_cli(args, parser)
    if args.operation == "report":
        return _report_cli(args, parser)
    if args.operation == "prepare-image":
        _require_prepare_image_args(args, parser)
        return _prepare_image_cli(args)
    selection = profile_selection(args.image_profile or "batocera-v43.1-generic")
    definitions = resolve_selectors(args.selectors or ("all",))
    if args.operation == "list":
        from batocera_gow.host.integration_report import saved_report_path  # noqa: PLC0415 - saved admission shares the coordinator.

        saved = (
            {
                "diagnostic_retention": _retention_summary(
                    [saved_report_path(path) for path in args.from_run]
                )
            }
            if args.from_run
            else {}
        )
        sys.stdout.write(
            json.dumps(
                {
                    "manifest_version": MANIFEST_VERSION,
                    **selection.record(),
                    "cases": [case.record(selection) for case in definitions],
                    "native_effects": False,
                    **saved,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        return 0
    if not args.selectors:
        parser.error("run requires SELECTOR...")
    if args.image_profile is not None:
        _require_cli_applicability(selection=selection, definitions=definitions)
    budgets = Budgets(
        **{
            name: number(getattr(args, name + "_seconds"))
            for name in Budgets().as_dict()
        }
    )
    return _run_cli(args, budgets)


def _require_prepare_image_args(
    args: _IntegrationOptions, parser: argparse.ArgumentParser
) -> None:
    """Require deliberate image selection and permission flags before settings."""
    if args.selectors or args.mode != "packaged" or args.image_profile is not None:
        parser.error("prepare-image selects an image only through --build-manifest")
    if args.target != "ssh":
        parser.error("prepare-image requires an SSH target")
    if args.build_manifest is None:
        parser.error("prepare-image requires an explicit --build-manifest")
    if not (
        args.authorize_native
        and args.native_authorized_target
        and args.native_authorized_root
    ):
        parser.error(
            "prepare-image requires --authorize-native, "
            "--native-authorized-target and --native-authorized-root"
        )


def main(argv: Sequence[str] | None = None) -> int:
    """List or execute canonical selectors; obsolete launch tiers are gone."""
    parser = _argument_parser()
    # argparse supplies the protocol fields only after a successful parse.
    args = cast(
        "_IntegrationOptions",
        cast("object", parser.parse_args(args=argv, namespace=IntegrationArguments())),
    )
    if args.retire_obsolete_images and args.operation != "prepare-image":
        parser.error(
            "--retire-obsolete-images belongs to prepare-image (upload-image.sh)"
        )
    if args.operation != "report" and (
        args.require is not None or args.export_summary is not None
    ):
        parser.error("--require and --export-summary belong to report")
    if args.recovery_timeout_seconds is not None:
        if args.operation != "cleanup" or args.target != "ssh":
            parser.error(
                "--recovery-timeout-seconds is only for SSH cleanup --from-run"
            )
        if not 0 < args.recovery_timeout_seconds <= MAX_RECOVERY_TIMEOUT_SECONDS:
            parser.error(
                "--recovery-timeout-seconds requires positive finite seconds "
                f"up to {MAX_RECOVERY_TIMEOUT_SECONDS}"
            )
    if args.operation == "review":
        return _review_cli(args, parser)
    try:
        return _dispatch_cli(args, parser)
    except NoApplicableCasesError as error:
        sys.stderr.write(str(error) + "\n")
        return 2
    except (NativeError, MediaError, OSError, ValueError) as error:
        message = (
            "Unknown integration selector"
            if isinstance(error, ValueError)
            and str(error).startswith("Unknown integration selector:")
            else "Native invocation failed ("
            + type(error).__name__
            + "); check operation inputs"
        )
        sys.stderr.write(message + "\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
