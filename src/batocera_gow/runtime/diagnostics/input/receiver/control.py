"""Closed stock and diagnostic control request boundaries."""

from collections.abc import Mapping

from batocera_gow.runtime.input.shortcut.client import (
    client as native_client,
)
from batocera_gow.runtime.input.shortcut.client import (
    request as native_request,
)

from .evidence import ProbeError, require


def request(value: Mapping[str, object]) -> dict[str, object]:
    """Translate an authenticated root refusal into the shared probe failure type."""
    try:
        return native_request(value)
    except RuntimeError as error:
        raise ProbeError(str(error)) from error


def stock_operation(operation: str) -> dict[str, object]:
    """Use the stock lifecycle's operation envelope, not an extension reply."""
    try:
        return native_client(operation)
    except RuntimeError as error:
        raise ProbeError(str(error)) from error


def integer(value: object) -> int:
    """Reject missing process/window identities and booleans at the JSON boundary."""
    require(type(value) is int, "Native diagnostic integer identity missing")
    return int(str(value))
