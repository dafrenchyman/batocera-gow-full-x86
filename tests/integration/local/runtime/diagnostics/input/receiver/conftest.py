"""Register receiver process, display transcript and SDL fixtures."""

from .consumer_fixtures import (
    external_consumer as external_consumer,  # noqa: PLC0414 - pytest fixture registration.
)
from .fixtures import (
    owned_child as owned_child,  # noqa: PLC0414 - pytest fixture registration.
)
from .fixtures import (
    receiver_probe as receiver_probe,  # noqa: PLC0414 - pytest fixture registration.
)
from .fixtures import (
    scratch_probe as scratch_probe,  # noqa: PLC0414 - pytest fixture registration.
)
from .fixtures import (
    stock_inputs as stock_inputs,  # noqa: PLC0414 - pytest fixture registration.
)
from .pointer_fixtures import (
    native_pointer_probe as native_pointer_probe,  # noqa: PLC0414 - pytest fixture registration.
)
from .sdl_fixtures import (
    graphics_runtime as graphics_runtime,  # noqa: PLC0414 - pytest fixture registration.
)
