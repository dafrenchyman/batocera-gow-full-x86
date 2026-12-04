"""Opt-in native frontend, receiver and selected stock-emulator verification.

Host tests inject transport and clock at the lifecycle boundary. Actual native
runs deliver native_remote.py unchanged to sudo Python over stdin, without an
installed helper or saved private request.
"""

import argparse
import base64
import binascii
import json
import os
import re
import shlex
import signal
import stat
import struct
import subprocess
import sys
import time
import uuid
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from importlib.resources import files
from pathlib import Path
from typing import Protocol

from batocera_gow.host.common import docker_command
from batocera_gow.host.media_qualification import (
    CaseIdentity,
    NativeObservations,
    Qualification,
    evaluate_qualification,
    load_cases,
)
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages
from batocera_gow.host.native_matrix import (
    CONTEXT_FIELDS,
    MRBOOM_CAPTURES,
    NO_MEDIA,
    RECEIVER_CASES,
    VISUAL_CASES,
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
    TRANSPORT_STDERR_FILES,
    InspectionError,
    NativeError,
    number,
    operation_failure,
    record,
    sequence,
    startup_observation,
    text,
)
from batocera_gow.host.native_transport import validate_native_transport
from batocera_gow.host.output_retention import evidence_directory
from batocera_gow.host.qualification_checks import (
    ParentInputChecks,
    SystemProcesses,
    retained_parent_input,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA, PRESERVATION_SCHEMA
from batocera_gow.runtime.diagnostics.xenia import observed_input
from batocera_gow.runtime.media_catalog import (
    DUCKSTATION_PACKAGE_SOURCE,
    EMULATOR_CASES,
    XEMU_HDD_USE,
    XEMU_PACKAGE_SOURCE,
    Catalog,
    EmulatorCase,
    emulator_case,
    emulator_cases,
    emulator_tier,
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
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection, profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from batocera_gow.runtime.xenia_install import selected_canary_command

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


class SSHTransport:
    """Deliver the standalone helper verbatim, keeping requests only in memory."""

    def __init__(self, config: SSHConfig, payload: str) -> None:
        """Borrow validated SSH settings and the checked standalone helper source."""
        self.config: SSHConfig
        self.payload: str
        self.config, self.payload = config, payload

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Bound the SSH child and discard arbitrary remote output on failure."""
        command = "sudo -n python3 -I -B -c " + shlex.quote(self.payload)
        try:
            result = subprocess.run(  # noqa: S603 - validated SSH argv; only the maintained helper is quoted into the remote command.
                [*self.config.argv(), command],
                input=json.dumps(value),
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            msg = "SSH unavailable or deadline expired"
            raise NativeError(msg) from error
        try:
            response = record(json.loads(result.stdout))
        except (ValueError, NativeError) as error:
            msg = "Missing or malformed delivered-helper response"
            raise NativeError(msg) from error
        if result.returncode or response.get("ok") is not True:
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
                raise NativeError("Remote operation failed closed: " + description)
            msg = "Remote operation failed closed"
            raise NativeError(msg)
        return record(response.get("result"))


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
        }


@dataclass(frozen=True)
class NativeConfig:
    """Only settings required for owned native frontend/receiver execution."""

    image: str
    source: str
    stock_sha256: str
    roots: ContentRoots | None
    inventory: dict[str, object]
    render_node: str
    video_caps: str
    infrastructure: tuple[str, ...] = ()
    host_root: str = "/etc/wolf"
    local_root: str = "/etc/wolf"
    wolf_container: str = "wolf"
    api_socket: str = "/var/run/wolf/wolf.sock"
    profile: str = "user"
    uid: int = 1000
    gid: int = 1000
    tier: str = "frontend-receivers"
    budgets: Budgets = Budgets()
    selection: dict[str, object] | None = None
    negative_control: str = "none"
    case_selections: dict[str, dict[str, object]] = field(default_factory=dict)
    qualified_inputs: dict[str, QualifiedInput] = field(default_factory=dict)
    expanded_selection: tuple[str, ...] = ()
    project_root: Path = field(kw_only=True)
    image_selection: ImageSelection = field(kw_only=True)
    build_id: str = field(kw_only=True)
    catalog: Catalog = field(kw_only=True)
    receiver_case: str | None = None
    requested_mode: ProducerMode = field(
        default_factory=lambda: ProducerMode(width=1280, height=720, refresh=60)
    )
    frontend_scope: str = field(default="full", kw_only=True)
    mrboom_display: str = field(default="", kw_only=True)
    windows_sdl_probe: Path | None = field(default=None, kw_only=True)
    retained_review: bool = field(default=False, kw_only=True)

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
        for value in (
            self.host_root,
            self.local_root,
            self.api_socket,
            self.render_node,
        ):
            path = Path(value)
            text(value)
            if not path.is_absolute() or str(path) != value or ".." in path.parts:
                msg = "Native paths must be canonical absolute literals"
                raise NativeError(msg)
        if (
            self.uid <= 0
            or self.gid <= 0
            or self.tier
            not in (
                "frontend-receivers",
                "frontend-smoke",
                "receiver-smoke",
                "regression",
                "expanded",
                *(case.tier for case in EMULATOR_CASES),
            )
        ):
            msg = "Non-root identity and explicit native tier required"
            raise NativeError(msg)

    def _validate_matrix_selection(self) -> None:
        """Require complete matrix inventory and identical DuckStation replay inputs."""
        for name, selection in self.case_selections.items():
            declaration = emulator_case(name)
            if self.tier not in ("regression", "expanded") or (
                selection.get("schema") != 1
                or selection.get("system") != declaration.system
            ):
                msg = "Per-case reproduction does not match matrix tier"
                raise NativeError(msg)
        required_cases = (
            emulator_cases(self.image_selection)
            if self.tier == "regression"
            else tuple(emulator_case(name) for name in self.qualified_inputs)
            if self.tier == "expanded"
            else ()
        )
        if any(
            path not in self.inventory
            for declaration in required_cases
            for path in declaration.inventory_paths(self.image_selection)
        ):
            msg = "Selected stock backend inventory is incomplete"
            raise NativeError(msg)
        if self.tier != "expanded" and (
            self.qualified_inputs or self.expanded_selection
        ):
            msg = "Qualification selection requires expanded tier"
            raise NativeError(msg)
        gl = self.case_selections.get("psx-duckstation")
        vk = self.case_selections.get("psx-duckstation-vulkan")
        if gl is not None and vk is not None and gl != vk:
            msg = "Full DuckStation variants require the same selected media"
            raise NativeError(msg)

    def _validate_selection(self) -> None:
        """Bind replay and qualified cases to their stock declarations and tier."""
        if self.mrboom_display not in ("wayland", "x11"):
            msg = "MrBoom display route must be wayland or x11"
            raise NativeError(msg)
        if (
            self.image_selection.display_backend == "xwayland-openbox"
            and self.mrboom_display != "x11"
        ):
            msg = "Legacy MrBoom requires the selected X11 display route"
            raise NativeError(msg)
        if self.negative_control not in EMULATOR_CONTROLS or (
            emulator_tier(self.tier) is None
            and (self.selection is not None or self.negative_control != "none")
        ):
            msg = "Emulator inputs/controls require explicit emulator smoke"
            raise NativeError(msg)
        selected_case = emulator_tier(self.tier)
        if (
            self.roots is None
            and self.image_selection.display_backend != "stock-labwc"
            and not self.retained_review
            and (selected_case is None or selected_case.system != "mrboom")
        ):
            msg = "External media roots are required outside shipped MrBoom smoke"
            raise NativeError(msg)
        if selected_case is not None and selected_case not in emulator_cases(
            self.image_selection
        ):
            msg = "Selected emulator case is unavailable for this image profile"
            raise NativeError(msg)
        if selected_case is not None:
            stock_declaration = self.catalog.system(selected_case.system)
            if (
                selected_case.backend,
                selected_case.core,
            ) not in stock_declaration.backends:
                msg = "Implemented case differs from stock declaration"
                raise NativeError(msg)
            if self.selection is not None and (
                self.selection.get("schema") != 1
                or self.selection.get("system") != selected_case.system
            ):
                msg = "Reproduction system does not match selected case"
                raise NativeError(msg)
            if any(
                path not in self.inventory
                for path in selected_case.inventory_paths(self.image_selection)
            ):
                msg = "Selected stock backend inventory is incomplete"
                raise NativeError(msg)
        self._validate_matrix_selection()

    def _validate_boundary(self) -> None:
        """Validate explicit packaged paths and infrastructure identities."""
        if any(
            not re.fullmatch(r"[a-f0-9]{64}", value) for value in self.infrastructure
        ):
            msg = "Infrastructure exemptions require exact immutable Docker IDs"
            raise NativeError(msg)
        text(self.video_caps)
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
        if self.wolf_container.startswith("-"):
            msg = "Wolf container must be an identity, not an option"
            raise NativeError(msg)
        text(self.wolf_container)
        if self.receiver_case is not None and (
            self.receiver_case not in RECEIVER_CASES or self.tier != "receiver-smoke"
        ):
            msg = "A receiver selector requires its explicit receiver tier"
            raise NativeError(msg)

    def __post_init__(self) -> None:
        """Reject invalid frozen native configuration before transport effects."""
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
        self._validate_selection()
        self._validate_boundary()


@dataclass(frozen=True)
class _RetainedEvidence:
    """Read-only coordinator dependencies for revalidating a historical probe."""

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
            probe.get("status") != "failed"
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


class Coordinator:
    """Own finite frontend/receiver transitions and independent bounded cleanup."""

    def __init__(
        self,
        config: NativeConfig,
        transport: Transport,
        clock: Clock,
        artifacts: Artifacts | _RetainedEvidence,
        run_id: str,
    ) -> None:
        """Borrow lifecycle boundaries and own this run's observations."""
        self.config: NativeConfig
        self.transport: Transport
        self.clock: Clock
        self.artifacts: Artifacts | _RetainedEvidence
        self.run_id: str
        self.config, self.transport, self.clock, self.artifacts, self.run_id = (
            config,
            transport,
            clock,
            artifacts,
            run_id,
        )
        self.wolf_id: str | None = None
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

    def selection_for(self, name: str) -> dict[str, object] | None:
        """Resolve exactly one case's replay input, never reroll a failed selection."""
        qualified = self.config.qualified_inputs.get(name)
        counterpart = {
            "psx-duckstation": "psx-duckstation-vulkan",
            "psx-duckstation-vulkan": "psx-duckstation",
        }.get(name, "")
        return (
            qualified.selection
            if qualified is not None
            else self.replay_selections.get(
                name, self.replay_selections.get(counterpart, self.config.selection)
            )
        )

    def _qualified_case_row(
        self, path: Path, identity: CaseIdentity
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Verify immutable historical success and the exact selected row."""
        report_bytes = read_private_artifact(path.parent / "report.json")
        report = record(json.loads(report_bytes))
        if (
            report.get("status") != "passed"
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
            if record(row).get("name") == identity.case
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
            data = read_private_artifact(path.parent / name)
            if name.endswith(".png"):
                png_identity(data)
            verified[name] = name
            if name == probe_name:
                probe = record(json.loads(data))
        if probe is None or sanitize(probe) != summary:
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
        row, summary = self._qualified_case_row(path, identity)
        probe, verified = self._qualified_probe(path, identity, row, summary)
        if identity.case == XENIA_CASE or (
            identity.case == XEMU_CASE
            and self.config.image_selection.display_backend == "stock-labwc"
        ):
            _consume_review(
                report_path=path.parent / "original-report.json",
                reviewed_path=path.parent / "report.json",
                stock_inventory=self.config.inventory,
                project_root=self.config.project_root,
            )
        historical = self.make_case(identity.case)
        historical.report, historical.captures = probe, verified
        historical.evidence_directory = path.parent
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
                        path.parent / (identity.case + "-stock-game-stop-receipt.json")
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
            path.parent / (identity.case + "-selection.json")
        )
        if (
            selection.get("identity") != identity.media
            or selection.get("system") != identity.system
        ):
            msg = "Qualified replay identity differs"
            raise NativeError(msg)
        return QualifiedInput(identity, selection, probe, str(path))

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
            "host_root": c.host_root,
            "local_root": c.local_root,
            "uid": c.uid,
            "gid": c.gid,
            "profile": c.profile,
            "root_pin": self.preflight.get("root_pin"),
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
            )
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

    def call(
        self,
        action: str,
        deadline: float,
        case: NativeCase | None = None,
        **values: object,
    ) -> dict[str, object]:
        """Enforce deadline boundaries before and after every external call."""
        started = self.clock.now()
        remaining = deadline - started
        if remaining <= 0:
            raise NativeError("Deadline expired before " + action)
        duration = min(
            remaining,
            self.config.budgets.create
            if action == "create"
            else self.config.budgets.call,
        )
        request = self.base(action, case)
        request.update(values, timeout=max(0.001, duration - min(0.5, duration / 10)))
        try:
            result = self.transport.request(request, duration)
            if self.clock.now() >= min(deadline, started + duration):
                raise NativeError("Deadline expired during " + action)
            return result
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
        pulse_counts = [health.get(key) for key in ("pulse_sinks", "pulse_sources")]
        if (
            health.get("wolf_id") != self.wolf_id
            or not isinstance(health.get("wolf_started"), str)
            or not health["wolf_started"]
            or health.get("wolf_running") is not True
            or health.get("pulse_socket") is not True
            or any(type(count) is not int or count <= 0 for count in pulse_counts)
            or (
                self.service_health
                and any(
                    health.get(key) != self.service_health.get(key)
                    for key in ("wolf_id", "wolf_started")
                )
            )
        ):
            msg = "Native Wolf/Pulse health or service identity failed"
            raise NativeError(msg)
        self.service_health = {
            key: health[key]
            for key in (
                "wolf_id",
                "wolf_started",
                "wolf_running",
                "pulse_socket",
                "pulse_sinks",
                "pulse_sources",
            )
        }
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
        return {"lobbies": owned_lobbies, "containers": owned_containers}

    def _validate_case_requirements(self, name: str) -> None:
        """Refuse unavailable selected-case dependencies before creating identities."""
        if name not in ("frontend", "receivers"):
            emulator_case(name)
        if name == XENIA_CASE and self.config.windows_sdl_probe is None:
            msg = (
                "Selected Xenia case requires an explicitly supplied "
                "Windows SDL observer"
            )
            raise NativeError(msg)
        if self.config.roots is None and name not in (
            "frontend",
            "receivers",
            "mrboom-mrboom",
        ):
            msg = "External media roots are required for the selected emulator"
            raise NativeError(msg)

    def make_case(self, name: str) -> NativeCase:
        """Use independent homes and collision-resistant capability identities."""
        self._validate_case_requirements(name)
        c = self.config
        case_id = self.run_id + "-" + name
        token = uuid.uuid4().hex + uuid.uuid4().hex
        env = [
            "LANG=en_US.UTF-8",
            "LC_ALL=en_US.UTF-8",
            "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
            "GOW_NATIVE_LEASE=/home/retro/.native-control/lease",
            "GOW_NATIVE_FRONTEND_TIMEOUT=" + str(c.budgets.scenario),
        ]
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
        if name == "receivers":
            options["Cmd"] = [
                "/usr/bin/python3",
                "/opt/gow-full-x86/transport_probe.py",
            ]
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
            options["Cmd"] = [
                "/usr/bin/python3",
                "/opt/gow-full-x86/emulator_probe.py",
            ]
            env.append("GOW_EMULATOR_NEGATIVE_CONTROL=" + c.negative_control)
            env.append("GOW_EMULATOR_CASE=" + name)
            if name == "mrboom-mrboom":
                env.append("GOW_MRBOOM_DISPLAY=" + c.mrboom_display)
            if self.selection_for(name) is not None:
                env.append("GOW_EMULATOR_REPRODUCE=1")
        runner: dict[str, object] = {
            "type": "docker",
            "name": "GowNative" + self.run_id,
            "image": c.image,
            "mounts": (
                c.roots.wolf_mounts()
                if c.roots is not None and name != "mrboom-mrboom"
                else []
            ),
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
            name,
            case_id,
            token,
            payload,
            runner,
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
        expected_command = (
            ["/opt/gow-full-x86/frontend.sh"]
            if case.name == "frontend"
            else [
                "/usr/bin/python3",
                "/opt/gow-full-x86/"
                + (
                    "emulator_probe.py"
                    if any(item.identifier == case.name for item in EMULATOR_CASES)
                    else "transport_probe.py"
                ),
            ]
        )
        if (
            config.get("Entrypoint") != ENTRYPOINT
            or config.get("Cmd") != expected_command
            or container.get("Image") != self.config.image
            or state.get("Running") is not True
        ):
            msg = "Effective image/command/supervisor mismatch"
            raise NativeError(msg)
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

    def _retained_json_bytes(
        self, case: NativeCase, name: str, report_name: str, data: bytes
    ) -> bytes:
        """Update raw report state before sanitizing selected JSON for retention."""
        value = record(json.loads(data))
        if name == report_name:
            case.report = value
        if name == "native-transport-consumers.json":
            case.transport_consumers = value
        # Selected paths belong only in ticket01's private record.
        if name == "selection.json":
            return data
        retained = (
            selected_probe_evidence(value)
            if name == "emulator-probe.json"
            else sanitize(value)
        )
        return json.dumps(retained, indent=2, sort_keys=True).encode() + b"\n"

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
        if name == "native-transport-consumers.json":
            raw_key = case.name + "-native-transport-consumers-raw.json"
            if raw_key not in case.captures:
                self.artifacts.put(raw_key, data)
                case.captures[raw_key] = raw_key
        if name.endswith(".json"):
            data = self._retained_json_bytes(case, name, report_name, data)
        elif name.endswith(".png"):
            self._validate_capture_geometry(data)
        elif name.endswith(".log") and name not in TRANSPORT_STDERR_FILES:
            data = str(sanitize(data.decode("utf-8"))).encode()
        if key not in case.captures:
            self.artifacts.put(key, data)
            case.captures[key] = key

    def collect(  # noqa: C901, PLR0912 - retain partial evidence while independently checking each required artifact.
        self, case: NativeCase, deadline: float, *, diagnose_missing: bool = False
    ) -> bool:
        """Transfer sanitized diagnostics and complete selected proof before removal."""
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
                *(() if case.name == XENIA_CASE else EMULATOR_BOUNDARY_FILES),
            ]
            if any(item.identifier == case.name for item in EMULATOR_CASES)
            else [*[name + ".png" for name in RECEIVER_CASES], "receiver-failure.png"]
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
        selected = ["startup.json", "selected.log", report_name, *captures]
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
                # Keep arbitrary JSON/decoder payloads out of the public report.
                failures.append(
                    str(error)
                    if isinstance(error, NativeError)
                    else "Malformed or unavailable selected evidence: " + name
                )
        failures.extend(self._retain_keyboard_observation(case, response))
        failures.extend(self._retain_transport_observation(case, response))
        if response.get("stock_game_stop_receipt_failure") is True or (
            case.name
            in (
                "mrboom-mrboom",
                "psx-duckstation",
                "psx-duckstation-vulkan",
                "xbox360-xenia-canary",
                "xbox-xemu",
            )
            and self.config.image_selection.display_backend == "stock-labwc"
            and "emulator-probe.json" in files
            and "stock_game_stop_receipt" not in response
        ):
            failures.append("Independent stock gameStop receipt unavailable")
        if "stock_game_stop_receipt" in response:
            if case.name not in (
                "mrboom-mrboom",
                "psx-duckstation",
                "psx-duckstation-vulkan",
                "xbox360-xenia-canary",
                "xbox-xemu",
            ):
                msg = "Unexpected stock gameStop receipt for another case"
                raise NativeError(msg)
            receipt = record(response["stock_game_stop_receipt"])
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
        if failures:
            raise NativeError("; ".join(failures))
        return "startup.json" in files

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
                data = (
                    json.dumps(sanitize(observed), sort_keys=True, indent=2).encode()
                    + b"\n"
                )
                self.artifacts.put(key, data)
                case.captures[key] = key
        if "keyboard_inspection_failure" in response:
            failures.append("Native keyboard independent root inspection refused")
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
            "config": "/userdata/system/configs/xemu/xemu.toml",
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
        if (
            observer.get("schema") != 1
            or observer.get("truncated") is not False
            or observer.get("bytes") != len(payload)
            or len(payload) > 1024 * 1024
            or type(code) is not int
            or any(
                state.get(key) is not False
                for key in ("overflow", "read_failed", "cancelled", "truncated")
            )
            or state.get("eof") is not True
            or state.get("available") is not True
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

    def validate_report(self, case: NativeCase) -> None:  # noqa: C901 - validate each selected probe family without accepting partial proof.
        """Require all independent assertions and their matching real captures."""
        report = case.report
        selected_case = next(
            (item for item in EMULATOR_CASES if item.identifier == case.name), None
        )
        if (
            selected_case is not None
            and report is not None
            and (
                report.get("case") != selected_case.identifier
                or report.get("system") != selected_case.system
                or report.get("backend") != selected_case.backend
                or report.get("core") != selected_case.core
                or report.get("assertions") != "stock-native-observed-exit-v3"
                or report.get("negative_control") != "none"
                or report.get("image_selection") != self.config.image_selection.record()
            )
        ):
            msg = "Emulator report differs from selected stock case"
            raise NativeError(msg)
        if case.name + "-selected.log" not in case.captures:
            msg = "Required selected diagnostic log missing"
            raise NativeError(msg)
        if (
            selected_case is not None
            and report is not None
            and report.get("status") == "skipped-no-media"
        ):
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
            ):
                msg = "Media absence must retain untested consumption and integrity"
                raise NativeError(msg)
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
        self._validate_captures(case, expected)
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

    def _seed_xenia_observer(self, case: NativeCase, deadline: float) -> None:
        """Stage bounded selected Windows diagnostics before opening the gate."""
        if case.name == "xbox360-xenia-canary":
            observer = self.config.windows_sdl_probe
            if observer is None:
                msg = "Selected Xenia Windows observer missing"
                raise NativeError(msg)
            with observer.open("rb") as stream:
                data = stream.read(4 * 1024 * 1024 + 1)
            if len(data) > 4 * 1024 * 1024 or not data.startswith(b"MZ"):
                msg = "Invalid bounded Windows SDL observer executable"
                raise NativeError(msg)
            with observer.with_name("xenia-first-use.exe").open("rb") as stream:
                first_use = stream.read(1024 * 1024 + 1)
            if len(first_use) > 1024 * 1024 or not first_use.startswith(b"MZ"):
                msg = "Invalid bounded companion Xenia first-use executable"
                raise NativeError(msg)
            seeded = self.call(
                "seed_windows_observer",
                deadline,
                case,
                executable=base64.b64encode(data).decode("ascii"),
                first_use=base64.b64encode(first_use).decode("ascii"),
            )
            if seeded.get("seeded") is not True:
                msg = "Windows SDL observer was not staged"
                raise NativeError(msg)

    def _ready_case(self, case: NativeCase) -> None:
        """Observe startup and recheck exact inputs before opening the gate."""
        b = self.config.budgets
        self.phase = case.name + ":startup"
        deadline = self.clock.now() + b.startup
        while True:
            self.discover(deadline, case)
            if case.container_id is not None and self.collect(case, deadline):
                self.inspect(case, deadline)
                break
            self.pause(deadline)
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
        self._seed_xenia_observer(case, deadline)
        selection = self.selection_for(case.name)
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
        self.validate_report(case)
        return True

    def _observe_case(self, case: NativeCase) -> None:
        """Lease only owned native execution until all assertions are observed."""
        b = self.config.budgets
        self.phase = case.name + ":scenario"
        deadline = self.clock.now() + b.scenario
        while True:
            self.discover(deadline, case)
            self.collect(case, deadline)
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
                self.validate_report(case)
                break
            renewal = self.call(
                "lease",
                deadline,
                case,
                lease_seconds=min(b.lease, deadline - self.clock.now()),
            )
            if self._completed_lease(case=case, deadline=deadline, renewal=renewal):
                break
            if renewal.get("confirmed") is not True:
                msg = "Native input lease was not confirmed"
                raise NativeError(msg)
            case.gate_open = True
            self.pause(deadline)

    def run_case(self, case: NativeCase) -> None:
        """Allocate, create once, inspect, lease, observe and always clean up."""
        b = self.config.budgets
        allocation_attempted = False
        try:
            self.phase = case.name + ":preflight"
            self.discover(self.clock.now() + b.call, None)
            allocation_attempted = True
            case.pin = record(
                self.call("allocate", self.clock.now() + b.call, case).get("pin")
            )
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
            if isinstance(error, InterruptedError) or (
                self.phase.endswith((":startup", ":scenario"))
                and "discover" in str(error).lower()
            ):
                self.interrupted = str(error)
                case.interruption = str(error)
        finally:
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
        try:
            while True:
                self.collect(case, evidence_deadline, diagnose_missing=True)
                if case.report is not None:
                    break
                self.pause(evidence_deadline)
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            case.errors.append("Evidence collection: " + str(error))

    @staticmethod
    def _resolved_startup(case: NativeCase) -> bool:
        """Require observed startup before accepting create cancellation."""
        if not case.startup_resolved:
            msg = "Unresolved dispatched startup has no qualified cancellation barrier"
            raise NativeError(msg)
        return case.startup_resolved

    def _confirm_absence(
        self,
        case: NativeCase,
        failures: list[str],
        remove_stopped: Callable[[], object],
    ) -> bool:
        """Prove independent absence before authorizing disposable state removal."""
        absent = not case.create_dispatched
        deadline = self.clock.now() + self.config.budgets.cleanup
        removal_attempted = False
        try:
            while not absent:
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
                    absent = self._resolved_startup(case)
                    break
                self.pause(deadline)
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Absence confirmation: " + str(error))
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
        attempts: list[object] = []
        failures: list[str] = []

        # Each independent action gets its own finite call budget. Absence has a
        # separate phase budget and never inherits an expired scenario deadline.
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

    def _execute_cases(self, names: list[str]) -> None:
        """Run serial cases until drift, interruption or cleanup barriers."""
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
        if not _check_cli_parent_input(
            self,
            self.parent_input_environment,
            self.transport.config if isinstance(self.transport, SSHTransport) else None,
        ):
            message = "Exact normal parent-input regression incomplete"
            raise NativeError(message)
        for name in names:
            case = self.make_case(name)
            self.cases.append(case)
            self.run_case(case)
            if (
                name == "psx-duckstation"
                and self.selection_for("psx-duckstation-vulkan") is None
                and name + "-selection.json" in case.captures
            ):
                self.replay_selections["psx-duckstation-vulkan"] = (
                    read_reproduction_record(
                        self.artifacts.path / (name + "-selection.json")
                    )
                )
            if self.interrupted is not None or case.cleanup.get("status") != "passed":
                break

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
            case = next((c for c in self.cases if c.name == name), None)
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
                        "report": sanitize(case.report),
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
                rows[-1]["ownership"] = {
                    "case_id": case.case_id,
                    "state_identity": case.pin,
                    "create_dispatched": case.create_dispatched,
                    "startup_resolved": case.startup_resolved,
                    "lobby_id": case.lobby_id,
                    "container_id": case.container_id,
                }
        return rows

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
            "tier": self.config.tier,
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
        if self.config.tier == "regression":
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
        if self.config.tier in ("regression", "expanded"):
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
        report["requested_expanded_cases"] = list(self.config.expanded_selection)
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
        if (
            report["status"] == "passed"
            and report["evidence_complete"]
            and report["cleanup_complete"]
        ):
            for case in self.cases:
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
            if self.config.tier in ("regression", "expanded"):
                report["coverage"] = advertised_coverage(
                    tuple(qualifications),
                    tuple(
                        name for name in names if name not in ("frontend", "receivers")
                    ),
                    project_root=self.config.project_root,
                    selection=self.config.image_selection,
                )
            report_bytes = (
                json.dumps(sanitize(report), indent=2, sort_keys=True).encode() + b"\n"
            )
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
            if self.config.tier in ("regression", "expanded"):
                report["coverage"] = advertised_coverage(
                    (),
                    tuple(
                        name for name in names if name not in ("frontend", "receivers")
                    ),
                    project_root=self.config.project_root,
                    selection=self.config.image_selection,
                )

    def run(self) -> dict[str, object]:
        """Produce separate behavior, evidence and cleanup outcomes on every path."""
        if self.config.retained_review:
            msg = "Retained review configuration cannot authorize native execution"
            raise NativeError(msg)
        selected_case = emulator_tier(self.config.tier)
        names = (
            [
                "frontend",
                "receivers",
                *(
                    case.identifier
                    for case in emulator_cases(self.config.image_selection)
                ),
            ]
            if self.config.tier == "regression"
            else ["frontend", "receivers", *self.config.qualified_inputs]
            if self.config.tier == "expanded"
            else ["frontend", "receivers"]
            if self.config.tier == "frontend-receivers"
            else [selected_case.identifier]
            if selected_case is not None
            else ["frontend" if self.config.tier == "frontend-smoke" else "receivers"]
        )
        errors: list[str] = []
        try:
            self._execute_cases(names)
        except (
            NativeError,
            MediaError,
            OSError,
            ValueError,
            InterruptedError,
        ) as error:
            errors.append(str(error))
        report = self._assemble_report(names, errors, selected_case)
        self._publish_report(report, names)
        return report


def _review_blobs(report_path: Path, report: dict[str, object]) -> dict[str, bytes]:
    """Read every declared owner-only artifact, with bounded PNG validation."""
    if (
        report.get("tier") == "regression"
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
    for value in sequence(report.get("cases")):
        for name in record(record(value).get("captures", {})):
            if re.fullmatch(r"[a-z0-9_-]+\.(json|png|log)", name) is None:
                msg = "Unsafe reviewed artifact name"
                raise NativeError(msg)
            data = read_private_artifact(report_path.parent / name)
            if name.endswith(".png"):
                png_identity(data)
            blobs[name] = data
    return blobs


def _prepare_guest_review(  # noqa: PLR0913 - retained evidence, stock authority and independent review inputs stay explicit.
    report_path: Path,
    stock_inventory: dict[str, object],
    *,
    reviewer: str,
    name: str,
    judgments: dict[str, object],
    project_root: Path,
) -> tuple[dict[str, object], dict[str, bytes], Qualification, NativeObservations]:
    """Replay the maintained native reducer before accepting independent review."""
    report = record(json.loads(read_private_artifact(report_path)))
    blobs = _review_blobs(report_path, report)
    rows = [
        record(value)
        for value in sequence(report.get("cases"))
        if record(value).get("name") == name
    ]
    if report.get("schema") != 1 or len(rows) != 1:
        msg = "Guest review requires exactly one selected native case"
        raise NativeError(msg)
    row = rows[0]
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
    probe = record(json.loads(blobs[name + "-emulator-probe.json"]))
    if sanitize(probe) != row.get("report"):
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
        tier=emulator_case(name).tier,
        project_root=project_root,
        image_selection=selection,
        build_id=text(report.get("build_id")),
        retained_review=True,
        catalog=load_catalog(
            project_root
            / "tests/assets/media"
            / StockContract(selection).catalog_asset,
            selection=selection,
        ),
        requested_mode=ProducerMode(width=width, height=height, refresh=refresh),
    )
    retained = _RetainedEvidence(report_path.parent)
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
        evidence_directory=report_path.parent,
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
) -> tuple[dict[str, object], dict[str, bytes]]:
    """Read independent captures and validate machine gates before visual review."""
    original = read_private_artifact(report_path)
    report = record(json.loads(original))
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
    artifacts = Artifacts(report_path.parent, uuid.uuid4().hex)
    try:
        for artifact_name, data in blobs.items():
            artifacts.put(artifact_name, data)
        artifacts.put("original-report.json", read_private_artifact(report_path))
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
        return artifacts.path
    finally:
        artifacts.close()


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
    return _consume_review(
        report_path=report_path,
        reviewed_path=reviewed_path,
        stock_inventory=_review_stock_inventory(stock_manifest),
        project_root=project_root,
    )


def _consume_review(
    *,
    report_path: Path,
    reviewed_path: Path,
    stock_inventory: dict[str, object],
    project_root: Path | None,
) -> dict[str, object]:
    """Recompute case review, exact input qualification and bytewise retention."""
    reviewed = record(json.loads(read_private_artifact(reviewed_path)))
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
        )
    elif name == "mrboom-mrboom":
        expected, blobs = _prepare_mrboom_review(
            report_path=report_path,
            stock_inventory=stock_inventory,
            reviewer=text(visual.get("reviewer")),
            accepted=tuple(record(visual.get("judgments"))),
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
            read_private_artifact(reviewed_path.parent / name) != data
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
    tier: str = "nes-smoke",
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
    selected_case = emulator_tier(tier)
    cases = (
        emulator_cases(selection)
        if tier == "regression"
        else ((selected_case,) if selected_case is not None else ())
    )
    required = {
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        contract.launcher,
        contract.launcher_source,
        "/usr/bin/udevadm",
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        *contract.input_sources,
        *(path for case in cases for path in case.inventory_paths(selection)),
    }
    prefixes = tuple(
        contract.package_root + "/" + package + "/"
        for package in (
            ("configgen", "evmapy")
            if contract.legacy
            else (
                "batocera_launch",
                "batocera_launch_libretro",
                "batocera_common",
                "evmapy",
                "hotkeygen",
            )
        )
    )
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


def _resolve_cli_settings(
    args: argparse.Namespace,
) -> tuple[SSHConfig, ContentRoots | None, HostSettings]:
    """Resolve one frozen settings snapshot and exact native effect authorization."""
    supplied = {
        "SSH_TARGET": args.ssh_target,
        "SSH_IDENTITY_FILE": args.ssh_identity_file,
        "BUILD_MANIFEST": args.build_manifest,
        "STOCK_MANIFEST": args.stock_manifest,
        "RUNTIME_ROOT": args.runtime_root,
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
    settings = HostSettings.resolve(env_file=args.env_file, overrides=overrides)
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
        settings.get("BATOCERA_GOW_OUTPUT") or args.project_root / "output/integration"
    )
    ssh = settings.ssh()
    roots = (
        None
        if args.tier == "mrboom-smoke"
        else ContentRoots.from_environment(settings.values)
    )
    if (
        ssh.target != args.native_authorized_target
        or args.host_root != args.native_authorized_root
    ):
        msg = "Explicit exact target/resource authorization is required"
        raise NativeError(msg)
    if os.environ.get("PYTEST_XDIST_WORKER"):
        msg = "Native execution refuses parallel pytest workers"
        raise NativeError(msg)
    if (
        args.build_manifest is None
        or args.stock_manifest is None
        or args.render_node is None
        or args.video_caps is None
    ):
        msg = "Build/stock manifests and installed render-node/video-caps are required"
        raise NativeError(msg)
    return ssh, roots, settings


def _cli_configuration(
    args: argparse.Namespace,
    budgets: Budgets,
    roots: ContentRoots | None,
    settings: HostSettings,
) -> tuple[NativeConfig, BuildSnapshot, dict[str, dict[str, object]]]:
    """Bind explicit CLI inputs to the successful immutable local build snapshot."""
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
        args.build_manifest, args.stock_manifest, args.tier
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
    selection = (
        read_reproduction_record(args.reproduce_selection)
        if args.reproduce_selection is not None
        else None
    )
    case_selections: dict[str, dict[str, object]] = {}
    for argument in args.case_selection:
        name, separator, filename = argument.partition("=")
        emulator_case(name)
        if not separator or not filename or name in case_selections:
            msg = "Per-case reproduction must be a unique CASE=RECORD"
            raise NativeError(msg)
        case_selections[name] = read_reproduction_record(Path(filename))
    config = NativeConfig(
        image,
        source,
        stock,
        roots,
        inventory,
        args.render_node,
        args.video_caps,
        tuple(args.infrastructure_container),
        args.host_root,
        args.local_root,
        args.wolf_container,
        args.api_socket,
        args.profile,
        args.uid,
        args.gid,
        args.tier,
        budgets,
        selection,
        args.negative_control,
        case_selections,
        expanded_selection=tuple(args.case),
        frontend_scope=args.frontend_scope,
        mrboom_display=args.mrboom_display,
        windows_sdl_probe=Path(value)
        if (value := settings.get("BATOCERA_GOW_WINDOWS_SDL_PROBE"))
        else None,
        project_root=args.project_root,
        image_selection=image_selection,
        build_id=text(build_record.get("build_id")),
        catalog=load_catalog(
            args.project_root
            / "tests/assets/media"
            / StockContract(image_selection).catalog_asset,
            selection=image_selection,
        ),
    )
    return config, snapshot, case_selections


def _apply_cli_qualifications(
    coordinator: Coordinator,
    args: argparse.Namespace,
    case_selections: dict[str, dict[str, object]],
) -> None:
    """Revalidate exact private proof before allowing any expanded native replay."""
    qualified_inputs: dict[str, QualifiedInput] = {}
    for path in args.qualification:
        qualified = coordinator.load_qualification(path)
        name = qualified.identity.case
        if name in qualified_inputs:
            msg = "Duplicate expanded qualification"
            raise NativeError(msg)
        if not args.case or name in args.case:
            qualified_inputs[name] = qualified
    for name, qualified in qualified_inputs.items():
        if name in case_selections and case_selections[name] != qualified.selection:
            msg = "Expanded replay differs from qualified selection"
            raise NativeError(msg)
    coordinator.config = replace(coordinator.config, qualified_inputs=qualified_inputs)


def _check_cli_parent_input(
    coordinator: Coordinator,
    environment: Mapping[str, str],
    ssh: SSHConfig | None,
) -> bool:
    """Run the existing finite check before a full native44 CLI allocation."""
    config = coordinator.config
    if (
        config.tier != "regression"
        or config.image_selection.display_backend != "stock-labwc"
    ):
        return True
    if ssh is None:
        message = "Normal parent-input regression requires authorized SSH transport"
        raise NativeError(message)

    parent_artifacts = Artifacts(coordinator.artifacts.path, uuid.uuid4().hex)
    try:
        coordinator.parent_input = ParentInputChecks(
            root=config.project_root,
            image=config.image,
            build_id=config.build_id,
            processes=SystemProcesses(),
            environment=environment,
            remote=SSHTransport(
                ssh,
                files("batocera_gow.host")
                .joinpath("parent_input_remote.py")
                .read_text(encoding="utf-8"),
            ),
            native=config,
        ).run(parent_artifacts)
        coordinator.parent_input_evidence = (
            (parent_artifacts.path / "parent-input-report.json")
            .relative_to(coordinator.artifacts.path)
            .as_posix()
        )
    finally:
        parent_artifacts.close()
    return coordinator.parent_input.get("status") == "passed"


def _run_cli(args: argparse.Namespace, budgets: Budgets) -> int:
    """Own local evidence and interruption cleanup for an authorized native run."""
    if not args.authorize_native:
        msg = "Explicit --authorize-native is required before SSH"
        raise NativeError(msg)
    ssh, roots, settings = _resolve_cli_settings(args)
    config, _snapshot, case_selections = _cli_configuration(
        args, budgets, roots, settings
    )
    run_id = uuid.uuid4().hex
    artifacts = Artifacts(args.output, run_id)
    try:
        coordinator = Coordinator(
            config,
            SSHTransport(
                ssh,
                files("batocera_gow.host")
                .joinpath("native_remote.py")
                .read_text(encoding="utf-8"),
            ),
            SystemClock(),
            artifacts,
            run_id,
        )

        _apply_cli_qualifications(coordinator, args, case_selections)
        coordinator.parent_input_environment = settings.values

        def interrupted(signum: int, _frame: object) -> None:
            coordinator.interrupted = "Operator signal " + str(signum)
            raise InterruptedError(coordinator.interrupted)

        previous = {
            s: signal.signal(s, interrupted) for s in (signal.SIGINT, signal.SIGTERM)
        }
        try:
            report = coordinator.run()
        finally:
            for signum, handler in previous.items():
                signal.signal(signum, handler)
        sys.stdout.write(
            str(
                json.dumps(
                    {
                        "run_id": run_id,
                        "status": report["status"],
                        "frontend_scope": report["frontend_scope"],
                        "frontend_keyboard": report["frontend_keyboard"],
                        "artifacts": str(artifacts.path),
                        "emulator_exit_coverage": report["emulator_exit_coverage"],
                    }
                )
            )
            + "\n"
        )
        return 0 if report["status"] == "passed" else 1
    finally:
        artifacts.close()


def _plan_selection(args: argparse.Namespace) -> ImageSelection:
    """Validate explicitly requested plan cases against the selected stock catalog."""
    selection = profile_selection(args.image_profile or "batocera-v43.1-generic")
    if (
        args.operation == "plan"
        and selection.display_backend == "xwayland-openbox"
        and args.mrboom_display == "wayland"
    ):
        msg = "Legacy MrBoom requires the selected X11 display route"
        raise NativeError(msg)
    selected = emulator_tier(args.tier)
    if (
        args.operation == "plan"
        and selected is not None
        and selected not in emulator_cases(selection)
    ):
        msg = "Selected emulator case is unavailable for this image profile"
        raise NativeError(msg)
    if (
        args.operation == "plan"
        and args.frontend_scope == "display"
        and selection.display_backend != "stock-labwc"
    ):
        msg = "Display frontend scope requires stock-labwc"
        raise NativeError(msg)
    if args.case and args.operation == "plan":
        catalog_path = (
            args.project_root
            / "tests/assets/media"
            / StockContract(selection).catalog_asset
        )
        available = {
            case.identifier
            for case in load_cases(
                args.project_root / "tests/assets/media/cases.json",
                catalog_path=catalog_path,
                selection=selection,
            )
        }
        if any(name not in available for name in args.case):
            msg = "Expanded case is not declared in the selected project"
            raise NativeError(msg)
    return selection


def _review_cli(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Validate and publish an independent local review without native execution."""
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


def main(argv: Sequence[str] | None = None) -> int:  # noqa: PLR0915 - keep the maintained CLI's complete option contract together.
    """Expose target-independent planning and explicitly authorized native tiers."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument(
        "--image-profile",
        choices=("batocera-v43.1-generic", "batocera-v44-v3"),
        help="Plan a declared profile; run refuses a mismatch with build evidence",
    )
    parser.add_argument("--native-authorized-target")
    parser.add_argument("--native-authorized-root")
    parser.add_argument("operation", choices=("plan", "run", "review"))
    parser.add_argument(
        "--frontend-scope",
        choices=("full", "display"),
        default="full",
        help="Full keyboard diagnostic by default; display omits keyboard input",
    )
    parser.add_argument(
        "--mrboom-display",
        choices=("wayland", "x11"),
        default="",
        help="Select MrBoom's display route; defaults to the selected image backend",
    )
    parser.add_argument(
        "--tier",
        choices=(
            "frontend-receivers",
            "frontend-smoke",
            "receiver-smoke",
            "regression",
            "expanded",
            *(case.tier for case in EMULATOR_CASES),
        ),
        default="frontend-receivers",
    )
    parser.add_argument(
        "--authorize-native",
        action="store_true",
        help=(
            "Authorize this target's suite-owned native lobbies/state/input "
            "and bounded owned cleanup only"
        ),
    )
    parser.add_argument("--build-manifest", type=Path)
    parser.add_argument("--stock-manifest", type=Path)
    parser.add_argument("--render-node")
    parser.add_argument("--video-caps")
    parser.add_argument("--ssh-target")
    parser.add_argument("--ssh-identity-file")
    parser.add_argument("--wolf-container")
    parser.add_argument("--api-socket")
    parser.add_argument("--host-root")
    parser.add_argument("--local-root")
    parser.add_argument("--profile")
    parser.add_argument("--uid", type=int)
    parser.add_argument("--gid", type=int)
    parser.add_argument("--infrastructure-container", action="append")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reproduce-selection", type=Path)
    parser.add_argument(
        "--case-selection",
        action="append",
        default=[],
        metavar="CASE=RECORD",
        help=(
            "Replay one exact private selection in regression/expanded; repeat per case"
        ),
    )
    parser.add_argument(
        "--qualification",
        action="append",
        default=[],
        type=Path,
        help=(
            "Explicit private selected-run proof for expanded; never scans directories"
        ),
    )
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        metavar="CASE",
        help=("Expanded selection; absent qualified proof remains a visible gap"),
    )
    parser.add_argument("--review-report", type=Path)
    parser.add_argument("--reviewer")
    parser.add_argument("--review-case", choices=VISUAL_CASES)
    parser.add_argument(
        "--judgments",
        type=Path,
        help="Private JSON Xenia fresh/cold response or xemu selected-guest judgments",
    )
    parser.add_argument(
        "--accept-capture",
        action="append",
        default=[],
        choices=MRBOOM_CAPTURES,
        help="Explicit human title/Quick Menu/title judgment for each capture",
    )
    parser.add_argument("--negative-control", choices=EMULATOR_CONTROLS, default="none")
    for name, value in Budgets().as_dict().items():
        parser.add_argument("--" + name + "-seconds", type=float, default=value)
    args = parser.parse_args(argv)
    if args.operation == "review":
        return _review_cli(args, parser)
    try:
        plan_selection = _plan_selection(args)
    except NativeError as error:
        parser.error(str(error))
    try:
        budgets = Budgets(
            **{
                name: number(getattr(args, name + "_seconds"))
                for name in Budgets().as_dict()
            }
        )
    except NativeError as error:
        sys.stderr.write(str("Native budget invalid: " + str(error)) + "\n")
        return 2
    if (
        (args.case_selection and args.tier not in ("regression", "expanded"))
        or ((args.qualification or args.case) and args.tier != "expanded")
        or len(args.case) != len(set(args.case))
    ):
        parser.error("Per-case inputs/qualification require their matching matrix tier")
    if args.operation == "plan":
        sys.stdout.write(
            str(
                json.dumps(
                    {
                        "tier": args.tier,
                        "frontend_scope": args.frontend_scope,
                        "mrboom_display": args.mrboom_display
                        or (
                            "x11"
                            if plan_selection.display_backend == "xwayland-openbox"
                            else "wayland"
                        ),
                        "frontend_keyboard": (
                            "not-run"
                            if args.frontend_scope == "display"
                            else "required"
                        ),
                        **plan_selection.record(),
                        "requested_cases": (
                            [
                                *(
                                    ("parent-input",)
                                    if plan_selection.display_backend == "stock-labwc"
                                    else ()
                                ),
                                "frontend",
                                "receivers",
                                *(
                                    case.identifier
                                    for case in emulator_cases(plan_selection)
                                ),
                            ]
                            if args.tier == "regression"
                            else ["frontend", "receivers"]
                            if args.tier == "expanded"
                            else [selected_case.identifier]
                            if (selected_case := emulator_tier(args.tier)) is not None
                            else ["frontend"]
                            if args.tier == "frontend-smoke"
                            else ["receivers"]
                            if args.tier == "receiver-smoke"
                            else ["frontend", "receivers"]
                        ),
                        "receiver_checks": (
                            RECEIVER_CASES
                            if args.tier
                            in (
                                "frontend-receivers",
                                "receiver-smoke",
                                "regression",
                                "expanded",
                            )
                            else ()
                        ),
                        "budgets_seconds": budgets.as_dict(),
                        "expanded_requested": args.case,
                        "qualification_record_count": len(args.qualification),
                        "qualification_validation": (
                            "Run validates explicit records before any SSH; "
                            "plan does not establish qualification"
                        ),
                        "coverage": advertised_coverage(
                            (),
                            (),
                            project_root=args.project_root,
                            selection=plan_selection,
                        ),
                        "native_effects": False,
                        "limits": LIMITS,
                    },
                    indent=2,
                )
            )
            + "\n"
        )
        return 0
    try:
        return _run_cli(args, budgets)
    except (NativeError, MediaError, OSError, ValueError) as error:
        message = (
            str(error)
            if isinstance(error, (NativeError, MediaError))
            else "Native configuration or build input is invalid or unavailable"
        )
        sys.stderr.write(str("Native prerequisite failed: " + message) + "\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
