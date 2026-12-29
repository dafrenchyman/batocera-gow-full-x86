"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import pytest

import batocera_gow.runtime.input.sources as input_sources
from tests.integration.local.runtime.input.acquisition.fixtures import (
    AcquisitionEnvironment,
)


@pytest.mark.parametrize("name", ["../input7", "input7/event9", "inputx", "input7\n"])
def test_kernel_identity_rejects_noncanonical_names_before_filesystem_access(
    acquisition: AcquisitionEnvironment, name: str
) -> None:
    """Kernel names cannot escape or broaden the confined input identity lookup."""
    with pytest.raises(RuntimeError, match="invalid kernel input identity"):
        input_sources.device_identity(name)
    assert acquisition.nodes == []


@pytest.mark.parametrize("layout", ["empty", "ambiguous", "parent-link", "event-link"])
def test_kernel_identity_refuses_missing_ambiguous_or_escaped_event_trees(
    acquisition: AcquisitionEnvironment, layout: str
) -> None:
    """Directory names alone do not authorize symlink targets or multiple events."""
    parent = acquisition.event.parent
    if layout == "empty":
        (acquisition.event / "dev").unlink()
        acquisition.event.rmdir()
    elif layout == "ambiguous":
        (parent / "event10").mkdir()
    else:
        target = acquisition.root / "foreign"
        if layout == "parent-link":
            parent.rename(target)
            parent.symlink_to(target, target_is_directory=True)
        else:
            acquisition.event.rename(target)
            acquisition.event.symlink_to(target, target_is_directory=True)
    with pytest.raises(RuntimeError, match=r"expected one|unexpected kernel"):
        input_sources.device_identity("input7")
    assert acquisition.nodes == []


@pytest.mark.parametrize("number", ["13", "13:73:4", "-1:73", "13: 73", "13:73\nextra"])
def test_kernel_identity_refuses_malformed_character_device_numbers(
    acquisition: AcquisitionEnvironment, number: str
) -> None:
    """Malformed sysfs data cannot select a device node."""
    (acquisition.event / "dev").write_text(number, encoding="utf-8")
    with pytest.raises(RuntimeError, match="invalid kernel character device number"):
        input_sources.device_identity("input7")
    assert acquisition.nodes == []
