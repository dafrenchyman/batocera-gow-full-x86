"""Exercise local transport decisions without native devices or a real display.

C ABI fixtures model external responses only. They do not qualify stock X11,
Pillow, evdev, hotkeygen or physical controller forwarding.
"""

import errno
import json
import os
import shutil
import time
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend import capture, legacy
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import DiagnosticError


@pytest.fixture
def capture_launcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Install a local child program at the configured diagnostic launcher seam."""
    launcher = tmp_path / "launcher"
    launcher.mkdir()
    shutil.copyfile(
        Path(__file__).parent / "executable_fixtures/capture_launcher.py",
        launcher / "native_diagnostics.py",
    )
    monkeypatch.setattr(capture, "RUNTIME_ROOT", launcher)
    return launcher


@pytest.mark.parametrize(
    "mode", ["success", "failure", "malformed", "array", "timeout", "missing"]
)
def test_checkpoint_bounds_real_child_failures_without_disclosing_output(
    capture_launcher: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """Parse only successful structured child output; never echo private stderr."""
    monkeypatch.setenv("FIXTURE_CAPTURE_MODE", mode)
    if mode == "missing":
        (capture_launcher / "native_diagnostics.py").unlink()
    if mode == "success":
        assert capture.capture_checkpoint(tmp_path / "destination.png") == {
            "path": "fixture.png",
            "width": 2,
            "height": 1,
        }
    else:
        with pytest.raises((DiagnosticError, ValueError)) as error:
            capture.capture_checkpoint(
                tmp_path / "destination.png", timeout=0.05 if mode == "timeout" else 3
            )
        assert "private-native-detail" not in str(error.value)
        assert "not json" not in str(error.value)
    assert not (tmp_path / "destination.png").exists()


def test_failure_pair_reuses_the_existing_bounded_capture_child(
    capture_launcher: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the owned original identity extends the existing capture command."""
    assert (capture_launcher / "native_diagnostics.py").is_file()
    monkeypatch.setenv("FIXTURE_CAPTURE_MODE", "pair")
    assert capture.capture_checkpoint(
        tmp_path / "emulator-failure.png", selected=(123, 456, 77)
    ) == {"status": "partial", "stage": "selected"}


class ObservationDesktop(Desktop):
    """Expose absent frontend readiness or an external observation failure."""

    # Desktop initialization would connect to the host display.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, failure: OSError | ValueError | DiagnosticError | None
    ) -> None:
        """Avoid connecting to the host display."""
        self.failure: OSError | ValueError | DiagnosticError | None = failure
        self.closed: bool = False

    def active_pid(self) -> int | None:
        """Return no active owned window, or the configured external failure."""
        if self.failure is not None:
            raise self.failure
        return None

    def close(self) -> None:
        """Record deterministic observer connection cleanup."""
        self.closed = True


@pytest.mark.parametrize(
    "failure", ["timeout", "os", "parser", "diagnostic", "revoked"]
)
def test_frontend_failure_report_is_private_sanitized_and_closes_display(
    capture_launcher: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """No frontend, malformed observation or lease loss can yield passing evidence."""
    del capture_launcher
    errors: dict[str, OSError | ValueError | DiagnosticError | None] = {
        "timeout": None,
        "os": OSError(errno.EIO, "private-window-title"),
        "parser": ValueError("private-content-path"),
        "diagnostic": DiagnosticError("approved descendant unavailable"),
        "revoked": InterruptedError("native permission revoked"),
    }
    expected = {
        "timeout": "Normal frontend/ready worker/final source deadline expired",
        "os": "Frontend runtime observation unavailable",
        "parser": "Frontend runtime observation malformed",
        "diagnostic": "approved descendant unavailable",
        "revoked": "native permission revoked",
    }
    desktop = ObservationDesktop(errors[failure])
    elapsed = 0.0

    def now() -> float:
        return elapsed

    def sleep(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds

    monkeypatch.setenv("FIXTURE_CAPTURE_MODE", "failure")
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    monkeypatch.setattr(os, "getuid", lambda: 1234)
    monkeypatch.setattr(legacy, "Desktop", lambda: desktop)
    monkeypatch.setattr(time, "monotonic", now)
    monkeypatch.setattr(time, "sleep", sleep)
    # Readiness is absent at this external file boundary, not a fabricated ES pass.
    monkeypatch.setattr(legacy, "transport_ready", lambda _path: None)
    assert legacy.observe_frontend(tmp_path, 0.1) == 1
    assert desktop.closed
    report = json.loads((tmp_path / "frontend-probe.json").read_text(encoding="utf-8"))
    assert report["status"] == "failed"
    assert report["errors"] == [expected[failure]]
    assert report["captures"] == [
        {"status": "unavailable", "checkpoint": "frontend-failure"}
    ]
    assert "private-" not in json.dumps(report)
    assert (tmp_path / "selected.log").read_text(encoding="utf-8") == (
        "normal frontend observation: failed\n" + expected[failure] + "\n"
    )
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in tmp_path.glob("*.json"))
