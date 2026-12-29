"""Checked image observation and exact-removal endpoint contracts."""

from collections.abc import Callable, Mapping
from typing import Protocol


class ImageEndpoint(Protocol):
    """Fresh complete target observations and ordinary exact nonforce removal."""

    def observe(self) -> dict[str, object]:
        """Observe all container, image and effective/on-disk configuration refs."""
        ...

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Revalidate and attempt ordinary removal without manufacturing non-use."""
        ...


class NativeImages:
    """Use the checked target exchange for observations and exact image removal."""

    def __init__(
        self,
        *,
        exchange: Callable[[dict[str, object], float], dict[str, object]],
        request: Mapping[str, object],
    ) -> None:
        """Borrow one configured target and explicit effect-authority envelope."""
        self.exchange = exchange
        self.request = dict(request)

    def observe(self) -> dict[str, object]:
        """Inspect actual target references without creating target state."""
        return self.exchange(
            {**self.request, "action": "image_cleanup_observe", "timeout": 14.0}, 15.0
        )

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Request exact ordinary retirement after host policy and durable intent."""
        return self.exchange(
            {
                **self.request,
                "action": "image_cleanup_remove",
                "expected_image": dict(expected),
                "cleanup_target_binding": expected.get("target_binding"),
                "timeout": 14.0,
            },
            15.0,
        )
