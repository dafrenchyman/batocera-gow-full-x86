"""Exercise renewable permission and immutable-input readers on owned files."""

import errno
import json
import os
import socket
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from batocera_gow.runtime import native_diagnostics as diagnostics
from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe, execute_probe
from batocera_gow.runtime.native_checks import input_path
from batocera_gow.runtime.selection import profile_selection


@pytest.fixture
def root_lease(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Callable[[object], None]]:
    """Model only the root owner prerequisite; keep file I/O and metadata real."""
    lease = tmp_path / "input-lease.json"
    lease.write_bytes(b"{}")
    lease.chmod(0o600)
    identity = lease.stat().st_dev, lease.stat().st_ino
    original_fstat = os.fstat

    def owned_stat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) == identity:
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    def renew(expiry: object) -> None:
        lease.write_text(json.dumps({"expires": expiry}), encoding="utf-8")

    monkeypatch.setattr(os, "fstat", owned_stat)
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    monkeypatch.setenv("GOW_NATIVE_LEASE", str(lease))
    return lease, renew


def test_permission_is_reread_after_renewal_expiry_and_revocation(
    root_lease: tuple[Path, Callable[[object], None]],
) -> None:
    """A prior permission does not authorize input after a later lease change."""
    lease, renew = root_lease
    identity = lease.stat().st_ino
    renew(101)
    diagnostics.input_permitted()
    renew(100)
    with pytest.raises(InterruptedError, match="permission unavailable") as expired:
        diagnostics.input_permitted()
    assert isinstance(expired.value.__cause__, InterruptedError)
    assert str(expired.value.__cause__) == (
        "Native input permission expired or was revoked"
    )
    renew(200.5)
    diagnostics.input_permitted()
    assert lease.stat().st_ino == identity
    assert json.loads(lease.read_text(encoding="utf-8")) == {"expires": 200.5}
    assert lease.stat().st_mode & 0o777 == 0o600
    lease.unlink()
    with pytest.raises(InterruptedError, match="permission unavailable"):
        diagnostics.input_permitted()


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
        diagnostics.input_permitted()
    assert isinstance(refused.value.__cause__, diagnostics.DiagnosticError)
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
    diagnostics.input_permitted()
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
        diagnostics.input_permitted()
    assert lease.read_bytes() == original


class LeaseRefusalProbe(EmulatorProbe):
    """Enter the actual startup input gate without creating native devices."""

    def run(self) -> None:
        """Check the real renewable permission file through the public probe."""
        self.boundary = "emulator-startup"
        self.permission()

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
    assert execute_probe(probe) == 1
    raw = (tmp_path / "emulator-probe.json").read_text(encoding="utf-8")
    report = diagnostics.object_value(json.loads(raw))
    assert report["status"] == "failed"
    original = diagnostics.object_value(report["original_failure"])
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
        checkpoint = diagnostics.object_value(json.loads(raw_checkpoint))
        assert checkpoint["status"] == "incomplete"
        assert checkpoint["boundary"] == name
        observations = diagnostics.object_value(checkpoint["observations"])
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


