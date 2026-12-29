"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import errno
import fcntl
import os
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pytest

import batocera_gow.runtime.input.sources as input_sources
from tests.integration.local.runtime.input.acquisition.fixtures import (
    AcquisitionEnvironment,
    assert_closed,
)

if TYPE_CHECKING:
    import array


@pytest.mark.parametrize("race", ["creator", "device", "process", "ioctl"])
def test_acquisition_rechecks_ownership_before_reading_or_advertising_events(
    acquisition: AcquisitionEnvironment, race: str
) -> None:
    """A stale creator, kernel identity or process cannot become an admitted source."""
    acquisition.label = b"batocera hotkeys"
    expected: type[Exception] = RuntimeError
    if race == "creator":
        acquisition.kernel_name = "input8"
    elif race == "device":

        def change_device() -> None:
            (acquisition.event / "dev").write_text("13:74\n", encoding="utf-8")

        acquisition.after_open = change_device
    elif race == "process":

        def revoke() -> None:
            acquisition.process.start += 1

        acquisition.after_open = revoke
        expected = ProcessLookupError
    else:
        acquisition.ioctl_error = errno.EIO
        expected = OSError
    creator = os.dup(acquisition.creator)
    with pytest.raises(expected):
        input_sources.Source(
            acquisition.process, (19, creator), "input7", 42, publish_shortcuts=False
        )
    assert_closed([creator, *acquisition.nodes[0].opened])
    assert not acquisition.nodes[0].path.exists()
    assert acquisition.notifications == []
    assert list(acquisition.records.iterdir()) == []


@pytest.mark.parametrize(
    "mismatch", ["regular-fd", "device-number", "new-creator", "old-creator", "event"]
)
def test_validation_refuses_disagreeing_descriptors_and_closes_each_new_duplicate(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
    mismatch: str,
) -> None:
    """Both creator pins and the event device must still identify one kernel source."""
    source = acquisition.source()
    try:
        if mismatch == "regular-fd":
            acquisition.duplicate_from = os.open(acquisition.cmdline, os.O_RDONLY)
        elif mismatch == "device-number":
            original_path = acquisition.path

            def path(value: str | os.PathLike[str]) -> Path:
                return (
                    Path("/dev/zero")
                    if str(value) == "/dev/uinput"
                    else original_path(value)
                )

            monkeypatch.setattr(input_sources, "Path", path)
        elif mismatch in ("new-creator", "old-creator"):
            original_ioctl = acquisition.ioctl

            def ioctl(
                descriptor: int,
                request: int,
                data: "bytearray | array.array[int]",
                mutate: Literal[True],
            ) -> int:
                result = original_ioctl(descriptor, request, data, mutate)
                changed = descriptor == source.creator
                if changed == (mismatch == "old-creator") and isinstance(
                    data, bytearray
                ):
                    data[:7] = b"input8\0"
                return result

            monkeypatch.setattr(fcntl, "ioctl", ioctl)
        else:
            (acquisition.event / "dev").write_text("13:74\n", encoding="utf-8")
        assert not source.valid()
        assert_closed(acquisition.duplicates)
        assert source.creator is not None
        os.fstat(source.creator)
    finally:
        source.close()
        if acquisition.duplicate_from is not None:
            os.close(acquisition.duplicate_from)
    assert not acquisition.nodes[0].path.exists()


@pytest.mark.parametrize("boundary", ["ioctl", "descriptor-transfer"])
@pytest.mark.parametrize(
    "error", [errno.ENOENT, errno.ENODEV, errno.EBADF, errno.ESRCH, errno.EINVAL]
)
def test_expected_kernel_revocations_are_invalid_sources_not_broker_failures(
    acquisition: AcquisitionEnvironment, error: int, boundary: str
) -> None:
    """The documented disappearance errors revoke a source without escaping."""
    source = acquisition.source()
    try:
        if boundary == "ioctl":
            acquisition.ioctl_error = error
        else:
            acquisition.duplicate_error = error
        assert not source.valid()
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


@pytest.mark.parametrize("boundary", ["ioctl", "descriptor-transfer"])
def test_unexpected_kernel_errors_escape_but_do_not_leak_validation_duplicates(
    acquisition: AcquisitionEnvironment, boundary: str
) -> None:
    """Permission failures remain actionable instead of being hidden as revocation."""
    source = acquisition.source()
    try:
        if boundary == "ioctl":
            acquisition.ioctl_error = errno.EPERM
        else:
            acquisition.duplicate_error = errno.EPERM
        with pytest.raises(
            OSError, match=r"kernel ioctl refused|Operation not permitted"
        ) as caught:
            source.valid()
        assert caught.value.errno == errno.EPERM
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


@pytest.mark.parametrize("revocation", ["process", "duplicate", "probe-command"])
def test_process_and_probe_revocation_prevent_descriptor_admission(
    acquisition: AcquisitionEnvironment, revocation: str
) -> None:
    """A stale process, lost descriptor or replaced probe command loses authority."""
    source = acquisition.source(suite=True)
    try:
        if revocation == "process":
            acquisition.process.start += 1
        elif revocation == "duplicate":
            acquisition.duplicate_error = errno.ESRCH
        else:
            acquisition.cmdline.write_bytes(
                b"/usr/bin/python3\0private-unrelated-task\0"
            )
        assert not source.valid()
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


def test_descriptor_transfer_race_closes_the_new_pin_before_refusing_source(
    acquisition: AcquisitionEnvironment,
) -> None:
    """A process identity change inside pidfd_getfd cannot leak its returned FD."""
    source = acquisition.source()

    def revoke() -> None:
        acquisition.process.start += 1

    acquisition.after_duplicate = revoke
    try:
        assert not source.valid()
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


def test_reacquiring_a_closed_source_refuses_without_allocating_an_event_node(
    acquisition: AcquisitionEnvironment,
) -> None:
    """Creator ownership is not resurrected after explicit teardown."""
    source = acquisition.source()
    source.close()
    with pytest.raises(RuntimeError, match="creator was already closed"):
        source.acquire(42, suite=False, publish_shortcuts=False)
    assert len(acquisition.nodes) == 1
    assert not acquisition.nodes[0].path.exists()
