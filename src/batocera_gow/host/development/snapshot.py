"""Fresh immutable source snapshots and direct selected-image compatibility."""

import json
import os
import re
import shutil
import stat
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.build.inputs import (
    LAYOUT_VERSION,
    MAX_STAGE_BYTES,
    MAX_STAGE_FILES,
    PRESERVED_PATHS,
    RuntimeInput,
    is_native_parent_compiled_input,
    read_input,
    required_compiled_artifacts,
    required_compiled_inputs,
    runtime_inputs,
    stage_project_inputs,
)
from batocera_gow.host.build.windows_support import (
    admit_first_use_export,
    admit_observer_export,
)
from batocera_gow.host.development.remote import bind_sources
from batocera_gow.runtime.selection import ImageSelection

RUNTIME_ROOT = "/opt/gow-full-x86"
MARKER = ".development-snapshot.json"


def _directory(path: Path) -> None:
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
    ):
        message = "Snapshot parent must be an owner-only real directory"
        raise ValueError(message)


def _regular(path: Path) -> None:
    if not stat.S_ISREG(path.lstat().st_mode):
        message = "Selected image support artifact must be regular"
        raise ValueError(message)


def _manifest_native_inputs(raw: object) -> set[Path]:
    """Read the native compiled subset of the existing packaged source inventory."""
    if not isinstance(raw, list) or len(raw) > MAX_STAGE_FILES:
        message = "Selected image native compiled input inventory is unavailable"
        raise ValueError(message)
    paths: set[Path] = set()
    for name in raw:
        if not isinstance(name, str) or not name or "\0" in name:
            message = "Selected image runtime input path is invalid"
            raise ValueError(message)
        path = Path(name)
        if (
            path.is_absolute()
            or path == Path()
            or ".." in path.parts
            or path.as_posix() != name
            or path in paths
        ):
            message = "Selected image runtime input path is noncanonical or repeated"
            raise ValueError(message)
        paths.add(path)
    return {path for path in paths if is_native_parent_compiled_input(path)}


def _admit_runtime_layout(
    installed: Path, selection: ImageSelection
) -> set[Path] | None:
    """Admit recorded layout or inspect the same interfaces in older images."""
    metadata_path = installed / "runtime-inputs.json"
    if metadata_path.exists():
        metadata = json.loads(read_input(metadata_path))
        if (
            not isinstance(metadata, dict)
            or metadata.get("layout_version") != LAYOUT_VERSION
            or metadata.get("python_minor") != list(selection.python_minor)
        ):
            message = (
                "Selected image lacks a compatible runtime layout/interpreter record"
            )
            raise ValueError(message)
        if metadata.get("selection") != selection.record():
            message = "Selected image runtime manifest has another selection"
            raise ValueError(message)
        if selection.display_backend == "stock-labwc":
            return _manifest_native_inputs(metadata.get("inputs"))
    else:
        # Older ordinary images can use the same mixed layout. Establish it
        # directly rather than requiring a newly introduced manifest filename.
        inspection = json.loads(read_input(installed / "image-inspection.json"))
        if inspection.get("python_minor") != list(selection.python_minor):
            message = "Actual image interpreter is incompatible"
            raise ValueError(message)
        for name in (
            "startup.py",
            "entrypoint.sh",
            "runtime.py",
            "batocera_gow/__init__.py",
        ):
            read_input(installed / name)
    return None


def _admit_native_compiled_footprint(
    *,
    installed: Path,
    selection: ImageSelection,
    declared: set[Path] | None,
    inputs: Sequence[RuntimeInput],
) -> None:
    """Require equal image/checkout source names before reusing native support."""
    if selection.display_backend != "stock-labwc":
        return
    required = {
        entry.destination
        for entry in inputs
        if is_native_parent_compiled_input(entry.destination)
    }
    if declared is None:
        # Older images supply independently collected members of the actual
        # native-parent directory, never a projection from current sources.
        declared = set()
        for member in (installed / "native-parent-input").rglob("*"):
            relative = member.relative_to(installed)
            if is_native_parent_compiled_input(relative):
                _regular(member)
                declared.add(relative)
                if len(declared) > MAX_STAGE_FILES:
                    message = "Selected image native compiled inputs exceed the limit"
                    raise ValueError(message)
    mandatory = {
        Path("native-parent-input/build.sh"),
        Path("native-parent-input/parent-pointer.c"),
    }
    if declared != required or not mandatory.issubset(declared):
        message = (
            "Native compiled input inventory differs; "
            "explicit compatible artifact required"
        )
        raise ValueError(message)


def _admit_compiled_artifacts(installed: Path, artifacts: Sequence[str]) -> None:
    """Check preserved support files and their existing bounded ELF header."""
    for name in artifacts:
        path = installed / name
        _regular(path)
        if not 0 < path.stat().st_size <= MAX_STAGE_BYTES:
            message = "Selected image compiled artifact is unavailable"
            raise ValueError(message)
        if name.endswith((".so", "native-receiver")):
            header = read_input(path)[:20]
            if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
                message = "Selected image compiled support must be AMD64 ELF"
                raise ValueError(message)


