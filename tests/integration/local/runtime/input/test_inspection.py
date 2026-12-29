"""Exercise creator inspection lock ownership and descriptor release."""

from pathlib import Path

import pytest

from batocera_gow.runtime.input import inspection
from batocera_gow.runtime.input.admission import DiagnosticError


def test_keyboard_inspection_lock_serializes_independent_file_descriptions(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second scope cannot inherit the first lock, and timeout closes its FD."""
    del keyboard_receipt
    monkeypatch.setattr(inspection, "KEYBOARD_LOCK_TIMEOUT", 0.0)
    before = sorted(path.name for path in Path("/proc/self/fd").iterdir())
    with (
        inspection.native_keyboard_inspection(),
        pytest.raises(DiagnosticError, match="source observation refused"),
        inspection.native_keyboard_inspection(),
    ):
        pytest.fail("A separate file description bypassed the held root lock")
    with inspection.native_keyboard_inspection():
        pass
    assert sorted(path.name for path in Path("/proc/self/fd").iterdir()) == before


def test_keyboard_inspection_lock_refuses_inode_replacement(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
) -> None:
    """A lock on an unlinked/replaced file never authorizes a second lock inode."""
    receipt, _binding, _init = keyboard_receipt
    lock = receipt.with_name("keyboard-inspection.lock")
    replacement = lock.with_name("replacement-lock")
    replacement.touch(mode=0o600)
    before = sorted(path.name for path in Path("/proc/self/fd").iterdir())
    with (
        pytest.raises(DiagnosticError, match="source observation refused"),
        inspection.native_keyboard_inspection(),
    ):
        replacement.replace(lock)
    assert sorted(path.name for path in Path("/proc/self/fd").iterdir()) == before
    assert lock.is_file()
