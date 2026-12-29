"""Register isolated source and installed-image views for development contracts."""

from tests.integration.local.development.snapshot_fixtures import (
    installed as installed,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.development.snapshot_fixtures import (
    native_installed as native_installed,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.development.snapshot_fixtures import (
    source as source,  # noqa: PLC0414 - pytest fixture registration.
)