def admit_image_runtime(
    *, root: Path, installed: Path, selection: ImageSelection, cases: Sequence[str]
) -> dict[str, object]:
    """Compare explicit interfaces and bounded compiled/build inputs directly.

    The caller supplies a view extracted from the exact selected image, never a
    mutable build stage. Missing evidence refuses source-only reuse. No compiler
    or project fingerprint is used, and this is not packaged acceptance.
    """
    actual = ImageSelection.from_record(
        json.loads(read_input(installed / "image-selection.json"))
    )
    if actual != selection:
        message = "Development source selection differs from selected image"
        raise ValueError(message)
    native_inputs = _admit_runtime_layout(installed, selection)
    # The seed remains in the image. Its presence is checked on the extracted
    # view by a small stat receipt instead of copying/uploading the archive.
    seed = json.loads(read_input(installed / "seed-presence.json"))
    if (
        seed.get("regular") is not True
        or type(seed.get("size")) is not int
        or seed["size"] <= 0
    ):
        message = "Selected image stock SHARE seed is unavailable"
        raise ValueError(message)
    bridge = read_input(installed / "bridge.env")
    dependencies = json.loads(read_input(installed / "dependency-interface.json"))
    if (
        dependencies.get("selection") != selection.record()
        or dependencies.get("bridge_env") != bridge.decode()
    ):
        message = "Selected image dependency outputs differ from source requirements"
        raise ValueError(message)
    if read_input(root / "build-assets/bridge.nix") != read_input(
        installed / ".source-inputs/build-assets/bridge.nix"
    ):
        message = "Dependency declaration changed during compatibility inspection"
        raise ValueError(message)
    if not bridge or b"/nix/store/" not in bridge:
        message = "Selected image dependency bindings are unavailable"
        raise ValueError(message)
    required = required_compiled_inputs(root=root, selection=selection, cases=cases)
    _admit_native_compiled_footprint(
        installed=installed,
        selection=selection,
        declared=native_inputs,
        inputs=required,
    )
    for entry in required:
        if read_input(entry.source) != read_input(installed / entry.destination):
            message = (
                "Compiled/dependency inputs changed; explicit compatible artifact "
                "required: " + entry.destination.as_posix()
            )
            raise ValueError(message)
    artifacts = required_compiled_artifacts(selection, cases)
    _admit_compiled_artifacts(installed, artifacts)
    if any(case.startswith("xenia/") for case in cases):
        admit_first_use_export(root, installed / "windows-support")
    if any(case.startswith(("xenia/", "system/windows-sdl/")) for case in cases):
        admit_observer_export(root, installed / "windows-support")
    return {
        "layout_version": LAYOUT_VERSION,
        "selection": selection.record(),
        "python_minor": list(selection.python_minor),
        "compared_inputs": [entry.destination.as_posix() for entry in required],
        "preserved_artifacts": artifacts,
        "mode": "development",
        "packaged_acceptance": False,
        "input_view": str(installed),
        "cases": list(cases),
        "dependency_outputs": dependencies.get("outputs"),
    }


