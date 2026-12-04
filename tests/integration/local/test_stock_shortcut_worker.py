"""Exercise complete modeled stock lifecycle without creating real input devices."""

import errno
import json
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.runtime import stock_shortcut_worker as child
from tests.integration.local import shortcut_stock_fixture as model


@pytest.fixture
def generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[
    tuple[child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]]
]:
    """Own real ordinary resources surrounding modeled stock construction."""
    model.prepare(tmp_path)
    monkeypatch.setattr(child, "CONFIGURATION", tmp_path)
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    parent, connection = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    parent.settimeout(1)
    log: list[str] = []
    owner, evdev, stock = model.lifecycle(
        directory=tmp_path, channel=connection, descriptor=directory, log=log
    )
    try:
        yield owner, evdev, stock, parent, log
    finally:
        try:
            owner.close()
        finally:
            parent.close()
            connection.close()
            os.close(directory)


def admit_target(owner: child.StockLifecycle, monkeypatch: pytest.MonkeyPatch) -> None:
    """Corroborate the modeled kernel target through the production receipt."""
    target = owner.target
    assert isinstance(target, model.Target)
    view = model.KernelView(target)
    info = view.fstat(target.fd)
    with monkeypatch.context() as kernel:
        kernel.setattr(child, "os", view)
        kernel.setattr(child, "sysname", lambda _: "input91")
        kernel.setattr(
            child, "device_identity", lambda _: ("event91", os.makedev(13, 91))
        )
        assert (
            owner.receipt((info.st_dev, info.st_ino, info.st_rdev))["output"]
            == "usable"
        )


