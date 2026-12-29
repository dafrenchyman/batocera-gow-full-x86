"""Register the actual owned consumer child fixture for direct diagnostics."""

from tests.integration.local.runtime.diagnostics.input.receiver.consumer_fixtures import (  # noqa: E501 - defining shared fixture owner.
    external_consumer as external_consumer,  # noqa: PLC0414 - pytest fixture registration.
)
