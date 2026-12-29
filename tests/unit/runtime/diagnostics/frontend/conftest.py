"""Register the original frontend fixtures within their observed contracts."""

from tests.unit.runtime.diagnostics.frontend.display_fixtures import (
    frontend_lifecycle as frontend_lifecycle,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.unit.runtime.diagnostics.frontend.menu_fixtures import (
    menu_probe as menu_probe,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.unit.runtime.diagnostics.frontend.process_fixtures import (
    owned_frontend as owned_frontend,  # noqa: PLC0414 - pytest fixture registration.
)
