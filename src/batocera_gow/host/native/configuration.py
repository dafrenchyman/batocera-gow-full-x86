"""Frozen native invocation configuration and finite phase budgets."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import MappingProxyType

from batocera_gow.common.records import NativeError, number, text
from batocera_gow.host.native.delivery.archive import (
    IMAGE_BYTE_CEILING,
    image_byte_limit,
)
from batocera_gow.host.native.reports.qualification_identity import QualifiedInput
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import Catalog, emulator_case
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.integration_cases import (
    RECEIVER_CASES,
    get_case,
    resolve_selectors,
)
from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.selection import ImageSelection

EMULATOR_CONTROLS = (
    "none",
    "withhold-readiness",
    "withhold-chord",
    "wrong-window",
    "pre-chord-death",
    "launcher-error",
    "early-native-exit",
)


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


def request_fields(
    c: NativeConfig,
    action: str,
    wolf_id: str | None,
    preflight: Mapping[str, object],
) -> dict[str, object]:
    """Assemble declared request fields without reading host settings or state."""
    return {
        "action": action,
        "wolf_container": wolf_id or c.wolf_container,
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
        "root_pin": preflight.get("root_pin"),
        "execution_mode": c.execution_mode,
        "development_snapshot": c.development_snapshot,
        "development_mounts": list(c.development_mounts),
    }
