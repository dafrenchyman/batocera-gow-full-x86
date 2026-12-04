"""Declared image selections shared by build and stock runtime boundaries."""

import json
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class ImageSelection:
    """An explicitly supported release, CPU variant and display integration."""

    release: str
    cpu_variant: str
    display_backend: str

    def __post_init__(self) -> None:
        """Refuse unsupported combinations rather than guessing a display stack."""
        if (self.release, self.cpu_variant, self.display_backend) not in (
            ("43.1", "generic", "xwayland-openbox"),
            ("44", "v3", "stock-labwc"),
        ):
            message = "Unsupported packaged release/CPU/display selection"
            raise ValueError(message)

    @property
    def profile(self) -> str:
        """Return the selectable profile and immutable identity prefix."""
        return f"batocera-v{self.release}-{self.cpu_variant}"

    @property
    def python_minor(self) -> tuple[int, int]:
        """Return the actual stock interpreter ABI for this supported release."""
        return (3, 12) if self.release == "43.1" else (3, 14)

    def record(self) -> dict[str, str]:
        """Serialize only declared selection fields, independently of source bytes."""
        return asdict(self)

    @classmethod
    def from_record(cls, value: Mapping[str, object]) -> "ImageSelection":
        """Validate selection fields from generated configuration or build evidence."""
        fields = (
            value.get("release"),
            value.get("cpu_variant"),
            value.get("display_backend"),
        )
        if not all(isinstance(field, str) for field in fields):
            message = "Missing packaged release/CPU/display selection"
            raise ValueError(message)
        return cls(str(fields[0]), str(fields[1]), str(fields[2]))

    @classmethod
    def load(cls, path: Path) -> "ImageSelection":
        """Read immutable image configuration, refusing links and writable settings."""
        info = path.lstat()
        if (
            path.is_symlink()
            or not path.is_file()
            or info.st_uid != 0
            or info.st_mode & 0o022
        ):
            message = "Unsafe packaged image configuration"
            raise ValueError(message)
        value: object = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            message = "Invalid packaged image configuration"
            raise TypeError(message)
        return cls.from_record(value)

    def immutable_tag(self, build_id: str) -> str:
        """Name one build attempt without claiming source-content identity."""
        if re.fullmatch(r"[a-f0-9]{32}", build_id) is None:
            message = "Invalid build attempt identity"
            raise ValueError(message)
        return f"{self.profile}-build-{build_id}"


LEGACY_SELECTION = ImageSelection("43.1", "generic", "xwayland-openbox")


def profile_selection(profile: str) -> ImageSelection:
    """Resolve a named supported profile without filename or CPU-based inference."""
    profiles = {
        "batocera-v43.1-generic": ImageSelection("43.1", "generic", "xwayland-openbox"),
        "batocera-v44-v3": ImageSelection("44", "v3", "stock-labwc"),
    }
    try:
        return profiles[profile]
    except KeyError as error:
        message = "Unsupported build profile"
        raise ValueError(message) from error
