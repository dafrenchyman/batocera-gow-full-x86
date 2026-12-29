"""Register the original emulator diagnostic fixture lifetimes."""

from .cleanup_fixtures import local_children as local_children  # noqa: PLC0414 - pytest fixture registration.
from .consumption_fixtures import consumption_scenario as consumption_scenario  # noqa: PLC0414 - pytest fixture registration.
from .legacy_completion_fixtures import (
    legacy_completion_processes as legacy_completion_processes,  # noqa: PLC0414 - pytest fixture registration.
)
from .legacy_reset_fixtures import legacy_reset_fixture as legacy_reset_fixture  # noqa: PLC0414 - pytest fixture registration.
from .media_selection_fixtures import stock_catalog as stock_catalog  # noqa: PLC0414 - pytest fixture registration.
from .metadata_fixtures import metadata_children as metadata_children  # noqa: PLC0414 - pytest fixture registration.
from .pipe_failure_fixtures import partial_pipe_failure as partial_pipe_failure  # noqa: PLC0414 - pytest fixture registration.
from .xemu_consumption_fixtures import (
    xbox_consumption_scenario as xbox_consumption_scenario,  # noqa: PLC0414 - pytest fixture registration.
)
