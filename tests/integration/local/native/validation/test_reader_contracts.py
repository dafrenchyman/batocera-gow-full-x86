"""Exercise native reader and diagnostic observation contracts on owned files."""

import errno
import json
import os
import socket
from collections.abc import Callable
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.capture import Capture
from batocera_gow.runtime.diagnostics.emulators.entrypoint import execute_probe
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.input.inspection import (
    keyboard as inspection_keyboard,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    package as inspection_package,
)
from batocera_gow.runtime.diagnostics.input.inspection.reader import input_path
from batocera_gow.runtime.input import inspection
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.runtime.input.inspection_fixtures import (
    keyboard_receipt as keyboard_receipt,  # noqa: PLC0414 - pytest fixture registration.
)
from tests.integration.local.runtime.input.lease_fixtures import (
    root_lease as root_lease,  # noqa: PLC0414 - pytest fixture registration.
)


class LeaseRefusalProbe(EmulatorProbe):
    """Enter the actual startup input gate without creating native devices."""

    def run(self) -> None:
        """Check the real renewable permission file through the public probe."""
        self.boundary = "emulator-startup"
        self.permission()


class LeaseRefusalCapture(Capture):
    """Retain the original unavailable-display boundary on its defining owner."""

    def capture_image(self, path: Path) -> dict[str, object]:  # noqa: ARG002
        """No authenticated display exists in this local fixture."""
        message = "No authenticated display at this input gate"
        raise OSError(message)


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("expired", ("expired", "InterruptedError", None)),
        ("missing", ("missing", "FileNotFoundError", errno.ENOENT)),
        ("expiry", ("invalid", "DiagnosticError", None)),
        ("writable", ("invalid", "DiagnosticError", None)),
        ("syntax", ("invalid", "JSONDecodeError", None)),
    ],
)
def test_emulator_startup_retains_private_safe_input_lease_cause(
    tmp_path: Path,
    root_lease: tuple[Path, Callable[[object], None]],
    *,
    fault: str,
    expected: tuple[str, str, int | None],
) -> None:
    """A failed input check retains the cause, not the path or lease contents."""
    lease, renew = root_lease
    private_value = "private-invalid-lease-content"
    if fault == "expired":
        renew(100)
    elif fault == "missing":
        lease.unlink()
    elif fault == "expiry":
        renew(private_value)
    elif fault == "writable":
        renew(101)
        lease.chmod(0o622)
    else:
        # Incomplete JSON string; the parser can see the private payload.
        lease.write_text('{"expires":"' + private_value, encoding="utf-8")
    original_bytes = lease.read_bytes() if lease.exists() else None
    probe = LeaseRefusalProbe(directory=tmp_path, case="xbox360-xenia-canary")
    probe.capture = LeaseRefusalCapture(probe)
    assert execute_probe(probe) == 1
    raw = (tmp_path / "emulator-probe.json").read_text(encoding="utf-8")
    report = object_value(json.loads(raw))
    assert report["status"] == "failed"
    original = object_value(report["original_failure"])
    assert original["operation"] == "emulator-startup"
    assert original["class"] == "InterruptedError"
    assert original["message"] == "Native input permission unavailable"
    code, cause_class, cause_errno = expected
    messages = {
        "expired": "Native input permission expired or was revoked",
        "missing": "Native lease file missing",
        "invalid": "Invalid native lease file",
    }
    assert original["causes"] == [
        {
            "code": code,
            "class": cause_class,
            "message": messages[code],
            "errno": cause_errno,
        }
    ]
    assert str(lease) not in raw
    assert private_value not in raw
    for name in ("failure", "cleanup-start"):
        path = tmp_path / f"xenia-fresh-emulator-{name}.json"
        raw_checkpoint = path.read_text(encoding="utf-8")
        checkpoint = object_value(json.loads(raw_checkpoint))
        assert checkpoint["status"] == "incomplete"
        assert checkpoint["boundary"] == name
        observations = object_value(checkpoint["observations"])
        assert observations["original_failure"] == original
        assert path.stat().st_mode & 0o777 == 0o600
        assert str(lease) not in raw_checkpoint
        assert private_value not in raw_checkpoint
    if original_bytes is not None:
        assert lease.read_bytes() == original_bytes
    else:
        assert not lease.exists()


