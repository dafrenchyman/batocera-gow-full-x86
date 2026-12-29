"""Read-only configuration required by native evidence validation."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Protocol

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import Catalog
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.selection import ImageSelection

if TYPE_CHECKING:
    from batocera_gow.host.native.reports.qualification_identity import QualifiedInput


class ValidationSettings(Protocol):
    """Borrow selected case inputs without acquiring runtime authority."""

    @property
    def image(self) -> str:
        """Return the selected image."""
        ...

    @property
    def build_id(self) -> str:
        """Return the selected build id."""
        ...

    @property
    def catalog(self) -> Catalog:
        """Return the selected catalog."""
        ...

    @property
    def debug(self) -> str:
        """Return the selected debug."""
        ...

    @property
    def development_mounts(self) -> tuple[dict[str, str], ...]:
        """Return the selected development mounts."""
        ...

    @property
    def execution_mode(self) -> str:
        """Return the selected execution mode."""
        ...

    @property
    def frontend_scope(self) -> str:
        """Return the selected frontend scope."""
        ...

    @property
    def gid(self) -> int:
        """Return the selected gid."""
        ...

    @property
    def host_root(self) -> str:
        """Return the selected host root."""
        ...

    @property
    def image_selection(self) -> ImageSelection:
        """Return the selected image selection."""
        ...

    @property
    def inventory(self) -> dict[str, object]:
        """Return the selected inventory."""
        ...

    @property
    def mrboom_display(self) -> str:
        """Return the selected mrboom display."""
        ...

    @property
    def negative_control(self) -> str:
        """Return the selected negative control."""
        ...

    @property
    def qualified_inputs(self) -> Mapping[str, "QualifiedInput"]:
        """Return the selected qualified inputs."""
        ...

    @property
    def receiver_case(self) -> str | None:
        """Return the selected receiver case."""
        ...

    @property
    def render_node(self) -> str | None:
        """Return the selected render node."""
        ...

    @property
    def requested_mode(self) -> ProducerMode:
        """Return the selected requested mode."""
        ...

    @property
    def roots(self) -> ContentRoots | None:
        """Return the selected roots."""
        ...

    @property
    def uid(self) -> int:
        """Return the selected uid."""
        ...
