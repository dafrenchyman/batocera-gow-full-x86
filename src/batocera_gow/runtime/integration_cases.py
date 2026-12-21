"""Ordered installed integration recipes shared by host selection and dispatch.

Only implemented bodies belong in CASES. Adding a system recipe requires its
installed probe and explicit host adapter in the same change.
"""

import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from batocera_gow.runtime.selection import ImageSelection, profile_selection

MANIFEST_VERSION = 1
INTEGRATION_MANIFEST_LABEL = "io.gow.full-x86.integration-manifest"
MAX_MANIFEST_LABEL_LENGTH = 16 * 1024
NATIVE_REPLAY_RECORD = Path(".native-replay/selection.json")
Adapter = Literal["session", "parent-input", "device-free-system"]
Probe = Literal[
    "frontend", "receivers", "transport", "emulator", "parent-input", "system"
]
STARTUP_SYSTEM_CASES = (
    "system/packaged-runtime",
    "system/userdata-lifecycle",
    "system/userdata-refusals",
    "system/configuration-refusals",
)

WINEBUS_SYSTEM_CASES = (
    "system/winebus-lifecycle",
    "system/winebus/refusal/incomplete-prefix",
    "system/winebus/refusal/update-state",
    "system/winebus/refusal/live-service",
)
WINDOWS_SDL_SYSTEM_CASES = (
    "system/windows-sdl/virtual",
    "system/windows-sdl/empty",
)
TIMING_SYSTEM_CASES = (
    "system/timing/ownership",
    "system/timing/precedence",
    "system/timing/refusals",
)

RECEIVER_CASES = (
    "stock_combo_exit_held_and_pointer_reset",
    "stock_context_pointer_button",
    "context_switch_without_shortcut_leakage",
    "held_graceful_source_removal_and_recreation",
    "stock_command_once_per_stock_release",
)
PARENT_INPUT_CASES = tuple(
    name + "[" + backend + "]"
    for name in (
        "test_parent_keyboard_press_release_and_modifiers_once",
        "test_parent_pointer_button_and_scroll_once",
        "test_parent_absolute_and_relative_pointer_coordinates_once",
        "test_parent_held_key_is_neutral_after_focus_return",
        "test_parent_locked_relative_motion_and_absolute_return",
        "test_parent_and_stock_gamepad_menu_exit_without_reflection",
    )
    for backend in ("wayland", "x11")
)
REFUSAL_CONTROLS = (
    "withhold-readiness",
    "withhold-chord",
    "wrong-window",
    "pre-chord-death",
    "early-native-exit",
)


@dataclass(frozen=True)
class EvidenceRequirement:
    """A retained artifact required once its named stage was entered."""

    stage: str
    name: str