def test_native_input_requires_a_nonempty_regular_readonly_file(
    tmp_path: Path,
) -> None:
    """Observe real files without admitting writable firmware or blocking on a FIFO."""
    path = tmp_path / "firmware.bin"
    payload = b"owned synthetic firmware bytes\x00\xff"
    path.write_bytes(payload)
    assert input_path(path) == str(path)
    assert path.read_bytes() == payload
    with pytest.raises(ValueError, match="Writable native firmware"):
        input_path(path, readonly=True)
    empty = tmp_path / "empty.bin"
    empty.touch()
    with pytest.raises(ValueError, match="Nonregular native input"):
        input_path(empty)
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo, 0o600)
    with pytest.raises(ValueError, match="Nonregular native input"):
        input_path(fifo)
    alias = tmp_path / "alias"
    alias.symlink_to(path)
    with pytest.raises(OSError, match=r"\[Errno 40\]") as refused:
        input_path(alias)
    assert refused.value.errno == errno.ELOOP
    assert path.read_bytes() == payload


@pytest.mark.parametrize(
    "damage",
    ["binding", "boolean-schema", "unknown-phase", "writable", "oversized", "hardlink"],
)
def test_keyboard_root_observer_refuses_untrusted_receipts_without_device_effects(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    damage: str,
) -> None:
    """A host binding cannot authenticate altered or unsafe regular root records."""
    receipt, binding, init = keyboard_receipt
    value = json.loads(receipt.read_text(encoding="utf-8"))
    if damage == "binding":
        value["binding"]["run_id"] = "other-owned-case"
    elif damage == "boolean-schema":
        value["schema"] = True
    elif damage == "unknown-phase":
        value["phase"] = "private-invented-phase"
    if damage in ("binding", "boolean-schema", "unknown-phase"):
        receipt.write_text(json.dumps(value), encoding="utf-8")
    elif damage == "writable":
        receipt.chmod(0o666)
    elif damage == "oversized":
        receipt.write_bytes(b" " * 65537)
    else:
        os.link(receipt, receipt.with_name("other-link"))
    before = sorted(path.name for path in Path("/proc/self/fd").iterdir())
    with pytest.raises(DiagnosticError, match="source observation refused"):
        inspection_keyboard.native_keyboard_observation(
            status={},
            uinput=Path("/dev/null").stat(),
            expected_init=init,
            binding=binding,
        )
    assert sorted(path.name for path in Path("/proc/self/fd").iterdir()) == before
    assert receipt.is_file()


@pytest.mark.parametrize("replacement", ["fifo", "symlink", "socket"])
def test_keyboard_root_observer_preserves_and_refuses_special_files(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    replacement: str,
) -> None:
    """Real special files cannot block inspection or redirect it to an app copy."""
    receipt, binding, init = keyboard_receipt
    payload = receipt.read_bytes()
    target = receipt.with_name("app-copy.json")
    connection: socket.socket | None = None
    receipt.unlink()
    if replacement == "fifo":
        os.mkfifo(receipt, 0o600)
    elif replacement == "symlink":
        target.write_bytes(payload)
        receipt.symlink_to(target)
    else:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.bind(str(receipt))
    before = sorted(path.name for path in Path("/proc/self/fd").iterdir())
    try:
        with pytest.raises((DiagnosticError, OSError)):
            inspection_keyboard.native_keyboard_observation(
                status={},
                uinput=Path("/dev/null").stat(),
                expected_init=init,
                binding=binding,
            )
        assert sorted(path.name for path in Path("/proc/self/fd").iterdir()) == before
        if replacement == "symlink":
            assert receipt.is_symlink()
            assert target.read_bytes() == payload
        elif replacement == "fifo":
            assert receipt.is_fifo()
        else:
            assert receipt.is_socket()
    finally:
        if connection is not None:
            connection.close()


