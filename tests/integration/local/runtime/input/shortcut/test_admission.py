"""Exercise configured-output loss separately from incidental kernel capabilities."""

import pytest

from batocera_gow.runtime.input.shortcut.protocol import output_admitted


def details(context: str = "libretro") -> dict[str, object]:
    """Represent actual GetDetails tuple direction with a non-ES current context."""
    return {
        "context": [context, {"menu": [29, 59], "exit": 1}],
        "mappings": [
            [
                ["/dev/input/event83", "evmapy", "evmapy.mapping", "stock"],
                [{"139": "menu", "174": "exit"}, {"139": "menu", "174": "exit"}],
            ]
        ],
    }


def test_actual_key_association_allows_current_non_es_context() -> None:
    """Kernel union is not required to look like default ES SPACE behavior."""
    assert output_admitted(details(), "/dev/input/event83", {"1": [139, 174], "2": []})


def test_mapped_action_absent_in_current_context_preserves_stock_noop() -> None:
    """Do not reinterpret stock's intentionally unavailable action as raw delivery."""
    actual = details("xemu")
    actual["context"] = ["xemu", {"exit": [29, 56, 1]}]
    assert output_admitted(actual, "/dev/input/event83", {"1": [139, 174], "2": []})


def test_pending_device_admission_does_not_become_ready() -> None:
    """An unrelated successfully mapped device cannot admit the owned target."""
    assert not output_admitted(details(), "/dev/input/event84", {"1": [139], "2": []})


@pytest.mark.parametrize(
    "configured",
    [{"1": [103], "2": []}, {"1": [139], "2": [0, 1, 8]}, {"1": [], "2": [0, 1]}],
)
def test_unowned_ignored_seat_still_refuses_unmapped_or_relative_output(
    configured: dict[str, list[int]],
) -> None:
    """Only the precisely root-bound owned wrapper repairs stock's original drop."""
    with pytest.raises(RuntimeError, match="no implemented ignored-seat delivery"):
        output_admitted(details(), "/dev/input/event83", configured)


def test_unused_advertised_kernel_bits_are_not_configuration_loss() -> None:
    """Only the actual stock Source-derived configuration requests delivery."""
    actual = details()
    actual["kernel_capabilities"] = {"1": list(range(768)), "2": [0, 1, 8]}
    assert output_admitted(actual, "/dev/input/event83", {"1": [139], "2": []})


@pytest.mark.parametrize(
    "actual",
    [
        {},
        {"context": ["xemu", {}], "mappings": [[[], []]]},
        {"context": ["xemu", {}], "mappings": [[["/dev/input/event83"], [{}, []]]]},
    ],
)
def test_malformed_actual_admission_is_fatal_not_pending(
    actual: dict[str, object],
) -> None:
    """Protocol failure is never retried as ordinary asynchronous ADD latency."""
    with pytest.raises(ValueError, match="Stock shortcut"):
        output_admitted(actual, "/dev/input/event83", {"1": [139], "2": []})


@pytest.mark.parametrize(
    "configured",
    [{"1": [103], "2": []}, {"1": [139], "2": [0, 1, 8]}, {"1": [], "2": [0, 1]}],
)
def test_bound_ordinary_route_requires_actual_stock_loop_membership(
    configured: dict[str, list[int]],
) -> None:
    """Association-empty loops are valid only on the exact root-authorized union."""
    actual = details()
    actual["mappings"] = [[["/dev/input/event83", "evmapy"], [{}, {}]]]
    route = {"phase": "running", "node": "/dev/input/event83", "events": configured}
    assert output_admitted(actual, "/dev/input/event83", configured, ordinary=route)
    actual["mappings"] = []
    assert not output_admitted(actual, "/dev/input/event83", configured, ordinary=route)


@pytest.mark.parametrize(
    "route",
    [
        None,
        {},
        {
            "phase": "stopped",
            "node": "/dev/input/event83",
            "events": {"1": [103], "2": []},
        },
        {
            "phase": "running",
            "node": "/dev/input/event84",
            "events": {"1": [103], "2": []},
        },
        {
            "phase": "running",
            "node": "/dev/input/event83",
            "events": {"1": [104], "2": []},
        },
    ],
)
def test_foreign_stale_or_different_union_route_cannot_admit_raw_output(
    route: dict[str, object] | None,
) -> None:
    """Never infer this route's applicability from a sibling's successful mapping."""
    with pytest.raises(RuntimeError, match="no implemented ignored-seat delivery"):
        output_admitted(
            details(), "/dev/input/event83", {"1": [103], "2": []}, ordinary=route
        )
