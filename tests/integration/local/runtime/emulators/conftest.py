"""Register the original owned-catalog fixtures for their feature tests."""

from tests.integration.local.runtime.emulators.override_fixtures import (
    profile as profile,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.runtime.emulators.override_fixtures import (
    xenia_asset as xenia_asset,  # noqa: PLC0414 - pytest fixture registration.
)
