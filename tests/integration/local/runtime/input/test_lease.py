"""Exercise renewable input permission on owned files."""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import input_permitted


def test_permission_is_reread_after_renewal_expiry_and_revocation(
    root_lease: tuple[Path, Callable[[object], None]],
) -> None:
    """A prior permission does not authorize input after a later lease change."""
    lease, renew = root_lease
    identity = lease.stat().st_ino
    renew(101)
    input_permitted()
    renew(100)
    with pytest.raises(InterruptedError, match="permission unavailable") as expired:
        input_permitted()
    assert isinstance(expired.value.__cause__, InterruptedError)
    assert str(expired.value.__cause__) == (
        "Native input permission expired or was revoked"
    )
    renew(200.5)
    input_permitted()
    assert lease.stat().st_ino == identity
    assert json.loads(lease.read_text(encoding="utf-8")) == {"expires": 200.5}
    assert lease.stat().st_mode & 0o777 == 0o600
    lease.unlink()
    with pytest.raises(InterruptedError, match="permission unavailable"):
        input_permitted()


@pytest.mark.parametrize(
    "expiry", [True, None, "private-invalid-expiry", [], float("nan"), float("inf")]
)
def test_malformed_expiry_cannot_authorize_input_despite_trusted_owner(
    root_lease: tuple[Path, Callable[[object], None]], expiry: object
) -> None:
    """Reject invalid lifetime data despite trusted ownership."""
    lease, renew = root_lease
    renew(expiry)
    original = lease.read_bytes()
    with pytest.raises(InterruptedError, match="permission unavailable") as refused:
        input_permitted()
    assert isinstance(refused.value.__cause__, DiagnosticError)
    assert str(refused.value.__cause__) == "Invalid native lease expiry"
    assert "private-" not in str(refused.value)
    assert lease.read_bytes() == original


@pytest.mark.parametrize("damage", ["writable", "oversized", "non-object", "syntax"])
def test_unsafe_or_malformed_lease_is_preserved_and_refused(
    root_lease: tuple[Path, Callable[[object], None]], damage: str
) -> None:
    """Storage and schema failures cannot inherit previously valid permission."""
    lease, renew = root_lease
    renew(200)
    input_permitted()
    if damage == "writable":
        lease.chmod(0o622)
    elif damage == "oversized":
        lease.write_bytes(b" " * 4097)
    elif damage == "non-object":
        lease.write_bytes(b"[]")
    else:
        lease.write_bytes(b"{private-invalid-json")
    original = lease.read_bytes()
    with pytest.raises(InterruptedError, match="permission unavailable"):
        input_permitted()
    assert lease.read_bytes() == original


@pytest.mark.parametrize("value", [-1, float("inf"), float("nan"), True])
def test_invalid_native_lease_cannot_authorize_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, value: float | bool
) -> None:
    """Invalid lifetime data is a refusal even in an otherwise regular file."""
    lease = tmp_path / "lease"
    lease.write_text(json.dumps({"expires": value}), encoding="utf-8")
    lease.chmod(0o600)
    monkeypatch.setenv("GOW_NATIVE_LEASE", str(lease))
    with pytest.raises(InterruptedError):
        input_permitted()


def test_fifo_lease_refusal_is_bounded_in_a_real_process(tmp_path: Path) -> None:
    """A non-regular permission path cannot block before its type is checked."""
    lease = tmp_path / "lease"
    os.mkfifo(lease, 0o600)
    # Fixed interpreter and program, no shell; the temporary lease is environment data.
    process = subprocess.run(  # noqa: S603 - Fixed interpreter and maintained permission fixture.
        [
            sys.executable,
            "-B",
            str(
                Path(__file__).parent / "executable_fixtures/check_input_permission.py"
            ),
        ],
        env=dict(os.environ, GOW_NATIVE_LEASE=str(lease)),
        text=True,
        capture_output=True,
        timeout=3,
        check=False,
    )
    assert process.returncode != 0
    assert "Native input permission unavailable" in process.stderr