@dataclass(frozen=True)
class DevelopmentSnapshot:
    """One frozen project stage with generated precise read-only bind mounts."""

    path: Path
    identifier: str
    members: tuple[str, ...]

    # Independent staging and identity authorities remain explicit at this API.
    @classmethod
    def create(  # noqa: PLR0913
        cls,
        *,
        root: Path,
        parent: Path,
        selection: ImageSelection,
        image: str,
        build_id: str,
        compatibility: Mapping[str, object],
    ) -> "DevelopmentSnapshot":
        """Stage once into a new0700 run directory and freeze before returning."""
        _directory(parent)
        if (
            compatibility.get("layout_version") != LAYOUT_VERSION
            or compatibility.get("selection") != selection.record()
        ):
            message = "Admitted selected-image compatibility is required"
            raise ValueError(message)
        identifier = uuid.uuid4().hex
        path = parent / ("development-" + identifier)
        path.mkdir(mode=0o700)
        runtime = path / "runtime"
        names = stage_project_inputs(
            root=root, destination=runtime, selection=selection
        )
        # Detect changes during copying with a direct second bounded comparison,
        # including additions/removals. This is not a cached source fingerprint.
        current = runtime_inputs(root, selection)
        if tuple(entry.destination.as_posix() for entry in current) != names:
            message = "Runtime input set changed during staging"
            raise ValueError(message)
        for entry in current:
            if read_input(entry.source) != read_input(runtime / entry.destination):
                message = "Runtime input changed during staging"
                raise ValueError(message)
        installed = Path(str(compatibility["input_view"]))
        cases = compatibility["cases"]
        compared = compatibility["compared_inputs"]
        if (
            not isinstance(cases, list)
            or not all(isinstance(case, str) for case in cases)
            or not isinstance(compared, list)
        ):
            message = "Admitted selected case inventory is required"
            raise ValueError(message)
        admit_image_runtime(
            root=root, installed=installed, selection=selection, cases=cases
        )
        for entry in current:
            if (
                entry.destination.parts[0] in ("native-parent-input", "parent-input")
                and entry.destination.as_posix() in compared
                and read_input(runtime / entry.destination)
                != read_input(installed / entry.destination)
            ):
                message = "Compiled source changed while staging"
                raise ValueError(message)
        members = tuple(
            sorted(
                child.name
                for child in runtime.iterdir()
                if child.name not in PRESERVED_PATHS
            )
        )
        marker = {
            "schema": 1,
            "snapshot": identifier,
            "mode": "development",
            "image": image,
            "build_id": build_id,
            "source_root": str(root.resolve()),
            "compatibility": dict(compatibility),
            "mounts": [RUNTIME_ROOT + "/" + name for name in (*members, MARKER)],
        }
        (runtime / MARKER).write_text(
            json.dumps(marker, sort_keys=True) + "\n", encoding="utf-8"
        )
        for child in sorted(runtime.rglob("*"), reverse=True):
            child.chmod(
                0o555 if child.is_dir() or child.stat().st_mode & 0o111 else 0o444
            )
        runtime.chmod(0o555)
        return cls(path=path, identifier=identifier, members=members)

    def mounts(self, remote_runtime: str | None = None) -> list[dict[str, str]]:
        """Generate all project binds from this one immutable snapshot."""
        source = (
            Path(remote_runtime)
            if remote_runtime is not None
            else self.path / "runtime"
        )
        if not source.is_absolute() or ".." in source.parts:
            message = "Snapshot bind root must be canonical and absolute"
            raise ValueError(message)
        return [
            {
                "source": str(source / name),
                "destination": RUNTIME_ROOT + "/" + name,
                "mode": "ro",
            }
            for name in (*self.members, MARKER)
        ]

    def record(self) -> dict[str, object]:
        """Describe private source attribution without claiming packaged proof."""
        return {
            "snapshot": self.identifier,
            "path": str(self.path),
            "members": list(self.members),
            "mode": "development",
            "packaged_acceptance": False,
        }

    def retire(
        self,
        *,
        consumers: Sequence[Mapping[str, object]],
        visibility_complete: bool,
    ) -> None:
        """Delete only after a fresh complete all-container bind inspection.

        Stopped containers are consumers too. Callers must supply the actual
        target inspection, not infer non-use from process/client termination.
        """
        if not visibility_complete:
            message = "Snapshot non-use visibility is incomplete"
            raise ValueError(message)
        for source in bind_sources(consumers):
            if (
                source == self.path
                or source.is_relative_to(self.path)
                or self.path.is_relative_to(source)
            ):
                message = "Active or stopped container still references snapshot"
                raise ValueError(message)
        _directory(self.path)
        if (
            self.path.name != "development-" + self.identifier
            or re.fullmatch(r"[a-f0-9]{32}", self.identifier) is None
        ):
            message = "Snapshot ownership identity changed"
            raise ValueError(message)
        marker = json.loads(read_input(self.path / "runtime" / MARKER))
        if marker.get("snapshot") != self.identifier:
            message = "Snapshot marker changed"
            raise ValueError(message)
        for directory in self.path.rglob("*"):
            if directory.is_dir():
                directory.chmod(0o700)
        shutil.rmtree(self.path)


def validate_development_mounts(
    *,
    mounts: Sequence[Mapping[str, object]],
    expected: Sequence[Mapping[str, str]],
    mode: str,
) -> None:
    """Refuse packaged code shadows and mixed/writable development snapshots."""
    actual: list[dict[str, str]] = []
    for mount in mounts:
        destination = mount.get("Destination")
        if not isinstance(destination, str):
            message = "Effective mount destination is unavailable"
            # Malformed serialized mounts retain the established ValueError API.
            raise ValueError(message)  # noqa: TRY004
        path = Path(destination)
        if path == Path("/"):
            continue
        if (
            path == Path(RUNTIME_ROOT)
            or path.is_relative_to(RUNTIME_ROOT)
            or Path(RUNTIME_ROOT).is_relative_to(path)
        ):
            if (
                mode != "development"
                or mount.get("Type") != "bind"
                or mount.get("RW") is not False
                or not isinstance(mount.get("Source"), str)
            ):
                message = "Packaged mode or unsafe development-code mount"
                raise ValueError(message)
            actual.append(
                {
                    "source": str(mount["Source"]),
                    "destination": destination,
                    "mode": "ro",
                }
            )
    if mode not in ("packaged", "development") or sorted(
        actual, key=lambda row: row["destination"]
    ) != sorted(expected, key=lambda row: row["destination"]):
        message = "Development mounts differ from coherent snapshot"
        raise ValueError(message)
