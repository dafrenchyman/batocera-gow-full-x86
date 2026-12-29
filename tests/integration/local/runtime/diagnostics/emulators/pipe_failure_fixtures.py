"""Pipe failure fixtures."""

import errno
import os
from collections.abc import (
    Iterator,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.capture import Capture
from batocera_gow.runtime.diagnostics.emulators.configuration import CATALOG, ROMS
from batocera_gow.runtime.emulators.output import (
    PrivateOutput,
)
from batocera_gow.runtime.integration_cases import NATIVE_REPLAY_RECORD
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection


class PartialPipeProbeCapture(Capture):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "PartialPipeProbe"

    def capture_image(self, path: Path) -> dict[str, object]:  # noqa: ARG002 - preserve the inherited keyword while deliberately refusing unavailable display capture.
        """Represent an unavailable external display before native allocation."""
        message = "No authenticated display exists before command allocation"
        raise OSError(message)


class PartialPipeProbe(diagnostic_probe.EmulatorProbe):
    """Reach command output allocation without native launch or input."""

    observed_failure: OSError | None = None

    def run(self) -> None:
        """Expose the propagated error and retain it through normal publication."""
        try:
            if self.case.backend == "xenia-canary":
                self.boundary = "first-use"
                self.xenia_run.xenia_first_use()
            else:
                self.processes.record_backend_identity()
        except OSError as error:
            self.observed_failure = error
            raise

    def __init__(  # noqa: PLR0913 - Preserve the inherited explicit probe configuration contract.
        self,
        directory: Path,
        control: str = "none",
        *,
        roms_view: Path = ROMS,
        catalog_path: Path = CATALOG,
        reproduction: Path = Path("/home/retro") / NATIVE_REPLAY_RECORD,
        reproduce_required: bool = False,
        case: str = "nes-fceumm",
        image_selection: ImageSelection = LEGACY_SELECTION,
        mrboom_display: str = "wayland",
    ) -> None:
        """Assemble the original probe with its owned fixture capture boundary."""
        super().__init__(
            directory=directory,
            control=control,
            roms_view=roms_view,
            catalog_path=catalog_path,
            reproduction=reproduction,
            reproduce_required=reproduce_required,
            case=case,
            image_selection=image_selection,
            mrboom_display=mrboom_display,
        )
        self.capture = PartialPipeProbeCapture(self)


@pytest.fixture
def partial_pipe_failure(
    monkeypatch: pytest.MonkeyPatch, cleanup: str
) -> Iterator[OSError]:
    """Fail only pipe allocation and closes after retiring their real resources."""
    original = OSError(errno.EMFILE, "private second-pipe creation failure")
    native_open = PrivateOutput.open_pipe
    native_close = PrivateOutput.close
    native_fd_close = os.close
    output: PrivateOutput | None = None
    writer: int | None = None
    writer_closed = False

    def open_pipe() -> tuple[PrivateOutput, int]:
        nonlocal output, writer
        if output is not None:
            raise original
        output, writer = native_open()
        return output, writer

    def close_writer(descriptor: int) -> None:
        nonlocal writer_closed
        native_fd_close(descriptor)
        if descriptor == writer and not writer_closed:
            writer_closed = True
            if cleanup in ("writer", "both"):
                message = "private writer-close failure"
                raise OSError(errno.EIO, message)

    def close_reader(retained: PrivateOutput) -> None:
        native_close(retained)
        if retained is output and cleanup in ("reader", "both"):
            message = "private reader-close failure " + "x" * 9000
            raise RuntimeError(message)

    monkeypatch.setattr(PrivateOutput, "open_pipe", open_pipe)
    monkeypatch.setattr(PrivateOutput, "close", close_reader)
    monkeypatch.setattr(os, "close", close_writer)
    try:
        yield original
        assert writer_closed
        assert output is not None
        assert output.observation()["cancelled"] is True
    finally:
        if writer is not None and not writer_closed:
            native_fd_close(writer)
        if output is not None:
            native_close(output)
