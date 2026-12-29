"""Complete immutable image configuration and ordered layer admission."""

import re
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence, text


def image_identity(image: Mapping[str, object]) -> dict[str, object]:
    """Require the complete config and ordered uncompressed layer identities."""
    identifier = text(image.get("Id"))
    layers = [
        text(value) for value in sequence(record(image.get("RootFS")).get("Layers"))
    ]
    if (
        record(image.get("RootFS")).get("Type") != "layers"
        or re.fullmatch(r"sha256:[0-9a-f]{64}", identifier) is None
        or not layers
        or any(re.fullmatch(r"sha256:[0-9a-f]{64}", layer) is None for layer in layers)
    ):
        message = "Complete native image layer identity is unavailable"
        raise NativeError(message)
    return {
        "Id": identifier,
        "Config": record(image.get("Config")),
        "RootFS": {"Type": "layers", "Layers": layers},
        "Architecture": text(image.get("Architecture")),
        "Os": text(image.get("Os")),
    }
