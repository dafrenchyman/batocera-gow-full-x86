"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import os

import pytest

import batocera_gow.runtime.input.sources as input_sources
from tests.integration.local.runtime.input.acquisition.fixtures import (
    AcquisitionEnvironment,
    assert_closed,
)


@pytest.mark.parametrize("owned_node", [False, True])
def test_shortcut_acquisition_retains_reader_and_keeps_private_pins_out_of_summary(
    acquisition: AcquisitionEnvironment, *, owned_node: bool
) -> None:
    """Ordinary devices retain readable data but receive no invented classification."""
    acquisition.created = owned_node
    source = acquisition.source()
    try:
        assert source.valid()
        assert source.reader is not None
        assert source.creator is not None
        assert os.read(source.reader, 64) == b"unconsumed-event-data"
        assert source.summary() == {
            "sysname": "input7",
            "name": "ordinary controller",
            "node": str(acquisition.root / "dev/input/event9"),
            "source_pid": os.getpid(),
            "role": "shortcut",
        }
        assert list(acquisition.records.iterdir()) == []
        assert acquisition.notifications == []
        assert_closed(acquisition.duplicates)
        transferred = [source.creator, source.reader]
    finally:
        source.close()
    assert_closed(transferred)
    assert acquisition.nodes[0].path.exists() is not owned_node
    assert not source.valid()
    os.fstat(acquisition.creator)
    assert acquisition.process.valid()


@pytest.mark.parametrize(
    ("publish_shortcuts", "keys", "published"),
    [
        (False, (139,), False),
        (True, (), False),
        (True, (0,), False),
        (True, (1,), True),
        (True, (139,), True),
        (True, (255,), True),
        (True, (256,), False),
        (True, (316,), False),
    ],
)
def test_shortcut_publication_requires_legacy_policy_and_real_keyboard_keys(
    acquisition: AcquisitionEnvironment,
    *,
    publish_shortcuts: bool,
    keys: tuple[int, ...],
    published: bool,
) -> None:
    """Metadata capability dispatch neither consumes events nor classifies buttons."""
    acquisition.keyboard_codes = keys
    source = acquisition.source(publish_shortcuts=publish_shortcuts)
    record = acquisition.records / "c13:73"
    try:
        assert source.reader is not None
        assert os.read(source.reader, 64) == b"unconsumed-event-data"
        assert record.exists() is published
        assert source.summary().get("udev_properties") == (
            {"ID_INPUT": "1", "ID_INPUT_KEY": "1"} if published else None
        )
        assert [event["ACTION"] for event in acquisition.notifications] == (
            ["add"] if published else []
        )
    finally:
        source.close()
    assert not record.exists()
    assert not acquisition.nodes[0].path.exists()
    assert [event["ACTION"] for event in acquisition.notifications] == (
        ["add", "remove"] if published else []
    )


@pytest.mark.parametrize("failure", ["wrong-class", "borrowed-node"])
def test_legacy_keyboard_publication_refuses_unproved_class_or_node(
    acquisition: AcquisitionEnvironment, failure: str
) -> None:
    """A legacy opt-in cannot fabricate classification or adopt an existing node."""
    acquisition.keyboard_codes = (139,)
    if failure == "wrong-class":
        acquisition.classification = "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    else:
        acquisition.created = False
    with pytest.raises(RuntimeError):
        acquisition.source(publish_shortcuts=True)
    assert not list(acquisition.records.iterdir())
    assert not acquisition.notifications
    assert acquisition.nodes[0].path.exists() is (failure == "borrowed-node")
    assert_closed([*acquisition.nodes[0].opened, *acquisition.duplicates])