@dataclass(frozen=True)
class CaseDefinition:
    """A finite recipe, not caller-provided executable code or parameters."""

    id: str
    groups: tuple[str, ...]
    adapter: Adapter
    probe: Probe
    legacy_name: str
    native_only: bool = False
    control: str = "none"
    display: str = ""
    frontend_scope: str = "full"
    width: int = 1280
    height: int = 720
    refresh: int = 60
    prerequisites: tuple[str, ...] = ()
    source_log_directories: tuple[str, ...] = ()
    contract_version: int = 1

    def __post_init__(self) -> None:
        """Version behavioral proof independently of manifest serialization."""
        if type(self.contract_version) is not int or self.contract_version <= 0:
            message = "Case contract version must be a positive integer"
            raise ValueError(message)

    def applicable(self, selection: ImageSelection) -> bool:
        """Distinguish unsupported release routes from missing prerequisites."""
        return not self.native_only or selection.display_backend == "stock-labwc"

    def _emulator_captures(self) -> tuple[str, ...]:
        """Name complete capture sets only for positive rendered scenarios."""
        if self.legacy_name == "xbox360-xenia-canary":
            return tuple(
                f"xenia-{phase}-{boundary}.png"
                for phase in ("fresh", "cold")
                for boundary in ("before-input", "after-input")
            )
        if self.legacy_name == "mrboom-mrboom":
            return (
                "mrboom-title.png",
                "mrboom-menu-open-1.png",
                "mrboom-menu-open-2.png",
                "mrboom-menu-closed.png",
            )
        return ("emulator-before-exit.png",)

    def _emulator_evidence(self) -> list[EvidenceRequirement]:
        """Keep launcher, renderer and source-log contracts with their game route."""
        required = [EvidenceRequirement("scenario", "emulator-probe.json")]
        if self.legacy_name.startswith("psx-duckstation"):
            required.extend(
                (
                    EvidenceRequirement("launcher", "duckstation-provider-actor.json"),
                    EvidenceRequirement("rendered", "duckstation-provider.json"),
                    EvidenceRequirement("rendered", "emulator-before-chord.json"),
                    EvidenceRequirement("rendered", "provider-prerequisites.json"),
                    EvidenceRequirement("rendered", "provider-observer-private.json"),
                )
            )
        if self.legacy_name == "xbox360-xenia-canary":
            required.extend(
                EvidenceRequirement("rendered", name)
                for name in (
                    "xenia-first-use-operation.json",
                    "xenia-first-use-private.json",
                    "xenia-fresh-stock-launcher-operation.json",
                    "xenia-cold-stock-launcher-operation.json",
                )
            )
        else:
            required.append(
                EvidenceRequirement("launcher", "stock-launcher-operation.json")
            )
        if self.control == "launcher-error":
            required.extend(
                EvidenceRequirement("launcher", name)
                for name in (
                    "selection.json",
                    "launcher-output-private.json",
                    "emulator-launcher-exit.json",
                    "emulator-cleanup-start.json",
                )
            )
        if self.control == "none":
            required.extend(
                EvidenceRequirement("rendered", name)
                for name in self._emulator_captures()
            )
        if self.source_log_directories:
            required.extend(
                (
                    EvidenceRequirement("rendered", "source-log-containment.json"),
                    EvidenceRequirement(
                        "rendered", "duckstation-source-log-private.json"
                    ),
                )
            )
        return required

    def _frontend_evidence(
        self, selection: ImageSelection
    ) -> list[EvidenceRequirement]:
        """Require the actual capture set for the selected stock frontend."""
        required = [
            EvidenceRequirement("scenario", "frontend-probe.json"),
            EvidenceRequirement("scenario", "frontend-ready.png"),
        ]
        if selection.display_backend == "stock-labwc":
            required.extend(
                EvidenceRequirement("rendered", name)
                for name in (
                    "retroarch-wayland.png",
                    "retroarch-x11.png",
                    "frontend-returned.png",
                )
            )
            if self.frontend_scope == "full":
                required.extend(
                    EvidenceRequirement("rendered", name)
                    for name in (
                        "frontend-keyboard-before.png",
                        "frontend-keyboard-after-1.png",
                        "frontend-keyboard-after-2.png",
                    )
                )
        return required

    def evidence(self, selection: ImageSelection) -> tuple[EvidenceRequirement, ...]:
        """Declare baseline and family artifacts at their actual reached boundary."""
        required = [
            EvidenceRequirement("preparation", "case-context.json"),
            EvidenceRequirement("startup", "integration-manifest.json"),
            EvidenceRequirement("cleanup", "case-observations.json"),
        ]
        if self.probe == "system":
            required.extend(
                EvidenceRequirement("scenario", name)
                for name in (
                    "system-probe.json",
                    "system-operations.json",
                    "system-progress.jsonl",
                )
            )
        if self.adapter == "session":
            required.append(EvidenceRequirement("startup", "selected.log"))
        if self.probe == "parent-input":
            required.append(EvidenceRequirement("scenario", "parent-input-report.json"))
        if self.probe == "emulator":
            required.extend(self._emulator_evidence())
        elif self.probe in ("receivers", "transport"):
            required.append(EvidenceRequirement("scenario", "transport-probe.json"))
        elif self.probe == "frontend":
            required.extend(self._frontend_evidence(selection))
        if self.probe == "frontend" or (
            self.probe == "emulator"
            and self.legacy_name == "mrboom-mrboom"
            and self.control == "none"
        ):
            required.append(EvidenceRequirement("rendered", "resolution-contract.json"))
        if self.legacy_name == "xbox360-xenia-canary" and self.control == "none":
            required.extend(
                EvidenceRequirement("rendered", name)
                for name in (
                    "winebus-fresh-warm-private.json",
                    "winebus-cold-warm-private.json",
                    "winebus-settled-cold-private.json",
                )
            )
        return tuple(required)

    def successful_stages(self) -> tuple[str, ...]:
        """Require the real route's successful boundaries, including refusals."""
        stages: tuple[str, ...] = ("preparation", "startup", "scenario", "cleanup")
        if self.probe == "emulator":
            stages += ("launcher",)
            if self.control == "none":
                stages += ("rendered",)
        elif self.probe == "frontend":
            stages += ("rendered",)
        return stages

    def review(self, selection: ImageSelection) -> bool:
        """Require content judgment independently of successful machine checks."""
        return self.control == "none" and (
            self.probe == "frontend"
            or self.legacy_name in ("mrboom-mrboom", "xbox360-xenia-canary")
            or (self.legacy_name == "xbox-xemu" and selection.release == "44")
        )

    def record(self, selection: ImageSelection) -> dict[str, object]:
        """Return semantic admission data without source fingerprints."""
        return {
            "id": self.id,
            "groups": list(self.groups),
            "adapter": self.adapter,
            "contract_version": self.contract_version,
            "probe": self.probe,
            "legacy_name": self.legacy_name,
            "applicable": self.applicable(selection),
            "control": self.control,
            "display": self.display,
            "frontend_scope": self.frontend_scope,
            "mode": {
                "width": self.width,
                "height": self.height,
                "refresh": self.refresh,
            },
            "prerequisites": list(self.prerequisites),
            "source_log_directories": list(self.source_log_directories),
            "evidence": [
                {"stage": item.stage, "name": item.name}
                for item in self.evidence(selection)
            ],
            "review_required": self.review(selection),
        }


