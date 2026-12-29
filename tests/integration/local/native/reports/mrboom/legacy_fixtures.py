"""Reduce modeled legacy MrBoom evidence against selected stock inputs."""

from batocera_gow.host.native.validation.mrboom_evidence import validate_mrboom_evidence
from batocera_gow.runtime.selection import ImageSelection

from .model_fixtures import STOCK_CONTENT


def validate_legacy_mrboom(
    probe: dict[str, object], selection: ImageSelection
) -> list[dict[str, object]]:
    """Reduce the modeled X11 run against its selected stock inventory."""
    return validate_mrboom_evidence(
        probe=probe,
        receipt={},
        stock_inventory={STOCK_CONTENT: {}},
        geometry=(1, 1),
        display="x11",
        selection=selection,
    )
