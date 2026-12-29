"""Register owned lease, creator-lock and private bus input fixtures."""

from tests.integration.local.runtime.input.bus_fixtures import (
    private_bus as private_bus,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.runtime.input.inspection_fixtures import (
    keyboard_receipt as keyboard_receipt,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.runtime.input.lease_fixtures import (
    root_lease as root_lease,  # noqa: PLC0414 - pytest fixture registration.
)