def _recipes() -> tuple[CaseDefinition, ...]:
    cases = [
        CaseDefinition(
            id="frontend/full",
            groups=("frontend",),
            adapter="session",
            probe="frontend",
            legacy_name="frontend",
            contract_version=3,
        ),
        CaseDefinition(
            id="frontend/display",
            groups=("frontend",),
            adapter="session",
            probe="frontend",
            legacy_name="frontend",
            contract_version=3,
            native_only=True,
            frontend_scope="display",
        ),
        *(
            CaseDefinition(
                id="receivers/" + name,
                groups=("receivers",),
                adapter="session",
                probe="receivers",
                legacy_name="receivers",
            )
            for name in RECEIVER_CASES
        ),
        CaseDefinition(
            id="transport/lifecycle",
            groups=("transport",),
            adapter="session",
            probe="transport",
            legacy_name="receivers",
        ),
        *(
            CaseDefinition(
                id="parent-input/" + name,
                groups=("parent-input",),
                adapter="parent-input",
                probe="parent-input",
                legacy_name=name,
                native_only=True,
            )
            for name in PARENT_INPUT_CASES
        ),
    ]
    cases.extend(
        CaseDefinition(
            id=identifier,
            groups=("system", "timing")
            if identifier in TIMING_SYSTEM_CASES
            else ("system",),
            adapter="device-free-system",
            probe="system",
            legacy_name=identifier.removeprefix("system/"),
            prerequisites=("selected-stock-interpreter", "owned-disposable-state")
            + (
                ("installed-windows-sdl-observer",)
                if identifier in WINDOWS_SDL_SYSTEM_CASES
                else ()
            ),
        )
        for identifier in (
            *STARTUP_SYSTEM_CASES,
            *WINEBUS_SYSTEM_CASES,
            *WINDOWS_SDL_SYSTEM_CASES,
            *TIMING_SYSTEM_CASES,
        )
    )
    for identifier, legacy, native, display in (
        ("nes/fceumm", "nes-fceumm", False, ""),
        ("snes/snes9x", "snes-snes9x", False, ""),
        ("megadrive/genesisplusgx", "megadrive-genesisplusgx", False, ""),
        ("atari2600/stella", "atari2600-stella", False, ""),
        ("duckstation/opengl", "psx-duckstation", False, ""),
        ("duckstation/vulkan", "psx-duckstation-vulkan", False, ""),
        ("xemu/stock", "xbox-xemu", False, ""),
        ("mrboom/x11", "mrboom-mrboom", False, "x11"),
        ("mrboom/wayland", "mrboom-mrboom", True, "wayland"),
        ("xenia/canary", "xbox360-xenia-canary", False, ""),
    ):
        group = identifier.split("/")[0]
        recipe = CaseDefinition(
            id=identifier,
            groups=(group,),
            adapter="session",
            probe="emulator",
            legacy_name=legacy,
            native_only=native,
            display=display,
            prerequisites=()
            if group == "mrboom"
            else (
                "authorized-media",
                "selected-backend-prerequisites",
                "renderer-provider-host-view",
            )
            if group == "duckstation"
            else ("authorized-media", "selected-backend-prerequisites"),
            source_log_directories=("/userdata/system/configs/duckstation",)
            if group == "duckstation"
            else (),
            contract_version=2 if group in ("duckstation", "mrboom", "xenia") else 1,
        )
        cases.append(recipe)
        controls = REFUSAL_CONTROLS + (
            ("launcher-error",)
            if group in ("nes", "snes", "megadrive", "atari2600", "mrboom")
            else ()
        )
        cases.extend(
            replace(
                recipe,
                id=identifier + "/refusal/" + control,
                groups=(group, "refusals"),
                control=control,
                contract_version=recipe.contract_version
                + int(control == "launcher-error"),
            )
            for control in controls
        )
    for identifier in ("frontend/full", "mrboom/x11", "mrboom/wayland"):
        recipe = next(case for case in cases if case.id == identifier)
        for suffix, width, height, refresh in (
            ("1080p60", 1920, 1080, 60),
            ("720p120", 1280, 720, 120),
        ):
            cases.append(
                replace(
                    recipe,
                    id=identifier + "@" + suffix,
                    groups=(*recipe.groups, "timing"),
                    width=width,
                    height=height,
                    refresh=refresh,
                )
            )
    return tuple(cases)


