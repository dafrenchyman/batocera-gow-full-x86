"""Private original image-delivery failures shared across checked boundaries."""

from batocera_gow.common.records import NativeError


class ImageDeliveryError(NativeError):
    """Retain bounded private pipeline facts independently of cleanup failures."""

    def __init__(self, message: str, facts: dict[str, object]) -> None:
        """Keep the original operation and independently observed settlement."""
        super().__init__(message)
        self.facts: dict[str, object] = facts