@pytest.mark.parametrize("suite", [False, True])
def test_owned_final_device_publishes_required_key_class_and_withdraws_it(
    acquisition: AcquisitionEnvironment, *, suite: bool
) -> None:
    """A final hotkey device publishes classifier-derived keys, not joystick flags."""
    acquisition.label = b"batocera hotkeys"
    source = acquisition.source(suite=suite, publish_shortcuts=True)
    record = acquisition.records / "c13:73"
    try:
        assert record.read_bytes() == b"E:ID_INPUT=1\nE:ID_INPUT_KEY=1\n"
        summary = source.summary()
        assert summary["role"] == "final"
        assert summary["udev_properties"] == {"ID_INPUT": "1", "ID_INPUT_KEY": "1"}
        assert summary["udev_classifier_path"] == "/usr/bin/udevadm"
        assert set(summary) == {
            "sysname",
            "name",
            "node",
            "source_pid",
            "role",
            "udev_properties",
            "udev_classifier_path",
        }
        assert acquisition.notifications[0]["ACTION"] == "add"
        assert acquisition.notifications[0]["DEVNAME"] == str(acquisition.nodes[0].path)
    finally:
        source.close()
    assert not record.exists()
    assert [event["ACTION"] for event in acquisition.notifications] == ["add", "remove"]
    assert not acquisition.nodes[0].path.exists()
    assert_closed(acquisition.duplicates)


def test_suite_gamepad_requires_full_identity_and_stock_joystick_class(
    acquisition: AcquisitionEnvironment,
) -> None:
    """The configured probe pad remains shortcut but gains actual parsed metadata."""
    acquisition.label = b"suite controller"
    acquisition.classification = "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    acquisition.keyboard_codes = (139,)
    source = acquisition.source(suite=True, publish_shortcuts=True)
    try:
        assert source.valid()
        assert source.summary()["role"] == "shortcut"
        assert source.summary()["udev_properties"] == {
            "ID_INPUT": "1",
            "ID_INPUT_JOYSTICK": "1",
        }
        assert (acquisition.records / "c13:73").read_bytes() == (
            b"E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n"
        )
    finally:
        source.close()
    assert list(acquisition.records.iterdir()) == []


def test_invalid_utf8_device_label_is_public_metadata_not_a_decode_failure(
    acquisition: AcquisitionEnvironment,
) -> None:
    """A kernel label is decoded safely without inventing final-device status."""
    acquisition.label = b"controller-\xff"
    source = acquisition.source()
    try:
        assert source.summary()["name"] == "controller-\ufffd"
        assert source.summary()["role"] == "shortcut"
        assert acquisition.notifications == []
    finally:
        source.close()


@pytest.mark.parametrize("shortcut", [False, True])
@pytest.mark.parametrize("failure", ["revoked", "notification"])
def test_publication_failure_rolls_back_node_reader_creator_and_metadata(
    acquisition: AcquisitionEnvironment, failure: str, *, shortcut: bool
) -> None:
    """No consumer-visible record survives a failed live check or advertisement."""
    acquisition.label = b"ordinary keyboard" if shortcut else b"batocera hotkeys"
    acquisition.keyboard_codes = (139,)
    expected: type[Exception] = RuntimeError
    if failure == "revoked":

        def revoke() -> None:
            acquisition.process.start += 1

        acquisition.after_classify = revoke
        expected = ProcessLookupError
    else:
        acquisition.failed_notification = "add"
    creator = os.dup(acquisition.creator)
    with pytest.raises(expected, match=r"ownership lost|fake-udev add failed"):
        input_sources.Source(
            acquisition.process,
            (19, creator),
            "input7",
            42,
            publish_shortcuts=shortcut,
        )
    assert not acquisition.nodes[0].path.exists()
    assert list(acquisition.records.iterdir()) == []
    assert_closed([creator, *acquisition.nodes[0].opened, *acquisition.duplicates])


