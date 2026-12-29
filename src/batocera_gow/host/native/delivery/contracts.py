"""Borrowed image-preparation contracts independent of coordinator construction."""

from collections.abc import Callable, Mapping, Sized
from typing import Protocol

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages


class TransferCase(Protocol):
    """Keep the original transfer case identity and adopted allocation pin."""

    case_id: str
    pin: dict[str, object] | None


class ImageCoordinator[Case](Protocol):
    """Borrow existing calls and discovery without constructing another coordinator."""

    preflight: dict[str, object]

    def base(self, action: str, case: Case | None = None) -> dict[str, object]:
        """Build the original image request and its ownership bindings."""
        ...

    def call(
        self, action: str, deadline: float, case: Case | None = None, **values: object
    ) -> dict[str, object]:
        """Use the original absolute deadline and ownership-adopting call."""
        ...

    def discover(
        self, deadline: float, case: Case | None, *, enforce_ownership: bool = True
    ) -> dict[str, object]:
        """Recheck the existing session services when the foreground requires them."""
        ...


class RemoveState[Case](Protocol):
    """Borrow the foreground's exact pinned-state removal, with no finalizer."""

    def __call__(self, case: Case, *, require_unentered: bool = False) -> None:
        """Require independently observed removal of this exact state."""
        ...


class ImageBudgets(Protocol):
    """Expose only the original call and cleanup budgets."""

    @property
    def call(self) -> float:
        """Return the configured per-call seconds."""
        ...

    @property
    def cleanup(self) -> float:
        """Return the configured cleanup seconds."""
        ...


class ImageConfiguration(Protocol):
    """Read only image admission inputs from the foreground's current config."""

    @property
    def budgets(self) -> ImageBudgets:
        """Return the unchanged operation budgets."""
        ...

    @property
    def inventory(self) -> Sized:
        """Expose the selected inventory count for its existing inode floor."""
        ...

    @property
    def image_byte_limit(self) -> int:
        """Return the invocation's admitted image byte envelope."""
        ...

    @property
    def execution_mode(self) -> str:
        """Keep resident-only development distinct from packaged delivery."""
        ...

    @property
    def target(self) -> str:
        """Identify the foreground's authorized target."""
        ...

    @property
    def host_root(self) -> str:
        """Identify the original owned target root."""
        ...


class ImageRequests(Protocol):
    """Borrow the existing bounded request transport."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return only the original structured target observation."""
        ...


class ImageRetirement(Protocol):
    """Borrow opt-in image retirement when admitted storage requires it."""

    @property
    def upload_api_socket(self) -> str | None:
        """Expose whether upload retirement was explicitly configured."""
        ...

    def retire_upload_images(
        self,
        *,
        target: str,
        host_root: str,
        exchange: Callable[[dict[str, object], float], dict[str, object]],
        preflight: Mapping[str, object],
        artifacts: Artifacts,
    ) -> dict[str, object]:
        """Recheck the existing image-retirement authority and actual consumers."""
        ...


class PreparationSession(Protocol):
    """Borrow foreground state without finalizing or releasing its reservation."""

    snapshot: BuildSnapshot
    images: LocalImages
    artifacts: Artifacts
    preparation: dict[str, object]
    context: RunContext
    blocked: str | None
    retain_reservation: bool
    session_required: bool

    @property
    def config(self) -> ImageConfiguration:
        """Read the foreground's current configuration without taking ownership."""
        ...

    @property
    def transport(self) -> ImageRequests:
        """Use the foreground's selected transport, with no alternate connection."""
        ...

    @property
    def workflow_cleanup(self) -> ImageRetirement | None:
        """Borrow the existing optional retirement owner."""
        ...
