"""Declared native parent support compilation and compatible export reuse."""

from pathlib import Path

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.builder.inventory.snapshot import compare_file
from batocera_gow.builder.stock.process import run
from batocera_gow.runtime.selection import ImageSelection


def compile_parent_pointer(destination: Path) -> None:
    """Compile only the declared native44 addition in the networkless builder.

    The staged source, public headers, notices and build instructions remain
    beside the library. SDK/compiler versions describe this actual build, not
    the unknown stock binary build identity.
    """
    # Parse the generated selection while packaging owns this staging tree.
    # Immutable root-owned runtime admission applies after installation.
    selection = ImageSelection.from_record(
        read_object(destination / "image-selection.json")
    )
    library = destination / "native-parent-input"
    if selection.display_backend != "stock-labwc":
        if library.exists():
            message = "Legacy runtime must not contain native parent-input additions"
            raise ValueError(message)
        return
    for name in (
        "parent-pointer.c",
        "build.sh",
        "NOTICE",
        "BUILDING",
        "COPYING.LGPL-2.1",
        "COPYING.GPL-2.0",
        "COPYING.wlroots",
    ):
        if not (library / name).is_file():
            message = "Native parent-input source/license input missing: " + name
            raise ValueError(message)
    run(["/bin/sh", library / "build.sh", library / "parent-pointer.so"])
    for name in ("parent-pointer.so", "build-info.txt"):
        (library / name).chmod(0o644)


def compile_parent_receiver(destination: Path) -> None:
    """Compile the installed actual Wayland consumer with the existing builder."""
    selection = ImageSelection.from_record(
        read_object(destination / "image-selection.json")
    )
    if selection.display_backend != "stock-labwc":
        return
    source = destination / "parent-input"
    for name in ("receiver.c", "build.sh"):
        if not (source / name).is_file() or (source / name).is_symlink():
            raise ValueError("Installed parent receiver build input missing: " + name)
    run(["/bin/sh", source / "build.sh", source / "native-receiver"])
    (source / "native-receiver").chmod(0o755)
    (source / "build-info.txt").chmod(0o644)


def reuse_parent_receiver(*, source: Path, destination: Path) -> None:
    """Admit the existing compiler export against staged source and SDK record."""
    installed = destination / "parent-input"
    for name in ("receiver.c", "build.sh", "PROJECT-LICENSE"):
        expected = installed / name
        if name == "PROJECT-LICENSE" and not expected.exists():
            expected = destination / "LICENSE"
        compare_file(expected, source / name)
    binary = source / "native-receiver"
    info = source / "build-info.txt"
    minimum_elf_bytes = 64
    if (
        binary.is_symlink()
        or not binary.is_file()
        or not minimum_elf_bytes <= binary.stat().st_size <= 16 * 1024 * 1024
    ):
        message = "parent receiver export has invalid ELF bounds"
        raise ValueError(message)
    with binary.open("rb") as stream:
        header = stream.read(20)
    if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
        message = "parent receiver export is not x86_64 ELF"
        raise ValueError(message)
    maximum_build_info_bytes = 16384
    if (
        info.is_symlink()
        or not info.is_file()
        or not 1 <= info.stat().st_size <= maximum_build_info_bytes
    ):
        message = "parent receiver export has invalid build-info bounds"
        raise ValueError(message)
    record = info.read_text(encoding="utf-8")
    for field in (
        "artifact=native-receiver",
        "compiler=cc (Debian 14.2.0-19) 14.2.0",
        "compiler_target=x86_64-linux-gnu",
        "wayland_client_sdk=1.23.1",
        "wayland_protocols=1.44",
    ):
        if field not in record.splitlines():
            message = "parent receiver export has incompatible build-info"
            raise ValueError(message)
    run(
        [
            "rsync",
            "-aHAX",
            "--numeric-ids",
            "--chown=0:0",
            "--chmod=a+rX,go-w",
            str(source) + "/",
            str(installed) + "/",
        ]
    )
