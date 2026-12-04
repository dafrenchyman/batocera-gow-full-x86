"""Exercise the fixed suite controller grammar without creating kernel devices."""

import pytest

from batocera_gow.runtime.native_gamepad import PadEdges


class Writer:
    """Record observable evdev writes and synchronization boundaries."""

    def __init__(self) -> None:
        """Start an empty fixed-pad transcript."""
        self.events: list[tuple[int, int, int]] = []

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Record one pad edge."""
        self.events.append((etype, code, value))

    def syn(self) -> None:
        """Record a pad synchronization boundary."""
        self.events.append((0, 0, 0))


def test_guide_chord_release_is_reverse_source_order_and_neutral_once() -> None:
    """Withdrawal releases only held buttons, in reverse order, then axes."""
    writer = Writer()
    edges = PadEdges(writer=writer, buttons=[304, 315, 316], axes=[0], hats=[16])
    edges.edge(kind=1, code=316, value=1)
    edges.edge(kind=1, code=315, value=1)
    edges.edge(kind=3, code=0, value=12000)
    edges.neutral()
    edges.neutral()
    assert writer.events == [
        (1, 316, 1),
        (1, 315, 1),
        (3, 0, 12000),
        (1, 315, 0),
        (1, 316, 0),
        (3, 0, 0),
        (0, 0, 0),
        (0, 0, 0),
    ]
    assert edges.held == {}


@pytest.mark.parametrize(
    ("kind", "code", "value"),
    [(1, 1, 1), (1, 304, 2), (3, 0, 32768), (3, 16, 2), (2, 0, 1), (True, 304, 1)],
)
def test_pad_refuses_unshipped_codes_repeats_and_axis_overflow(
    kind: int, code: int, value: int
) -> None:
    """Requests cannot broaden the fixed kernel capabilities or inject repeats."""
    writer = Writer()
    edges = PadEdges(writer=writer, buttons=[304, 315, 316], axes=[0], hats=[16])
    with pytest.raises(ValueError, match="Invalid fixed suite pad edge"):
        edges.edge(kind=kind, code=code, value=value)
    assert writer.events == []


def test_duplicate_press_and_unmatched_release_refuse_without_output() -> None:
    """A client cannot turn an edge into duplicate ordinary forwarding."""
    writer = Writer()
    edges = PadEdges(writer=writer, buttons=[304], axes=[], hats=[])
    edges.edge(kind=1, code=304, value=1)
    with pytest.raises(ValueError, match="Invalid fixed suite pad edge"):
        edges.edge(kind=1, code=304, value=1)
    edges.edge(kind=1, code=304, value=0)
    with pytest.raises(ValueError, match="Invalid fixed suite pad edge"):
        edges.edge(kind=1, code=304, value=0)
    assert writer.events == [(1, 304, 1), (1, 304, 0)]


@pytest.mark.parametrize("operation", ["press", "release", "neutral", "syn"])
def test_writer_failure_propagates_without_losing_owned_holds(operation: str) -> None:
    """Failed output retains the holds needed for a later withdrawal."""

    class FailingWriter(Writer):
        fail_write = False
        fail_syn = False

        def write(self, etype: int, code: int, value: int, /) -> None:
            if self.fail_write:
                raise BrokenPipeError
            super().write(etype, code, value)

        def syn(self) -> None:
            if self.fail_syn:
                raise BrokenPipeError
            super().syn()

    writer = FailingWriter()
    edges = PadEdges(writer=writer, buttons=[304], axes=[], hats=[])
    if operation != "press":
        edges.edge(kind=1, code=304, value=1)
    writer.fail_write = operation != "syn"
    writer.fail_syn = operation == "syn"
    if operation in {"neutral", "syn"}:
        with pytest.raises(BrokenPipeError):
            edges.neutral()
    else:
        with pytest.raises(BrokenPipeError):
            edges.edge(kind=1, code=304, value=int(operation == "press"))
    assert edges.held == ({} if operation == "press" else {(1, 304): 1})
    writer.fail_write = writer.fail_syn = False
    edges.neutral()
    assert edges.held == {}
    expected = [] if operation == "press" else [(1, 304, 1)]
    if operation == "syn":
        expected.append((1, 304, 0))
    if operation != "press":
        expected.append((1, 304, 0))
    assert writer.events == [*expected, (0, 0, 0)]
