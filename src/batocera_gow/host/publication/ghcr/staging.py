"""Attempt-owned layer staging, borrowing one checkpoint and clock."""

from pathlib import Path
from typing import BinaryIO

from batocera_gow.host.publication.ghcr.checkpoint import Checkpoint
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.inputs import LayerInput
from batocera_gow.host.publication.ghcr.protocol import ResumeError, TerminalSpool
from batocera_gow.host.publication.ghcr.spool import (
    admit_capacity,
    prepare_layer,
    retire_layer,
    verify_layer,
)
from batocera_gow.host.remote_payload.json_data import text


class AttemptSpool:
    """Keep exact spool admission, retirement and borrowed terminal bytes together."""

    def __init__(  # noqa: PLR0913 - borrow the one checkpoint, clock and exact spool resources.
        self,
        *,
        directory: Path,
        checkpoint: Checkpoint,
        clock: RunClock,
        encoder: Path | None,
        lock_fd: int | None,
        prior_spool: TerminalSpool | None,
    ) -> None:
        """Borrow the attempt's sole checkpoint without copying its progress."""
        self.directory = directory
        self.checkpoint = checkpoint
        self.clock = clock
        self.encoder = encoder
        self.lock_fd = lock_fd
        self.prior_spool = prior_spool

    def local_work(self) -> None:
        """Keep local spool work inside the original absolute attempt deadline."""
        self.clock.check_settled()

    def stage(self, layer: LayerInput) -> BinaryIO:
        """Return verified exact bytes without replacing a retained spool."""
        if self.prior_spool is not None:
            return verify_layer(
                directory=self.prior_spool.directory,
                layer=layer,
                check=self.local_work,
            )
        spool = self.checkpoint.data["spool"]
        if spool != layer.blob.digest:
            if spool is not None:
                self.discard_unused_spool()
            admit_capacity(self.directory, layer.blob.size)
            self.checkpoint.data["spool"] = layer.blob.digest
            self.checkpoint.save()
        return prepare_layer(
            directory=self.directory,
            layer=layer,
            encoder=self.encoder,
            check=self.local_work,
            lock_fd=self.lock_fd,
        )

    def retire(self, stream: BinaryIO) -> None:
        """Retire only this attempt's proven-unused, still-open spool."""
        if self.prior_spool is not None:
            return
        retire_layer(self.directory, stream)
        self.checkpoint.data["spool"] = None
        self.checkpoint.save()

    def discard_unused_spool(self) -> None:
        """Reconcile an interrupted unlink or retire the admitted unused spool."""
        if self.checkpoint.data["active"] is not None:
            message = "Cannot retire a layer spool with unsettled upload state"
            raise ResumeError(message)
        try:
            stream = verify_layer(
                directory=self.directory,
                layer=self.checkpoint.layers[text(self.checkpoint.data["spool"])],
                check=self.local_work,
            )
        except FileNotFoundError:
            # A previous client can die between unlink and clearing its checkpoint.
            self.checkpoint.data["spool"] = None
            self.checkpoint.save()
        else:
            with stream:
                self.retire(stream)
