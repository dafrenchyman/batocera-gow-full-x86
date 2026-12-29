"""Continuous exact-image capability independent of native coordination."""

from typing import Protocol, runtime_checkable

from batocera_gow.host.qualification.admission import LocalImages


@runtime_checkable
class ImageTransport(Protocol):
    """Continuous delivery capability on the existing structured transport."""

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Deliver one admitted image and retain all process terminal facts."""
        ...
