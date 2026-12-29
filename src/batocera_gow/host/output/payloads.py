"""Discover exact owned generation payloads without mutation or selection changes."""

from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.output.payload_contracts import (
    PAYLOAD_CONTRACTS,
    RETIREMENT_INTENT,
    standalone_disposition,
    standalone_mode,
)
from batocera_gow.host.output.payload_records import (
    attempt_boundary,
    availability_record,
    retirement_payloads,
)
from batocera_gow.host.output.records import read_record


class PayloadInventory:
    """Read owned attempts and allowlisted payload names beneath one output root."""

    def __init__(self, output: Path) -> None:
        """Borrow the exact immutable output path; allocate no filesystem state."""
        self.output = output

    def owned_attempt(self, directory: Path) -> bool:
        """Admit only original attempt markers, never name-only ownership."""
        if (
            not attempt_boundary(self.output, directory)
            or directory.is_symlink()
            or not directory.is_dir()
        ):
            return False
        marker_path = directory / ".build-owner.json"
        if marker_path.is_symlink() or not marker_path.is_file():
            return False
        try:
            marker = read_record(marker_path)
        except (OSError, ValueError):
            return False
        return type(marker.get("schema")) is int and marker == {
            "schema": 1,
            "owner": "batocera-gow-build",
            "attempt": directory.name,
        }

    def discover(self) -> tuple[dict[Path, str], dict[Path, str]]:
        """Identify exact generated names using ownership markers or old manifests."""
        candidates: dict[Path, str] = {}
        refused: dict[Path, str] = {}
        directories = [
            (self.output, False),
            *(
                (path, True)
                for path in self.output.iterdir()
                if self.owned_attempt(path)
            ),
        ]
        for base, owned in directories:
            standalone = (
                {
                    self.output / name
                    for name in retirement_payloads(
                        self.output, base / RETIREMENT_INTENT, outcomes=False
                    )
                }
                if owned
                else set()
            )
            for child in base.iterdir():
                if owned and standalone_mode(child.name) is not None:
                    standalone.add(child)
                else:
                    found, protected = self._generation_payloads(child, owned=owned)
                    candidates.update(found)
                    refused.update(protected)
            for path in sorted(standalone):
                disposition = standalone_disposition(path)
                if disposition in ("absent", "intermediate"):
                    candidates[path] = disposition
                else:
                    refused[path] = disposition
        return candidates, refused

    @staticmethod
    def _legacy_owned(path: Path, key: str) -> bool:
        if path.is_symlink():
            return False
        try:
            value = read_record(path).get(key)
        except (OSError, ValueError):
            return False
        return type(value) is int and value >= 0

    @staticmethod
    def _generation_payloads(
        directory: Path,
        *,
        owned: bool,
    ) -> tuple[dict[Path, str], dict[Path, str]]:
        contract = next(
            (item for item in PAYLOAD_CONTRACTS if directory.name.startswith(item[0])),
            None,
        )
        if contract is None:
            return {}, {}
        if directory.is_symlink():
            return {}, {directory: "symlink-preserved"}
        if not directory.is_dir():
            return {}, {}
        _prefix, names, record, key = contract
        recognized = owned or PayloadInventory._legacy_owned(directory / record, key)
        candidates: dict[Path, str] = {}
        refused: dict[Path, str] = {}
        for name in names:
            path = directory / name
            if not path.exists() and not path.is_symlink():
                if recognized:
                    candidates[path] = "absent"
                continue
            if not recognized:
                refused[path] = "unproven-ownership"
            elif path.is_symlink():
                refused[path] = "symlink-preserved"
            elif path.is_dir() and not owned:
                refused[path] = "legacy-extraction-ownership-unknown"
            else:
                candidates[path] = (
                    "final"
                    if name in ("final-root.tar", "project.tar")
                    else "intermediate"
                )
        return candidates, refused

    def availability_targets(
        self,
        candidates: Mapping[Path, str],
        refused: dict[Path, str],
    ) -> list[Path]:
        """Select availability records without adopting unknown metadata."""
        targets: list[Path] = []
        for parent in {path.parent for path in candidates}:
            if parent == self.output or parent.is_symlink() or not parent.is_dir():
                continue
            target = parent / "artifact-availability.json"
            if target.is_symlink():
                refused[target] = "symlink-preserved"
            elif target.exists() and not availability_record(target):
                refused[target] = "unproven-availability-record"
            else:
                targets.append(target)
        return targets
