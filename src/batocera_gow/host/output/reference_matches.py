"""Match reference aliases without granting deletion or changing candidate keys."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.host.output.descriptor_pins import validate_descriptor_pins
from batocera_gow.host.output.visibility import (
    ReferenceVisibilityError,
    visibility_error,
)


def _related(first: Path, second: Path) -> bool:
    return first.is_relative_to(second) or second.is_relative_to(first)


class ReferenceMatches:
    """Resolve reference aliases without changing deletion candidate identities."""

    def __init__(
        self,
        root: Path,
        candidates: Sequence[Path],
        *,
        retention_pins: Sequence[Mapping[str, object]] = (),
    ) -> None:
        """Resolve candidate aliases and keep the caller's original path keys."""
        self.output = (root / "output").resolve()
        self._output_ancestors = frozenset(self.output.parents)
        self.candidates = {
            candidate: (
                candidate if candidate.is_absolute() else root / candidate
            ).resolve()
            for candidate in candidates
        }
        self.protected: dict[Path, str] = {}
        self._resolved_references: dict[Path, Path] = {}
        self._reference_matches: dict[tuple[str, bool, bool], tuple[Path, ...]] = {}
        self.retention_pins = retention_pins
        self.visibility_events: list[dict[str, object]] = []
        self.process: Path | None = None

    def ignores_descriptor(
        self, process: Path, descriptor: Path, reference: str
    ) -> bool:
        """Exempt only a freshly revalidated exact known-own retention handle."""
        for pin in self.retention_pins:
            if (
                str(pin["descriptor"]) != descriptor.name
                or pin["reference"] != reference
                # A task may unshare its FD table. Matching number/path/inode
                # does not prove the leader's open file description, even for
                # this process's own threads. Without that proof, protect it.
                or str(pin["pid"]) != process.name
            ):
                continue
            validate_descriptor_pins((pin,))
            actual = descriptor.stat()
            if actual.st_dev != pin["device"] or actual.st_ino != pin["inode"]:
                operation = "retention descriptor visibility"
                raise ReferenceVisibilityError(operation)
            return True
        return False

    def add_descriptor(self, process: Path, descriptor: Path, reference: str) -> None:
        """Match an actual open handle and its canonical kernel pathname."""
        if not self.ignores_descriptor(
            process=process, descriptor=descriptor, reference=reference
        ):
            self.add(
                raw=reference,
                reason=f"process {process.name} open file",
                canonical=True,
            )

    def add(
        self, raw: str, reason: str, *, broad: bool = False, canonical: bool = False
    ) -> None:
        """Match aliases, excluding incidental roots/cwds above project output."""
        if raw.endswith(" (deleted)"):
            raw = raw.removesuffix(" (deleted)")
        if not raw.startswith("/"):
            return
        key = (raw, broad, canonical)
        targets = self._reference_matches.get(key)
        if targets is None:
            targets = self._targets(raw, broad=broad, canonical=canonical)
            self._reference_matches[key] = targets
        for candidate in targets:
            self.protected.setdefault(candidate, reason)

    def _targets(self, raw: str, *, broad: bool, canonical: bool) -> tuple[Path, ...]:
        reference = Path(raw)
        # Kernel d_path output already follows symlinks. Resolving it again
        # touches unrelated filesystems, including unavailable network mounts.
        # User-supplied Docker and command paths still need alias resolution.
        if not canonical:
            resolved_reference = self._resolved_references.get(reference)
            if resolved_reference is None:
                try:
                    resolved_reference = reference.resolve()
                except OSError as error:
                    operation = "reference path visibility"
                    raise visibility_error(operation, error) from error
                self._resolved_references[reference] = resolved_reference
            reference = resolved_reference
        # Every process has a root and usually a checkout cwd. Neither says that
        # it is using every output. An output directory itself does count.
        if not broad and reference in self._output_ancestors:
            return ()
        return tuple(
            candidate
            for candidate, resolved in self.candidates.items()
            if _related(reference, resolved)
        )