def test_fresh_stock_constructor_runs_once_and_neutralizes_before_destroy(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Actual source/target/controller paths survive until ordered release."""
    owner, evdev, stock, parent, log = generation
    original = evdev.UInput
    owner.construct()
    admit_target(owner, monkeypatch)
    assert evdev.UInput == original
    assert model.receive(parent) == {
        "phase": "creating",
        "events": {"2": [0, 1, 8], "1": [57]},
        "name": "evmapy",
    }
    assert len(evdev.calls) == 1
    events, name, path = evdev.calls[0]
    assert events is stock.events
    assert name == "evmapy"
    assert path == f"/proc/self/fd/{owner.directory}/uinput"
    mux = stock.constructed
    assert mux is not None
    with pytest.raises(model.Terminated):
        mux._run()  # noqa: SLF001 - exercise the actual retained stock loop seam.
    owner.close()
    assert mux._delayed == []  # noqa: SLF001 - observe cancelled stock delayed work.
    assert mux._mousePosition == {"x": 0, "y": 0}  # noqa: SLF001 - observe neutral stock mouse state.
    assert log == [
        "create",
        "stock-run",
        "active-keys",
        "write:1:30:0",
        "write:1:57:0",
        "syn",
        "controller-close",
        "source-close",
        "reader-close",
        "creator-close",
    ]
    assert not (stock.directory / "evmapy.socket").exists()
    # Fixture finalization repeats close only to prove it is harmless.
    owner.mux = None
    owner.target = None


@pytest.mark.parametrize("failed", [False, True])
def test_consumer_barrier_runs_after_neutralization_before_owned_destruction(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
    monkeypatch: pytest.MonkeyPatch,
    *,
    failed: bool,
) -> None:
    """A live source is retained for completion; failed completion still cleans."""
    owner, _evdev, stock, _parent, log = generation
    owner.construct()
    admit_target(owner, monkeypatch)
    target = owner.target
    assert target is not None

    def drain(actual: child.Target) -> None:
        assert actual is target
        assert actual.fd >= 0
        assert actual.device is not None
        assert actual.device.fd >= 0
        assert log[-3:] == ["write:1:30:0", "write:1:57:0", "syn"]
        log.append("consumer-handler-complete")
        if failed:
            message = "recording consumer did not complete"
            raise TimeoutError(message)

    if failed:
        with pytest.raises(ExceptionGroup, match="neutralization or cleanup failed"):
            owner.close(drain=drain)
    else:
        owner.close(drain=drain)
    assert log.index("consumer-handler-complete") < log.index("creator-close")
    assert log[-2:] == ["reader-close", "creator-close"]
    assert not (stock.directory / "evmapy.socket").exists()
    assert owner.target is None
    assert owner.mux is None


@pytest.mark.parametrize("failure", ["repeat", "partial"])
def test_factory_restored_and_returned_target_closed_on_partial_construction(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
    failure: str,
) -> None:
    """Neither constructor exceptions nor repeated requests retain the adapter."""
    owner, evdev, stock, _, log = generation
    original = evdev.UInput
    setattr(stock, failure, True)
    with pytest.raises(RuntimeError):
        owner.construct()
    assert evdev.UInput == original
    assert len(evdev.calls) == 1
    owner.close()
    assert log[-2:] == ["reader-close", "creator-close"]
    assert len(stock.failed_descriptors) == 2
    for descriptor in stock.failed_descriptors:
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
            os.fstat(descriptor)
    assert not (stock.directory / "evmapy.socket").exists()
    owner.target = None


@pytest.mark.parametrize(
    ("sources", "expected"), [(False, "inactive-no-output"), (True, "action-only")]
)
def test_no_target_is_honest_only_without_requested_outputs(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
    *,
    sources: bool,
    expected: str,
) -> None:
    """Stock's caught UInput error never manufactures kernel success."""
    owner, evdev, stock, _, _ = generation
    evdev.fail = True
    stock.events = {1: [], 2: []}
    stock.sources = sources
    owner.construct()
    mux = stock.constructed
    assert mux is not None
    for source in mux.devices:
        source.keys = {"key": {}, "rel": {}}
    receipt = owner.receipt((0, 0, 0))
    assert receipt["output"] == expected
    assert receipt["creator"] is None
    assert receipt["sysname"] is None
    assert receipt["node"] is None
    assert receipt["events"] == {"1": [], "2": []}


def test_configured_output_warn_is_not_ready(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
) -> None:
    """A caught constructor error cannot claim configured output readiness."""
    owner, evdev, _, _, _ = generation
    evdev.fail = True
    owner.construct()
    with pytest.raises(RuntimeError, match="without a required shortcut target"):
        owner.receipt((0, 0, 0))


def test_admitted_source_union_must_match_constructor_request(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
) -> None:
    """Reject changed live source mappings rather than trust the constructor union."""
    owner, _, stock, _, _ = generation
    owner.construct()
    mux = stock.constructed
    assert mux is not None
    mux.devices[0].keys["key"]["KEY_UNKNOWN"] = True
    # A changed actual mapping with a known code cannot be ignored.
    stock.evdev.ecodes.ecodes["KEY_UNKNOWN"] = 31
    with pytest.raises(RuntimeError, match="union changed"):
        owner.receipt((0, 0, 0))


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "foreign-inode",
        "foreign-path",
        "capabilities",
        "missing-reader",
        "wrong-grant",
    ],
)
def test_actual_target_is_corroborated_not_same_name_ready(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Modeled kernel boundary exercises identity and exact output rules."""
    owner, _, _, _, _ = generation
    owner.construct()
    target = owner.target
    assert isinstance(target, model.Target)
    reader = target.device
    assert isinstance(reader, model.Device)
    if fault == "foreign-path":
        reader.path = "/dev/input/event92"
    if fault == "capabilities":
        reader.events[1].append(31)
    if fault == "missing-reader":
        target.device = None
    view = model.KernelView(target, foreign=fault == "foreign-inode")
    info = view.fstat(target.fd)
    grant = (info.st_dev, info.st_ino, info.st_rdev)
    if fault == "wrong-grant":
        grant = (info.st_dev, info.st_ino + 1, info.st_rdev)
    with monkeypatch.context() as kernel:
        kernel.setattr(child, "os", view)
        kernel.setattr(child, "sysname", lambda _: "input91")
        kernel.setattr(
            child, "device_identity", lambda _: ("event91", os.makedev(13, 91))
        )
        if fault == "none":
            receipt = owner.receipt(grant)
            assert receipt["output"] == "usable"
            assert receipt["sysname"] == "input91"
            assert receipt["node"] == "/dev/input/event91"
            assert receipt["devt"] == os.makedev(13, 91)
        else:
            with pytest.raises(RuntimeError):
                owner.receipt(grant)
    target.device = reader


def test_socket_replacement_is_preserved_during_cleanup(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
) -> None:
    """Close the owned socket but preserve a later foreign pathname replacement."""
    owner, _, stock, _, _ = generation
    owner.construct()
    path = stock.directory / "evmapy.socket"
    path.unlink()
    path.write_text("foreign replacement", encoding="utf-8")
    owner.close()
    assert path.read_text(encoding="utf-8") == "foreign replacement"
    owner.mux = None
    owner.target = None


@pytest.mark.parametrize("failure", ["write", "syn"])
def test_failed_neutralization_still_closes_all_resources(
    generation: tuple[
        child.StockLifecycle, model.Evdev, model.Stock, socket.socket, list[str]
    ],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Release errors propagate after every independently owned descriptor closes."""
    owner, _, stock, _, log = generation
    owner.construct()
    admit_target(owner, monkeypatch)
    target = owner.target
    assert isinstance(target, model.Target)

    mux = stock.constructed
    assert mux is not None
    reader = target.device
    assert reader is not None
    descriptors = [target.fd, reader.fd]
    descriptors.extend(source._device.fd for source in mux.devices)  # noqa: SLF001 - observe owned stock source descriptors.
    descriptors.append(mux._controller._socket.fileno())  # noqa: SLF001 - observe owned stock socket cleanup.
    error = BrokenPipeError(errno.EPIPE, "modeled target disappeared")

    def disconnected_write(etype: int, code: int, value: int, /) -> None:
        del etype, code, value
        raise error

    def disconnected_syn() -> None:
        raise error

    if failure == "write":
        monkeypatch.setattr(target, "write", disconnected_write)
    else:
        monkeypatch.setattr(target, "syn", disconnected_syn)
    with pytest.raises(ExceptionGroup, match="neutralization or cleanup") as raised:
        owner.close()
    assert raised.value.exceptions == (error,)
    assert target.fd == -1
    assert log == [
        "create",
        "active-keys",
        *(["write:1:30:0", "write:1:57:0"] if failure == "syn" else []),
        "controller-close",
        "source-close",
        "reader-close",
        "creator-close",
    ]
    for descriptor in descriptors:
        try:
            os.fstat(descriptor)
        except OSError as closed:
            closed_errno = closed.errno
        else:
            pytest.fail("Owned descriptor remains open after cleanup")
        assert closed_errno == errno.EBADF
    assert not (stock.directory / "evmapy.socket").exists()
    owner.close()


def test_clear_removes_only_unchanged_owned_generation_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preserve changed, replaced and unknown files when clearing owned config."""
    monkeypatch.setattr(child, "CONFIGURATION", tmp_path)
    stable = tmp_path / "event1.json"
    changed = tmp_path / "event2.json"
    replaced = tmp_path / "event3.json"
    for path in (stable, changed, replaced):
        path.write_text('{"actions":[]}', encoding="utf-8")
    records: list[object] = list(child._configuration())  # noqa: SLF001 - real owned snapshot supplies clear receipts.
    changed.write_text('{"actions":["new"]}', encoding="utf-8")
    replaced.rename(tmp_path / "saved")
    replaced.write_text('{"actions":[]}', encoding="utf-8")
    unknown = tmp_path / "event4.json"
    unknown.write_text("unknown", encoding="utf-8")
    child.clear_prepared(records)
    assert not stable.exists()
    assert changed.exists()
    assert replaced.exists()
    assert unknown.exists()
    child.clear_prepared([])
    assert unknown.exists()


@pytest.mark.parametrize(
    "name",
    [
        "../event1.json",
        "/event1.json",
        ".hidden.json",
        "event1.json/other",
        "event1\x00.json",
    ],
)
def test_clear_refuses_path_injection_without_touching_unknowns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """No caller-supplied basename may redirect cleanup outside prepared state."""
    monkeypatch.setattr(child, "CONFIGURATION", tmp_path)
    unknown = tmp_path / "event1.json"
    unknown.write_text("keep", encoding="utf-8")
    with pytest.raises(ValueError, match="configuration name"):
        child.clear_prepared([{"name": name}])
    assert unknown.read_text(encoding="utf-8") == "keep"


def test_snapshot_refuses_symlink_instead_of_reading_foreign_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The nofollow boundary must reject rather than consume foreign config."""
    directory = tmp_path / "configuration"
    directory.mkdir()
    foreign = tmp_path / "secret"
    foreign.write_text("must not be opened", encoding="utf-8")
    (directory / "event1.json").symlink_to(foreign)
    monkeypatch.setattr(child, "CONFIGURATION", directory)
    with pytest.raises(OSError, match=rf"\[Errno {errno.ELOOP}\]"):
        child._configuration()  # noqa: SLF001 - exercise nofollow snapshot authority.


def test_grant_copies_revoked_and_all_retained_descriptors_close_on_exec(
    tmp_path: Path,
) -> None:
    """Actual exec observes no ordinary modeled creator/source descriptors."""
    fixture = Path(__file__).with_name("shortcut_stock_exec_fixture.py")
    result = subprocess.run(  # noqa: S603 - fixed local executable fixture only.
        [sys.executable, str(fixture), "seal", str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == {
        "alias_absent": True,
        "directory_copies_closed": 2,
        "creator_deleted": True,
        "creator_cloexec": True,
        "source_cloexec": True,
        "exec": {"leaks": []},
    }


def test_wire_refuses_oversized_and_non_object_commands() -> None:
    """Ambiguous or truncated private control records cannot select an operation."""
    parent, connection = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        parent.send(b"[]")
        with pytest.raises(ValueError, match="Invalid shortcut"):
            child._receive(connection)  # noqa: SLF001 - test bounded child protocol parsing.
        parent.send(b'{"extra":"' + b"x" * 65536 + b'"}')
        with pytest.raises((ValueError, json.JSONDecodeError)):
            child._receive(connection)  # noqa: SLF001 - test bounded child protocol parsing.
        parent.close()
        with pytest.raises(EOFError):
            child._receive(connection)  # noqa: SLF001 - test genuine parent EOF.
    finally:
        parent.close()
        connection.close()


@pytest.mark.parametrize("stop", ["term", "eof"])
def test_confined_child_protocol_revokes_grant_before_run_and_handles_stop(  # noqa: PLR0915 - actual child, FD, grant and cleanup observations.
    tmp_path: Path, stop: str
) -> None:
    """Real process/channel lifecycle; stock and credential effects are modeled."""
    model.prepare(tmp_path)
    (tmp_path / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    duplicate = os.dup(directory)
    parent, connection = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    parent.settimeout(5)
    outcome = tmp_path / "outcome.txt"
    command = [
        sys.executable,
        "-m",
        "tests.integration.local.shortcut_stock_service_fixture",
        str(connection.fileno()),
        str(directory),
        str(tmp_path),
        str(outcome),
    ]
    process = subprocess.Popen(  # noqa: S603 - immutable local protocol fixture with numeric descriptors only.
        command,
        cwd=Path(__file__).resolve().parents[3],
        pass_fds=(connection.fileno(), directory, duplicate),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    connection.close()
    try:
        assert model.receive(parent) == {"phase": "constructing"}
        assert model.receive(parent) == {
            "phase": "creating",
            "events": {"1": [], "2": []},
            "name": "evmapy",
        }
        receipt = model.receive(parent)
        assert receipt["phase"] == "constructed"
        assert receipt["output"] == "action-only"
        assert receipt["creator"] is None
        assert receipt["grant_absent"] is True
        assert receipt["all_cloexec"] is True
        assert not (tmp_path / "uinput").exists()
        configuration = receipt["configuration"]
        assert isinstance(configuration, list)
        assert len(configuration) == 1
        parent.send(b'{"command":"run"}')
        assert model.receive(parent) == {"phase": "running"}
        deadline = time.monotonic() + 5
        while not outcome.with_suffix(".running").exists():
            if time.monotonic() >= deadline or process.poll() is not None:
                pytest.fail("modeled stock loop did not start")
            time.sleep(0.01)
        if stop == "term":
            process.send_signal(signal.SIGTERM)
            assert model.receive(parent) == {"phase": "stopped"}
        else:
            parent.close()
        stdout, stderr = process.communicate(timeout=5)
        assert process.returncode == 0, (stdout, stderr)
        actions = outcome.read_text(encoding="utf-8").splitlines()
        assert actions[:3] == ["confine", "import:evdev", "import:evmapy.multiplexer"]
        assert "stock-run" in actions
        assert actions[-2:] == ["controller-close", "source-close"]
        assert not (tmp_path / "evmapy.socket").exists()
    finally:
        parent.close()
        os.close(directory)
        os.close(duplicate)
        if process.poll() is None:
            process.kill()
        try:
            process.communicate(timeout=5)
        finally:
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()


@pytest.mark.parametrize("mode", ["partial", "mutate"])
def test_child_partial_or_mutated_configuration_never_reports_constructed(
    tmp_path: Path, mode: str
) -> None:
    """Constructor/configuration failures revoke the grant and actual socket."""
    model.prepare(tmp_path)
    (tmp_path / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    parent, connection = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    parent.settimeout(5)
    outcome = tmp_path / "outcome.txt"
    process = subprocess.Popen(  # noqa: S603 - immutable local protocol fixture and closed fault modes.
        [
            sys.executable,
            "-m",
            "tests.integration.local.shortcut_stock_service_fixture",
            str(connection.fileno()),
            str(directory),
            str(tmp_path),
            str(outcome),
            mode,
        ],
        cwd=Path(__file__).resolve().parents[3],
        pass_fds=(connection.fileno(), directory),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    connection.close()
    try:
        assert model.receive(parent)["phase"] == "constructing"
        assert model.receive(parent)["phase"] == "creating"
        stdout, stderr = process.communicate(timeout=5)
        assert process.returncode != 0, (stdout, stderr)
        assert (
            "partial stock constructor"
            if mode == "partial"
            else "mutated during construction"
        ) in stderr
        assert not (tmp_path / "uinput").exists()
        assert not (tmp_path / "evmapy.socket").exists()
        assert parent.recv(65536) == b""
    finally:
        parent.close()
        os.close(directory)
        if process.poll() is None:
            process.kill()
        try:
            process.communicate(timeout=5)
        finally:
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "filesystem-uid",
        "filesystem-gid",
        "groups",
        "CapInh",
        "CapPrm",
        "CapEff",
        "CapBnd",
        "CapAmb",
        "NoNewPrivs",
        "dumpable",
    ],
)
def test_credential_attestation_rejects_every_retained_authority(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Exercise the real validator with modeled Linux status/prctl boundaries."""
    fields = {
        "Uid": "1000 1000 1000 1000",
        "Gid": "1000 1000 1000 1000",
        "CapInh": "0",
        "CapPrm": "0",
        "CapEff": "0",
        "CapBnd": "0",
        "CapAmb": "0",
        "NoNewPrivs": "1",
    }
    if fault.startswith("Cap"):
        fields[fault] = "1"
    if fault == "filesystem-uid":
        fields["Uid"] = "1000 1000 1000 0"
    if fault == "filesystem-gid":
        fields["Gid"] = "1000 1000 1000 0"
    if fault == "NoNewPrivs":
        fields["NoNewPrivs"] = "0"

    class StatusPath:
        def __init__(self, path: str) -> None:
            assert path == "/proc/self/status"

        def read_text(self) -> str:
            return "\n".join(key + ":\t" + value for key, value in fields.items())

    class Prctl:
        def prctl(self, *arguments: int) -> int:
            assert arguments == (3, 0, 0, 0, 0)
            return int(fault == "dumpable")

    monkeypatch.setattr(child, "Path", StatusPath)
    monkeypatch.setattr(child, "LIBC", Prctl())
    monkeypatch.setattr(os, "getresuid", lambda: (1000, 1000, 1000))
    monkeypatch.setattr(os, "getresgid", lambda: (1000, 1000, 1000))
    monkeypatch.setattr(os, "getgroups", lambda: [0] if fault == "groups" else [1000])
    if fault == "none":
        receipt = child._credentials(uid=1000, gid=1000, groups=[1000])  # noqa: SLF001 - test every actual confinement assertion.
        assert receipt["capabilities"] == 0
        assert receipt["bounding"] == 0
        assert receipt["dumpable"] == 0
    else:
        with pytest.raises(RuntimeError):
            child._credentials(uid=1000, gid=1000, groups=[1000])  # noqa: SLF001 - test every actual confinement assertion.