CASES = _recipes()


def get_case(identifier: str) -> CaseDefinition:
    """Resolve an exact leaf without implicitly selecting its descendants."""
    for definition in CASES:
        if definition.id == identifier:
            return definition
    message = "Unknown integration case: " + identifier
    raise ValueError(message)


def native_session_command(
    identifier: str, *, root: Path = Path("/opt/gow-full-x86")
) -> list[str]:
    """Build the exact dispatcher CMD for a resolved ordinary session case."""
    return [
        "/usr/bin/python3",
        str(root / "integration.py"),
        "run",
        identifier,
        "--manifest-version",
        str(MANIFEST_VERSION),
    ]


def emulator_probe_command(root: Path) -> list[str]:
    """Return the exact emulator creator command after the dispatcher's exec."""
    return ["/usr/bin/python3", str(root / "emulator_probe.py")]


def resolve_selectors(selectors: Sequence[str]) -> tuple[CaseDefinition, ...]:
    """Return the deduplicated manifest-order union, including inapplicable rows.

    Callers must report inapplicable rows rather than treating them as passes.
    Unknown selectors are refused before effects, even alongside valid selectors.
    """
    if not selectors:
        message = "At least one integration selector is required"
        raise ValueError(message)
    known = {
        "all",
        *(case.id for case in CASES),
        *(group for case in CASES for group in case.groups),
    }
    unknown = set(selectors) - known
    if unknown:
        message = "Unknown integration selector: " + min(unknown)
        raise ValueError(message)
    requested = set(selectors)
    return tuple(
        case
        for case in CASES
        if "all" in requested
        or case.id in requested
        or requested.intersection(case.groups)
    )


def manifest_versions_label(selection: ImageSelection) -> str:
    """Encode only the manifest version and applicable case revisions for Docker."""
    label = json.dumps(
        {
            "version": MANIFEST_VERSION,
            "cases": {
                case.id: case.contract_version
                for case in CASES
                if case.applicable(selection)
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    if len(label) > MAX_MANIFEST_LABEL_LENGTH:
        message = "Integration manifest revisions exceed the Docker label bound"
        raise ValueError(message)
    return label


def manifest_record(selection: ImageSelection) -> dict[str, object]:
    """Expose the same complete semantic inventory to host and installed image."""
    return {
        "version": MANIFEST_VERSION,
        "selection": selection.record(),
        "cases": [case.record(selection) for case in CASES],
    }


def admit_manifest_case(
    value: Mapping[str, object],
    definition: CaseDefinition,
    selection: ImageSelection,
) -> None:
    """Admit the selected complete declaration, not unrelated case revisions."""
    cases = value.get("cases")
    if (
        value.get("version") != MANIFEST_VERSION
        or value.get("selection") != selection.record()
        or not isinstance(cases, list)
    ):
        message = "Incompatible installed integration manifest"
        raise ValueError(message)
    selected = [
        case
        for case in cases
        if isinstance(case, dict) and case.get("id") == definition.id
    ]
    if selected != [definition.record(selection)]:
        message = "Installed case contract differs from selected declaration"
        raise ValueError(message)


if __name__ == "__main__":
    # The image producer runs this from the staged package, not its host install.
    profiles = sys.argv[1:]
    if len(profiles) != 1:
        message = "Expected the image profile for the manifest label"
        raise SystemExit(message)
    sys.stdout.write(manifest_versions_label(profile_selection(profiles[0])) + "\n")