@pytest.mark.parametrize("shortcut", [False, True])
def test_failed_withdrawal_still_revokes_source_and_closes_all_owned_resources(
    acquisition: AcquisitionEnvironment, *, shortcut: bool
) -> None:
    """Metadata withdrawal precedes node deletion even when notification fails."""
    acquisition.label = b"ordinary keyboard" if shortcut else b"batocera hotkeys"
    acquisition.keyboard_codes = (139,)
    source = acquisition.source(publish_shortcuts=shortcut)
    assert source.creator is not None
    assert source.reader is not None
    transferred = [source.creator, source.reader]
    boundary: list[tuple[bool, bool, bool]] = []

    def observe(action: str) -> None:
        assert action == "remove"
        for descriptor in transferred:
            os.fstat(descriptor)
        boundary.append(
            (
                source.valid(),
                acquisition.nodes[0].path.exists(),
                (acquisition.records / "c13:73").exists(),
            )
        )

    acquisition.on_notification = observe
    acquisition.failed_notification = "remove"
    try:
        with pytest.raises(RuntimeError, match="fake-udev remove failed"):
            source.close()
    finally:
        source.close()
    assert boundary == [(False, True, False)]
    assert not acquisition.nodes[0].path.exists()
    assert list(acquisition.records.iterdir()) == []
    assert_closed([*transferred, *acquisition.duplicates])


def test_missing_kernel_identity_closes_creator_before_any_node_allocation(
    acquisition: AcquisitionEnvironment,
) -> None:
    """An acquisition failure before reader creation still consumes its creator."""
    (acquisition.event / "dev").unlink()
    creator = os.dup(acquisition.creator)
    with pytest.raises(FileNotFoundError, match="dev"):
        input_sources.Source(
            acquisition.process, (19, creator), "input7", 42, publish_shortcuts=False
        )
    assert_closed([creator])
    assert acquisition.nodes == []
    assert acquisition.notifications == []


@pytest.mark.parametrize("mismatch", ["name", "bus", "vendor", "product", "version"])
def test_suite_lookalikes_do_not_acquire_publication(
    acquisition: AcquisitionEnvironment, mismatch: str
) -> None:
    """Matching a label alone, or only part of the numeric identity, is insufficient."""
    acquisition.label = b"suite controller"
    if mismatch == "name":
        acquisition.label = b"other controller"
    else:
        identity = list(acquisition.identity)
        identity[("bus", "vendor", "product", "version").index(mismatch)] += 1
        acquisition.identity = tuple(identity)
    source = acquisition.source(suite=True)
    try:
        assert source.valid()
        assert "udev_properties" not in source.summary()
        assert list(acquisition.records.iterdir()) == []
        assert acquisition.notifications == []
    finally:
        source.close()


@pytest.mark.parametrize("label", [b"batocera hotkeys", b"suite controller"])
def test_metadata_is_refused_for_borrowed_nodes_without_deleting_them(
    acquisition: AcquisitionEnvironment, label: bytes
) -> None:
    """A kernel-identified existing node is not adopted for metadata publication."""
    acquisition.label = label
    acquisition.created = False
    creator = os.dup(acquisition.creator)
    with pytest.raises(RuntimeError, match="preexisting input node"):
        input_sources.Source(
            acquisition.process,
            (19, creator),
            "input7",
            42,
            suite=True,
            publish_shortcuts=False,
        )
    node = acquisition.nodes[0]
    assert node.path.read_bytes() == b"unconsumed-event-data"
    assert_closed([creator, *node.opened])
    assert list(acquisition.records.iterdir()) == []
    assert acquisition.notifications == []


@pytest.mark.parametrize("suite", [False, True])
def test_wrong_stock_class_refuses_publication_and_closes_acquired_resources(
    acquisition: AcquisitionEnvironment, *, suite: bool
) -> None:
    """Final keyboards and suite pads cannot trade their required stock classes."""
    acquisition.label = b"suite controller" if suite else b"batocera hotkeys"
    acquisition.classification = (
        "ID_INPUT=1\nID_INPUT_KEY=1\n" if suite else "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    )
    creator = os.dup(acquisition.creator)
    with pytest.raises(RuntimeError, match="lacks required stock input classification"):
        input_sources.Source(
            acquisition.process,
            (19, creator),
            "input7",
            42,
            suite=suite,
            publish_shortcuts=False,
        )
    assert_closed([creator, *acquisition.nodes[0].opened, *acquisition.duplicates])
    assert not acquisition.nodes[0].path.exists()
    assert list(acquisition.records.iterdir()) == []
    assert acquisition.notifications == []
