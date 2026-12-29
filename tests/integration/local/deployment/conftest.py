"""Register owned deployment protocol setup without another lifetime owner."""

from tests.integration.local.deployment.beta_fixtures import (
    beta as beta,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.deployment.boundary_fixtures import (
    local_remote as local_remote,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.deployment.operation_fixtures import (
    deployment as deployment,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.deployment.service_fixtures import (
    service as service,  # noqa: PLC0414 - pytest fixture registration.
)
