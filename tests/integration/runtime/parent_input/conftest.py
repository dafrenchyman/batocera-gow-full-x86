"""Register the packaged parent receiver without changing its lifetime."""

from tests.integration.runtime.parent_input.consumer import (
    parent_receiver as parent_receiver,  # noqa: PLC0414 - pytest fixture registration.
)
