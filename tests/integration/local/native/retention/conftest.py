"""Register native retention feature fixtures."""

from tests.integration.local.native.retention.allocation_fixtures import (
    original as original,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.native.retention.snapshot_fixtures import (
    frozen_snapshot as frozen_snapshot,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.native.retention.upload_fixtures import (
    intermediate_upload_cleanup as intermediate_upload_cleanup,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.native.retention.upload_fixtures import (
    uploaded_cleanup as uploaded_cleanup,  # noqa: PLC0414 - pytest fixture registration.
)
