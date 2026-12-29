"""Literal content roots and observed read-only mount admission."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from batocera_gow.runtime.emulators.media.catalog import (
    CatalogError,
    object_record,
    text,
)
from batocera_gow.runtime.emulators.media.models import MediaError

ROMS_DESTINATION = "/home/retro/userdata/roms"
BIOS_DESTINATION = "/home/retro/userdata/bios"


@dataclass(frozen=True)
class EffectiveMount:
    """One Docker-inspected mount, with RW represented by writable."""

    source: str
    destination: str
    writable: bool
    kind: str = "bind"

    @classmethod
    def from_docker(cls, value: object) -> "EffectiveMount":
        """Validate a single Docker inspect Mounts item, failing closed."""
        try:
            record = object_record(value)
            if type(record.get("RW")) is not bool:
                msg = "Invalid effective mount writable observation"
                raise MediaError(msg)
            return cls(
                text(record.get("Source")),
                text(record.get("Destination")),
                record.get("RW") is True,
                text(record.get("Type")),
            )
        except CatalogError as error:
            msg = "Invalid effective mount inspection"
            raise MediaError(msg) from error


@dataclass(frozen=True)
class ContentRoots:
    """Docker-host paths, never implicitly paths on the coordinator machine."""

    roms: str
    bios: str

    def __post_init__(self) -> None:
        """Require literal Docker-host paths; never expand or inspect host media."""
        for source in (self.roms, self.bios):
            path = PurePosixPath(source)
            if (
                not source.startswith("/")
                or str(path) != source
                or ".." in path.parts
                or any(ord(char) < ord(" ") or char in ":$" for char in source)
            ):
                msg = "Content source must be a literal absolute Docker-host path"
                raise MediaError(msg)

    @classmethod
    def from_environment(cls, values: Mapping[str, str]) -> "ContentRoots":
        """Resolve explicitly supplied environment values, without dotenv or I/O.

        Raises:
            MediaError: If either required source is missing or not a literal path.
        """
        return cls(
            values.get("BATOCERA_GOW_ROMS_ROOT", ""),
            values.get("BATOCERA_GOW_BIOS_ROOT", ""),
        )

    def wolf_mounts(self) -> list[str]:
        """Build Wolf test-app binds with fixed read-only destinations."""
        return [
            f"{self.roms}:{ROMS_DESTINATION}:ro",
            f"{self.bios}:{BIOS_DESTINATION}:ro",
        ]

    def validate_mounts(self, mounts: Sequence[EffectiveMount]) -> None:
        """Require unique inspected read-only content binds matching configuration.

        Args:
            mounts: Complete effective Docker mount observations, not desired TOML.

        Raises:
            MediaError: If evidence is missing, duplicated, writable or mismatched.
        """
        if len({mount.destination for mount in mounts}) != len(mounts):
            msg = "Duplicate effective mount destination"
            raise MediaError(msg)
        for source, destination in (
            (self.roms, ROMS_DESTINATION),
            (self.bios, BIOS_DESTINATION),
        ):
            matches = [mount for mount in mounts if mount.destination == destination]
            if (
                len(matches) != 1
                or matches[0].source != source
                or matches[0].writable is not False
                or matches[0].kind != "bind"
            ):
                msg = "Effective content mount mismatch"
                raise MediaError(msg)
            if any(
                PurePosixPath(mount.destination).is_relative_to(destination)
                and mount.destination != destination
                for mount in mounts
            ):
                msg = "Nested mount shadows selected content"
                raise MediaError(msg)
