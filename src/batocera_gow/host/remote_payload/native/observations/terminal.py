"""Bounded native terminal observation."""

import os
import re
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.common.files import identity
from batocera_gow.common.records import (
    NativeError,
    record,
    text,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
)


def _legacy_retired_publication(
    state: OwnedState,
    pin: dict[str, object],
    observed: dict[str, object],
    inspection: dict[str, object],
    home: int,
) -> bool:
    """Prove whole-udev path absence through the unchanged owned home."""
    if record(observed.get("terminal_lifecycle")).get("container") != "absent":
        msg = "Legacy publication retirement requires container absence"
        raise NativeError(msg)
    inspection["operation"] = "owned-home-recheck"
    checked = state.checked(pin)
    try:
        if identity(os.fstat(home)) != identity(os.fstat(checked)):
            msg = "Legacy terminal home changed"
            raise NativeError(msg)
        inspection["home_rechecked"] = True
        try:
            os.stat("udev", dir_fd=checked, follow_symlinks=False)
        except FileNotFoundError:
            inspection["metadata_absence"] = {
                "publication": "retired-udev",
                "parent": inspection["observed_home"],
            }
            return True
    finally:
        os.close(checked)
    msg = "Legacy terminal publication reappeared"
    raise NativeError(msg)


def _legacy_terminal_metadata(
    state: OwnedState,
    pin: dict[str, object],
    observed: dict[str, object],
    inspection: dict[str, object],
    metadata: str,
) -> bool:
    """Keep live-directory identity strict; recognize Wolf's whole-tree teardown."""
    with ExitStack() as handles:
        inspection["operation"] = "owned-home"
        inspection["expected_home"] = pin.get("home")
        home = state.checked(pin)
        handles.callback(os.close, home)
        inspection["observed_home"] = identity(os.fstat(home))
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        inspection["operation"] = "udev-directory-open"
        try:
            udev = os.open("udev", flags, dir_fd=home)
        except FileNotFoundError:
            return _legacy_retired_publication(
                state=state,
                pin=pin,
                observed=observed,
                inspection=inspection,
                home=home,
            )
        handles.callback(os.close, udev)
        inspection["operation"] = "metadata-directory-open"
        # DATA alone disappearing lacks an original udev-parent pin.
        directory = os.open("data", flags, dir_fd=udev)
        handles.callback(os.close, directory)
        inspection["operation"] = "metadata-directory-identity"
        receipt = record(observed.get("receipt"))
        removal = record(record(receipt.get("removals")).get("final"))
        expected = removal.get("metadata_directory")
        inspection["expected_metadata_directory"] = expected
        actual = identity(os.fstat(directory))
        inspection["observed_metadata_directory"] = actual
        if actual != expected:
            msg = "Legacy terminal metadata directory changed"
            raise NativeError(msg)
        inspection["operation"] = "metadata-entry-stat"
        try:
            os.stat(metadata, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return True
        else:
            return False


def _legacy_terminal_source(observed: dict[str, object]) -> tuple[str, int]:
    """Validate the independently retained final device before kernel queries."""
    receipt = record(observed.get("receipt"))
    final = record(record(receipt.get("preparation")).get("final"))
    name = text(record(final.get("source")).get("sysname"))
    devt = final.get("devt")
    if re.fullmatch(r"input[0-9]+", name) is None or type(devt) is not int:
        msg = "Invalid legacy terminal kernel pin"
        raise NativeError(msg)
    return name, devt


def legacy_terminal_kernel(
    *, state: OwnedState, pin: dict[str, object], observed: dict[str, object]
) -> None:
    """Join the same publication, retaining only actually reached failure facts."""
    inspection: dict[str, object] = {"operation": "source-pin"}
    observed["terminal_kernel_inspection"] = inspection
    try:
        name, devt = _legacy_terminal_source(observed)
        metadata = f"c{os.major(devt)}:{os.minor(devt)}"
        metadata_absent = _legacy_terminal_metadata(
            state=state,
            pin=pin,
            observed=observed,
            inspection=inspection,
            metadata=metadata,
        )
        inspection["operation"] = "sysfs-observation"
        try:
            os.lstat(Path("/sys/devices/virtual/input") / name)
        except FileNotFoundError:
            sysfs_absent = True
        else:
            sysfs_absent = False
        observed["terminal_kernel"] = {
            "sysname": name,
            "devt": devt,
            "sysfs_absent": sysfs_absent,
            "metadata_absent": metadata_absent,
        }
        inspection["operation"] = "complete"
    except (NativeError, OSError, ValueError) as error:
        inspection["exception_class"] = type(error).__name__
        inspection["errno"] = error.errno if isinstance(error, OSError) else None
        raise
