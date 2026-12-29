"""Build source identities, admitted image values and operator refusals."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from batocera_gow.host.build.image import LoadedImage
from batocera_gow.host.common import ProjectPaths
from batocera_gow.runtime.selection import ImageSelection


class BuildError(RuntimeError):
    """An operator-actionable refusal whose message contains no private inputs."""


class PromotedBuildError(BuildError):
    """A usable image was selected, but output retention could not finish."""

    def __init__(self, local: str) -> None:
        """Retain the usable image reference without exposing filesystem errors."""
        super().__init__(
            "Image verified and promoted as " + local + "; "
            "output retention/reporting incomplete. "
            "The durable build selection remains usable; "
            "retention-report.json and availability records may be stale."
        )


def build_record(value: object) -> dict[str, object]:
    """Admit a JSON object with text keys at a build resource boundary."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "Expected a JSON object with text keys"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def build_text(value: object) -> str:
    """Require nonempty build resource metadata without coercing its value."""
    if not isinstance(value, str) or not value:
        message = "Required build resource metadata is missing or invalid"
        raise ValueError(message)
    return value


@dataclass(frozen=True)
class BuildSource:
    """Describe the source mode separately from one unique build attempt."""

    kind: str
    revision: str
    tag: str
    build_id: str


@dataclass(frozen=True)
class VerifiedImage:
    """Bind a loaded intrinsic identity to its successful daemon inspection."""

    loaded: LoadedImage
    actual: dict[str, object]


class BuildContext(Protocol):
    """Borrow invocation state without importing or duplicating its lifecycle owner."""

    paths: ProjectPaths
    root: Path
    assets: Path
    output: Path
    env: dict[str, str]
    docker: list[str]
    selection: ImageSelection
    input_image: Path | None
    provisioned_builder: str | None

    def run(self, arguments: Sequence[str | Path], *, capture: bool = False) -> str:
        """Execute configured argv in this invocation's environment."""
        ...

    def save(self, name: str, value: object) -> None:
        """Atomically publish an owned record in the current attempt."""
        ...

    def source_identity(self) -> BuildSource:
        """Allocate this attempt's selected source mode and unique identity."""
        ...

    def storage_admission(self, phases: Mapping[str, object], *, name: str) -> None:
        """Observe consuming storage and publish its phase admission."""
        ...