@pytest.mark.parametrize(
    "image_profile", ["batocera-v43.1-generic", "batocera-v44-v3", None]
)
@pytest.mark.parametrize("build_id", ["e" * 32, "f" * 32])
@pytest.mark.parametrize("pending_admission", [False, True])
def test_keyboard_observer_releases_actual_init_pidfd_on_init_refusal(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    *,
    pending_admission: bool,
    build_id: str,
    image_profile: str | None,
) -> None:
    """Unavailable configuration or an unowned real PID1 releases its actual pidfd."""
    receipt, binding, init = keyboard_receipt
    selection = receipt.with_name("image-selection.json")
    selection_payload: bytes | None = None
    if image_profile is not None:
        selection_payload = json.dumps(
            profile_selection(image_profile).record()
        ).encode()
        selection.write_bytes(selection_payload)
        selection.chmod(0o444)
    binding["build_id"] = build_id
    receipt_value = json.loads(receipt.read_text(encoding="utf-8"))
    receipt_value["binding"] = binding
    receipt.write_text(json.dumps(receipt_value), encoding="utf-8")
    receipt.with_name("keyboard-request.json").write_text(
        json.dumps(binding), encoding="utf-8"
    )
    if pending_admission:
        receipt.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "binding": None,
                    "phase": "absent",
                    "holder": None,
                    "source": None,
                    "client": None,
                }
            ),
            encoding="utf-8",
        )
    kernel_pidfd_open = os.pidfd_open
    opened: list[int] = []

    def observed_pidfd_open(pid: int, flags: int = 0) -> int:
        descriptor = kernel_pidfd_open(pid, flags)
        opened.append(descriptor)
        return descriptor

    monkeypatch.setattr(os, "pidfd_open", observed_pidfd_open)
    error = FileNotFoundError if image_profile is None else DiagnosticError
    match = None if image_profile is None else "Native owned init identity"
    with pytest.raises(error, match=match):
        inspection_keyboard.native_keyboard_observation(
            status={},
            uinput=Path("/dev/null").stat(),
            expected_init=init,
            binding=binding,
        )
    assert len(opened) == 1
    with pytest.raises(OSError, match="Bad file descriptor") as closed:
        os.fstat(opened[0])
    assert closed.value.errno == errno.EBADF
    if selection_payload is None:
        assert not selection.exists()
    else:
        assert selection.read_bytes() == selection_payload


@pytest.mark.parametrize("fault", ["wrong-request", "public-mode", "live", "client"])
def test_pending_keyboard_admission_requires_private_exact_root_request(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    fault: str,
) -> None:
    """An unadmitted receipt proves absence only against the exact private seed."""
    receipt, binding, init = keyboard_receipt
    request = receipt.with_name("keyboard-request.json")
    value: dict[str, object] = {
        "schema": 1,
        "binding": None,
        "phase": "absent",
        "holder": None,
        "source": None,
        "client": None,
    }
    if fault == "wrong-request":
        request.write_text(
            json.dumps({**binding, "token": "other-owner"}), encoding="utf-8"
        )
    elif fault == "public-mode":
        request.chmod(0o644)
    elif fault == "live":
        value["phase"] = "live"
    else:
        value["client"] = {"pid": 123}
    receipt.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(DiagnosticError, match="source observation refused"):
        inspection_keyboard.native_keyboard_observation(
            status={},
            uinput=Path("/dev/null").stat(),
            expected_init=init,
            binding=binding,
        )


@pytest.mark.parametrize("keyboard_opt_in", [False, True])
def test_complete_keyboard_inspection_locks_before_package_and_app_snapshot(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    *,
    keyboard_opt_in: bool,
) -> None:
    """Opt-in inspection waits before any earlier gate; ordinary inspection does not."""
    del keyboard_receipt
    monkeypatch.setattr(inspection, "KEYBOARD_LOCK_TIMEOUT", 0.0)
    request: dict[str, object] = {"inventory": None}
    if keyboard_opt_in:
        request["keyboard_source"] = None
    message = (
        "Native keyboard source observation refused"
        if keyboard_opt_in
        else "Diagnostic object missing"
    )
    with (
        inspection.native_keyboard_inspection(),
        pytest.raises(DiagnosticError, match=message),
    ):
        inspection_package.inspect_runtime(request)
    # After release, both requests reach the same unchanged package-input gate.
    with pytest.raises(DiagnosticError, match="Diagnostic object missing"):
        inspection_package.inspect_runtime(request)
