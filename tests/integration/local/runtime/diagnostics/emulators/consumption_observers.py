"""Consumption observers."""

import os
import stat
from collections.abc import (
    Callable,
    Mapping,
)
from pathlib import (
    Path,
    PosixPath,
)
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.gamepad import (
        api as diagnostic_gamepad_api,
    )


class ClassifiedDevice:
    """Supply only explicit external udev classifications to the consumer."""

    def __init__(self, properties: dict[str, str]) -> None:
        """Keep each observation independent of the synthetic event-node path."""
        self.properties: Mapping[str, str] = properties


class Classifier:
    """Model the read-only udev lookup, without native libraries or device access."""

    def __init__(self, final: int, pad: int, *, keyboard: bool) -> None:
        """Configure the independently expected final and gamepad classifications."""
        self.final: int
        self.pad: int
        self.keyboard: bool
        self.final, self.pad, self.keyboard = final, pad, keyboard

    def from_device_number(
        self, context: object, kind: str, number: int
    ) -> ClassifiedDevice:
        """Classify only the two declared synthetic event-device numbers."""
        assert context == "local-udev-context"
        assert kind == "char"
        if number == self.final:
            return ClassifiedDevice(
                {
                    "ID_INPUT_KEYBOARD": "1" if self.keyboard else "0",
                    "PRIVATE_SERIAL": "private classifier detail",
                }
            )
        assert number == self.pad
        return ClassifiedDevice({"ID_INPUT_JOYSTICK": "1"})


class UdevObserver:
    """Expose the typed external lookup expected by the probe."""

    def __init__(self, devices: Classifier) -> None:
        """Borrow the declared classification table."""
        self.Devices: diagnostic_gamepad_api.UdevDevices = devices

    def Context(self) -> object:  # noqa: N802  # pyudev's external constructor name.
        """Return a distinct context token checked by the local lookup."""
        return "local-udev-context"


class ShortcutDeclaration:
    """Represent the external stock-generator shortcut declaration."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Stock API.
        """Declare an independently expected exit action, not observed JSON."""
        return {"name": "retroarch", "keys": {"exit": ["KEY_ESC"]}}


class LibretroDeclaration:
    """Expose only the external libretro-generator construction contract."""

    def LibretroGenerator(self) -> ShortcutDeclaration:  # noqa: N802  # Stock API.
        """Construct the immutable expected shortcut declaration."""
        return ShortcutDeclaration()


class StandaloneShortcutDeclaration:
    """Declare the unchanged standalone-emulator shortcut independently of JSON."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Stock API.
        """Require the ordinary standalone Alt+F4 exit context."""
        return {"name": "duckstation", "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]}}


class DuckstationDeclaration:
    """Represent stock firmware and shortcut declarations, not native behavior."""

    bios_lists: object = "fixture stock BIOS list"

    def find_bios(self, lists: object) -> Mapping[str, str]:
        """Declare recognized firmware without reading private BIOS files."""
        assert lists == self.bios_lists
        return {"Uni": "fixture-bios.bin"}

    def DuckstationGenerator(self) -> StandaloneShortcutDeclaration:  # noqa: N802  # Stock API.
        """Construct the independently expected standalone shortcut declaration."""
        return StandaloneShortcutDeclaration()


def local_input_view(
    routes: dict[str, Path], devices: dict[str, int], root_status: Path
) -> Callable[[str | os.PathLike[str]], PosixPath]:
    """Build an explicit synthetic procfs/device metadata view over real files.

    The child opens ordinary local files. Only their reported file kind/device
    and the status owner's UID are synthetic. These tests qualify consumer
    decisions, not kernel input, udev, stock configgen or native acceptance.
    """

    class LocalView(PosixPath):
        """Route selected external paths and model their declared metadata."""

        def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
            """Preserve real file metadata except declared synthetic event nodes."""
            info = super().stat(follow_symlinks=follow_symlinks)
            target = str(self)
            if str(self.parent).startswith("/proc/") and self.parent.name == "fd":
                target = str(self.readlink())
            if target not in devices:
                return info
            fields = list(info)
            fields[0] = stat.S_IFCHR | 0o600
            return os.stat_result(fields, {"st_rdev": devices[target]})

        def lstat(self) -> os.stat_result:
            """Supply root-controlled status metadata without requiring host chown."""
            info = super().lstat()
            if str(self) != str(root_status):
                return info
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)

    def view(value: str | os.PathLike[str]) -> PosixPath:
        path = Path(value)
        return LocalView(routes.get(str(path), path))

    return view