@pytest.fixture
def keyboard_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, object], dict[str, object]]:
    """Use real files and FDs, replacing only unavailable root ownership metadata."""
    receipt = tmp_path / "keyboard.json"
    lock = tmp_path / "keyboard-inspection.lock"
    selection = tmp_path / "image-selection.json"
    lock.touch(mode=0o600)
    control = tmp_path.stat()
    init: dict[str, object] = {
        "start_time_ticks": 1,
        "pid_namespace_device": 1,
        "pid_namespace_inode": 1,
        "executable_device": 1,
        "executable_inode": 1,
    }
    binding: dict[str, object] = {
        "schema": 1,
        "run_id": "owned-menu-case",
        "image": "sha256:" + "a" * 64,
        "build_id": "b" * 32,
        "container_id": "d" * 64,
        "token": "owned-token",
        "home": [1, 2, 16384, 1000, 1000],
        "control": [control.st_dev, control.st_ino, 16384, 0, 0],
        "init": init,
    }
    request = tmp_path / "keyboard-request.json"
    request.write_text(json.dumps(binding), encoding="utf-8")
    request.chmod(0o600)
    receipt.write_text(
        json.dumps({"schema": 1, "binding": binding, "phase": "absent"}),
        encoding="utf-8",
    )
    receipt.chmod(0o644)
    original_lstat, original_fstat = Path.lstat, os.fstat

    def root_lstat(path: Path) -> os.stat_result:
        info = original_lstat(path)
        if path in receipt.parents:
            fields = list(info)
            fields[0] = info.st_mode & ~0o022
            fields[4] = 0
            return os.stat_result(fields)
        if path in (request, selection):
            fields = list(info)
            fields[4] = fields[5] = 0
            return os.stat_result(fields)
        return info

    def root_fstat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        identities = {
            (original_lstat(path).st_dev, original_lstat(path).st_ino)
            for path in (receipt, lock, request, tmp_path)
        }
        if (info.st_dev, info.st_ino) in identities:
            fields = list(info)
            fields[4] = 0
            fields[5] = 0
            return os.stat_result(
                fields,
                {"st_mtime_ns": info.st_mtime_ns, "st_ctime_ns": info.st_ctime_ns},
            )
        return info

    monkeypatch.setattr(diagnostics, "_KEYBOARD_RECEIPT", str(receipt))
    monkeypatch.setattr(diagnostics, "_KEYBOARD_INSPECTION_LOCK", str(lock))
    monkeypatch.setattr(diagnostics, "_KEYBOARD_REQUEST", str(request))
    monkeypatch.setattr(diagnostics, "RUNTIME_ROOT", tmp_path)
    monkeypatch.setattr(Path, "lstat", root_lstat)
    monkeypatch.setattr(os, "fstat", root_fstat)
    return receipt, binding, init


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
    with pytest.raises(diagnostics.DiagnosticError, match="source observation refused"):
        diagnostics.native_keyboard_observation(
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
        with pytest.raises((diagnostics.DiagnosticError, OSError)):
            diagnostics.native_keyboard_observation(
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
    error = FileNotFoundError if image_profile is None else diagnostics.DiagnosticError
    match = None if image_profile is None else "Native owned init identity"
    with pytest.raises(error, match=match):
        diagnostics.native_keyboard_observation(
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


def test_keyboard_inspection_lock_serializes_independent_file_descriptions(
    keyboard_receipt: tuple[Path, dict[str, object], dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second scope cannot inherit the first lock, and timeout closes its FD."""
    del keyboard_receipt
    monkeypatch.setattr(diagnostics, "_KEYBOARD_LOCK_TIMEOUT", 0.0)
    before = sorted(path.name for path in Path("/proc/self/fd").iterdir())
    with (
        diagnostics.native_keyboard_inspection(),
        pytest.raises(diagnostics.DiagnosticError, match="source observation refused"),
        diagnostics.native_keyboard_inspection(),
    ):
        pytest.fail("A separate file description bypassed the held root lock")
    with diagnostics.native_keyboard_inspection():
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
        pytest.raises(diagnostics.DiagnosticError, match="source observation refused"),
        diagnostics.native_keyboard_inspection(),
    ):
        replacement.replace(lock)
    assert sorted(path.name for path in Path("/proc/self/fd").iterdir()) == before
    assert lock.is_file()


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
    with pytest.raises(diagnostics.DiagnosticError, match="source observation refused"):
        diagnostics.native_keyboard_observation(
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
    monkeypatch.setattr(diagnostics, "_KEYBOARD_LOCK_TIMEOUT", 0.0)
    request: dict[str, object] = {"inventory": None}
    if keyboard_opt_in:
        request["keyboard_source"] = None
    message = (
        "Native keyboard source observation refused"
        if keyboard_opt_in
        else "Diagnostic object missing"
    )
    with (
        diagnostics.native_keyboard_inspection(),
        pytest.raises(diagnostics.DiagnosticError, match=message),
    ):
        diagnostics.inspect_runtime(request)
    # After release, both requests reach the same unchanged package-input gate.
    with pytest.raises(diagnostics.DiagnosticError, match="Diagnostic object missing"):
        diagnostics.inspect_runtime(request)
