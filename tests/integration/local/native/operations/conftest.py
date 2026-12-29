"""Register the original native request and service-health fixture prerequisites."""

from tests.integration.local.native.observations.protocol_fixtures import (
    healthy_wolf as healthy_wolf,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.native.observations.protocol_fixtures import (
    native_run as native_run,  # noqa: PLC0414 - pytest fixture registration.
)
