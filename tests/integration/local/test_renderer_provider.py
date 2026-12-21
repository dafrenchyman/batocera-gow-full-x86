"""Real object/process and private producer-consumer provider regressions."""

import base64
import copy
import errno
import json
import mmap
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import override
from uuid import uuid4

import pytest

from batocera_gow.host.native_artifacts import (
    ArtifactLimits,
    Artifacts,
    read_private_artifact,
)
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    NativeConfig,
    RetainedEvidence,
    SystemClock,
)
from batocera_gow.host.native_remote import (
    NativeError,
    Operations,
    OwnedState,
    identity,
)
from batocera_gow.host.renderer_provider_observation import (
    ProviderObservation,
    ProviderObservationError,
)
from batocera_gow.host.renderer_provider_remote import observe_provider
from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.renderer_provider import (
    SourceView,
    clock_record,
    collect_bracket,
    mapped_objects,
    namespace_path,
    provider_prerequisites,
)
from batocera_gow.runtime.diagnostics.renderer_provider_contract import (
    ProviderError,
    provider_failure,
    record,
    rows,
    validate_actor_receipt,
    validate_provider_evidence,
)
from batocera_gow.runtime.emulator_lifecycle import ProcessIdentity
from batocera_gow.runtime.input_transport import OwnedProcess
from batocera_gow.runtime.media_catalog import load_catalog
from batocera_gow.runtime.mounted_media import MediaMember, MediaSelection
from batocera_gow.runtime.selection import LEGACY_SELECTION

_HELPERS = Path(__file__).with_name("emulator_probe_helpers")


@pytest.mark.parametrize(
    "change", ["none", "substituted", "owner", "type", "renamed-home"]
)
def test_provider_consumes_original_native_allocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """Only the exact allocation reaches the read-only provider source query."""
    calls: list[tuple[str, ...]] = []

    class LocalOperations(Operations):
        def docker(self, *args: str) -> str:
            calls.append(args)
            return "[]"

    request: dict[str, object] = {
        "action": "allocate",
        "host_root": str(tmp_path),
        "root_pin": identity(tmp_path.stat()),
        "case_id": "provider-allocation-control",
        "token": "provider-allocation-owner",
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "wolf_container": "provider-source-query",
        "api_socket": "unused",
        "timeout": 2,
    }
    allocation = LocalOperations(request).dispatch()
    pin = record(allocation["pin"])
    state = LocalOperations(request).state()
    evidence = state.path / ".native-evidence"
    request.update(action="provider-observe", pin=pin)
    observer = LocalOperations(request)
    if change == "none":
        result = observer.dispatch()
    else:
        checked = OwnedState.checked

        def change_after_validation(
            self: OwnedState, original_pin: dict[str, object]
        ) -> int:
            home = checked(self, original_pin)
            if change == "owner":
                original = identity(evidence.stat())
                original_pin["evidence"] = [*original[:3], original[3] + 1, original[4]]
            elif change == "type":
                evidence.rmdir()
                evidence.touch()
            elif change == "substituted":
                evidence.rename(self.path / "original-evidence")
                evidence.mkdir(mode=0o700)
            else:
                self.path.rename(self.path.with_name("moved-home"))
                evidence.mkdir(parents=True, mode=0o700)
            return home

        # Exercise the real consumer after its home check. A previously checked
        # directory path is not a substitute for that descriptor.
        monkeypatch.setattr(OwnedState, "checked", change_after_validation)
        result = observe_provider(observer, state, pin)
    failure = record(result["failure"])
    if change in ("none", "renamed-home"):
        assert failure["message"] == "Selected provider Wolf identity is ambiguous"
        assert calls == [("inspect", "provider-source-query")]
    else:
        assert calls == []
        if change == "type":
            assert failure["class"] == "NotADirectoryError"
        else:
            assert failure["message"] == "Provider evidence allocation changed"


@pytest.mark.parametrize("fault", ["missing-render", "wrong-type", "inspect-missing"])
def test_provider_preflight_only_classifies_absence_of_the_selected_resource(
    tmp_path: Path, fault: str
) -> None:
    """Retain the selected path's errno without classifying control errors."""
    render = tmp_path / "selected-render"

    class LocalProvider(Operations):
        """Provide the selected inspection shape without a Docker daemon."""

        @override
        def docker(self, *args: str) -> str:
            """Return only read-only fixture observations for the exact target."""
            if args == ("inspect", "fixture-wolf"):
                if fault == "inspect-missing":
                    render.stat()
                return json.dumps(
                    [
                        {
                            "Config": {"Env": ["NVIDIA_DRIVER_VOLUME_NAME=fixture"]},
                            "State": {"Running": True},
                        }
                    ]
                )
            assert args == ("volume", "inspect", "fixture")
            return json.dumps([{"Name": "fixture", "Mountpoint": str(tmp_path)}])

    operations = LocalProvider(
        {
            "action": "provider-preflight",
            "wolf_container": "fixture-wolf",
            "render_node": str(render),
            "timeout": 2,
            "api_socket": "/fixture/unused.sock",
        }
    )
    if fault == "inspect-missing":
        with pytest.raises(FileNotFoundError) as caught:
            operations.dispatch()
        assert caught.value.filename == str(render)
    elif fault == "wrong-type":
        render.touch()
        with pytest.raises(NativeError) as invalid_device:
            operations.dispatch()
        assert isinstance(invalid_device.value.__cause__, ProviderError)
        assert "not a character device" in str(invalid_device.value.__cause__)
    else:
        result = operations.dispatch()
        assert result["status"] == "unavailable"
        assert result["reason"] == "render-device-missing"
        failure = record(result["failure"])
        assert failure["class"] == "FileNotFoundError"
        assert failure["operation"] == "provider-prerequisites"
        assert failure["errno"] == errno.ENOENT
        assert failure["filename"] == str(render)


@contextmanager
def child_files(
    paths: list[Path], *, mapped: bool = False
) -> Iterator[tuple[subprocess.Popen[bytes], OwnedProcess]]:
    """Borrow an actual child pin after its real open/map readiness protocol."""
    helper = "mapped_files.py" if mapped else "descriptor_consumer.py"
    child = subprocess.Popen(  # noqa: S603 - maintained fixture and test-owned file operands, never a shell.
        [sys.executable, "-S", str(_HELPERS / helper), *(str(path) for path in paths)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pin: OwnedProcess | None = None
    try:
        assert child.stdout is not None
        assert child.stdout.readline() == b"ready\n"
        pin = OwnedProcess(child.pid)
        yield child, pin
    finally:
        if child.stdin is not None:
            child.stdin.close()
        child.wait(timeout=3)
        if pin is not None:
            pin.close()
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()


def test_namespace_aliases_stay_inside_actor_root(tmp_path: Path) -> None:
    """Absolute/relative/parent aliases never resolve through the host namespace."""
    root = tmp_path / "actor"
    (root / "usr/nvidia").mkdir(parents=True)
    (root / "usr/lib").mkdir()
    backing = root / "usr/nvidia/implementation.so"
    backing.write_bytes(b"private object metadata fixture")
    (root / "usr/lib/relative.so").symlink_to("../nvidia/implementation.so")
    (root / "usr/lib/absolute.so").symlink_to("/usr/nvidia/implementation.so")
    (root / "usr/lib/broken.so").symlink_to("/unavailable/optional-alias.so")
    assert namespace_path(root, "/usr/lib/relative.so") == backing
    assert namespace_path(root, "/usr/lib/absolute.so") == backing
    with pytest.raises(FileNotFoundError):
        namespace_path(root, "/usr/lib/broken.so").stat()


def test_real_mapped_backing_join_and_replaced_path_refusal(
    tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    """A genuine mapped ELF joins its inode; a misleading replacement cannot."""
    candidates = [
        Path(line.split(maxsplit=5)[5])
        for line in Path("/proc/self/maps").read_text(encoding="utf-8").splitlines()
        if len(line.split(maxsplit=5)) == 6 and "/libm.so" in line
    ]
    assert candidates
    injected = tmp_path / "injected"
    injected.mkdir()
    implementation = injected / "libnvidia-misleading-version.so"
    shutil.copyfile(candidates[0], implementation)
    with child_files([implementation], mapped=True) as (_child, pin):
        source = SourceView(source=injected, destination=str(injected))
        acquisition_error: PermissionError | None = None
        observed: list[dict[str, object]] = []
        try:
            observed = mapped_objects(
                pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=(source,)
            )
        except PermissionError as error:
            # No extra observer privilege is authorized. This genuinely checks
            # acquisition refusal on kernels that restrict followed map_files.
            acquisition_error = error
        if acquisition_error is not None:
            assert acquisition_error.errno in (1, 13)
            request.node.user_properties.append(
                ("mapped_backing_acquisition", "unavailable")
            )
            return
        request.node.user_properties.append(("mapped_backing_acquisition", "complete"))
        selected = [obj for obj in observed if obj["path"] == str(implementation)]
        assert len(selected) == 1
        obj = selected[0]
        info = implementation.stat()
        assert obj["maps_identity"] == [info.st_dev, info.st_ino]
        assert obj["map_files_identity"] == obj["actor_root_identity"]
        assert record(obj["source"])["kind"] == "injected"
        replacement = injected / "replacement"
        replacement.write_bytes(b"not the mapped implementation")
        replacement.replace(implementation)
        with pytest.raises((ProviderError, FileNotFoundError)):
            mapped_objects(
                pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=(source,)
            )


def test_mapped_objects_distinguishes_unmapped_from_unreadable_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a missing range allows a new sample; a failed lookup alone does not."""
    path = tmp_path / "libGL-owned.so"
    path.write_bytes(bytes(mmap.PAGESIZE))
    with child_files([path], mapped=True) as (child, pin):
        proc = Path(f"/proc/{pin.pid}")
        maps = proc / "maps"
        line = next(
            line
            for line in maps.read_text(encoding="utf-8").splitlines()
            if line.endswith(f" {path}")
        )
        backing = proc / "map_files" / line.split()[0]
        backing.lstat()
        stdin, stdout = child.stdin, child.stdout
        assert stdin is not None
        assert stdout is not None
        original = Path.stat
        withdraw = False

        def missing(item: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            if item == backing:
                if withdraw:
                    stdin.write(b"unmap\n")
                    stdin.flush()
                    assert select.select([stdout], [], [], 1)[0]
                    assert stdout.readline() == b"unmapped\n"
                else:
                    raise FileNotFoundError(2, "map_files inaccessible", str(item))
            return original(item, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(Path, "stat", missing)
        with pytest.raises(FileNotFoundError, match="map_files inaccessible"):
            mapped_objects(pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=())

        class MappedCollector:
            """Observe this child mapping without requiring a stock actor receipt."""

            def __init__(self) -> None:
                self.receipt: dict[str, object] = {}
                self.aliases: list[dict[str, object]] = []

            def sample(self) -> dict[str, object]:
                """Acquire the actual owned process's current mappings."""
                return {
                    "objects": mapped_objects(
                        pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=()
                    ),
                    "devices": [],
                }

        withdraw = True
        proof = collect_bracket(
            collector=MappedCollector(),
            boundary=tmp_path / "unpublished",
            deadline=time.monotonic() + 0.2,
        )
        withdrawal = record(proof["last_withdrawn_range"])
        assert withdrawal["operation"] == "acquire-provider-sample"
        (cause,) = rows(withdrawal["causes"])
        assert record(cause)["class"] == "FileNotFoundError"
        assert pin.valid()


def test_host_node_without_actor_render_device_is_not_gpu_proof(tmp_path: Path) -> None:
    """A genuine character device does not become DRM merely by being open."""
    with Path("/dev/null").open("rb") as stream:
        assert os.fstat(stream.fileno()).st_rdev == Path("/dev/null").stat().st_rdev
        with pytest.raises(ProviderError, match="DRM"):
            provider_prerequisites(
                render_node=Path("/dev/null"),
                sources=(SourceView(source=tmp_path, destination=str(tmp_path)),),
            )


def test_observed_media_requires_original_actor_open_member(tmp_path: Path) -> None:
    """Prepared media/argv cannot manufacture a consumed-selection artifact."""
    media = tmp_path / "selected.chd"
    media.write_bytes(b"disposable selected member")
    wrong = tmp_path / "unselected.chd"
    wrong.write_bytes(b"another member")
    info = media.stat()
    selection = MediaSelection(
        system="psx",
        entry=media.name,
        members=(
            MediaMember(
                relative_path=media.name,
                identity=(info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns),
                size=info.st_size,
            ),
        ),
        identity="b" * 32,
    )
    probe = EmulatorProbe(tmp_path, case="psx-duckstation", roms_view=tmp_path)
    probe.selection = selection
    with child_files([wrong]) as (_wrong_child, wrong_pin):
        probe.emulator_identity = ProcessIdentity(wrong_pin.pid, wrong_pin.start)
        assert probe.selected_disc_access({}) is False
        assert not (tmp_path / "observed-selection.json").exists()
    with child_files([media]) as (_selected_child, selected_pin):
        wrong.replace(media)
        with child_files([media]) as (_replacement, replacement_pin):
            probe.emulator_identity = ProcessIdentity(
                replacement_pin.pid, replacement_pin.start
            )
            assert probe.selected_disc_access({}) is False
            assert not (tmp_path / "observed-selection.json").exists()
        probe.emulator_identity = ProcessIdentity(selected_pin.pid, selected_pin.start)
        assert probe.selected_disc_access({}) is True
        assert probe.selected_disc_access({}) is True
        observed = json.loads((tmp_path / "observed-selection.json").read_bytes())
        assert observed["identity"] == selection.identity
        assert record(probe.result["media_consumption"])["actor"] == {
            "pid": selected_pin.pid,
            "start": selected_pin.start,
        }


@pytest.mark.parametrize("mode", ["missed", "malformed", "failed-exit"])
def test_actual_observer_exit_payload_eof_do_not_replace_target_coverage(
    mode: str,
) -> None:
    """Real child bytes and wait/EOF facts survive without invented target proof."""
    observer = ProviderObservation(
        command=[sys.executable, "-S", str(_HELPERS / "provider_exchange.py"), mode],
        request={"action": "provider-observe"},
        deadline=time.monotonic() + 3,
    )
    result = observer.finish()
    assert result["diagnostics"] == "failed"
    assert result["stderr"] == b"unclassified provider fixture bytes\x00\xff\n"
    assert result["exchange"]["exit_observed"] is True
    assert result["exchange"]["stdout_eof"] is True
    assert result["exchange"]["stderr_eof"] is True
    assert result["exchange"]["settled"] is True
    assert result["exchange"]["returncode"] == (17 if mode == "failed-exit" else 0)
    if mode != "malformed":
        assert result["exchange"]["payload_received"] is True
        assert "proof" in result
        assert result["proof"]["coverage"] == "missed"


def _receipt() -> dict[str, object]:
    clock = clock_record()
    pidns = [1, 100]
    mntns = [1, 200]
    return {
        "schema": 1,
        "clock": clock,
        "observed_ns": 1,
        "actor": {
            "pid": 20,
            "parent": 10,
            "start": 200,
            "pid_namespace": pidns,
            "mount_namespace": mntns,
            "executable": [2, 300],
        },
        "launcher": {
            "pid": 10,
            "parent": 1,
            "start": 100,
            "pid_namespace": pidns,
            "mount_namespace": mntns,
            "executable": [2, 301],
        },
        "media": "/userdata/roms/private.chd",
        "media_identity": "b" * 32,
        "argv": [
            "/usr/bin/duckstation-qt",
            "-batch",
            "-nogui",
            "--",
            "/userdata/roms/private.chd",
        ],
        "launcher_argv": [
            "/usr/bin/python3",
            "/usr/bin/emulatorlauncher",
            "-system",
            "psx",
            "-emulator",
            "duckstation",
            "-core",
            "duckstation",
            "-rom",
            "/userdata/roms/private.chd",
        ],
        "launch_route": "stock-configgen",
        "game_start": None,
        "renderer": "Vulkan",
    }


@pytest.mark.parametrize(
    "mutation", ["helper", "media", "parent", "start", "namespace"]
)
def test_selected_actor_contract_refuses_helpers_and_replacements(
    mutation: str,
) -> None:
    """Names/version text cannot replace stock media/creator/kernel lifetime."""
    receipt = _receipt()
    validate_actor_receipt(receipt)
    if mutation == "helper":
        receipt["argv"] = ["/usr/bin/duckstation-qt", "-version"]
    elif mutation == "media":
        receipt["media"] = "/userdata/roms/wrong.chd"
    elif mutation == "parent":
        record(receipt["actor"])["parent"] = 11
    elif mutation == "start":
        record(receipt["actor"])["start"] = 99
    else:
        record(receipt["actor"])["pid_namespace"] = [1, 101]
    with pytest.raises(ProviderError):
        validate_actor_receipt(receipt)


def test_incomplete_bracket_cannot_be_hidden_by_a_passing_renderer() -> None:
    """Strict consumer rejects incomplete provider acquisition before pass flags."""
    receipt = _receipt()
    proof = {"schema": 1, "status": "failed", "coverage": "missed", "receipt": receipt}
    report = {"status": "passed", "renderer": {"active": "Vulkan"}}
    with pytest.raises(ProviderError, match="did not complete"):
        validate_provider_evidence(copy.deepcopy(proof), report)


def _structured_bracket(tmp_path: Path) -> tuple[dict[str, object], dict[str, object]]:
    """Model retained wire shape with real file/dev_t facts, not native GPU proof."""
    receipt = _receipt()
    provider = tmp_path / "libnvidia-misleading-615.so"
    provider.write_bytes(b"structured consumer fixture only")
    info = provider.stat()
    root_info = tmp_path.stat()
    obj = {
        "path": "/usr/nvidia/libnvidia-misleading-615.so",
        "maps_identity": [info.st_dev, info.st_ino],
        "map_files_identity": [info.st_dev, info.st_ino],
        "actor_root_identity": [info.st_dev, info.st_ino],
        "mount": {
            "id": 1,
            "root": "/",
            "point": "/usr/nvidia",
            "filesystem": "fixture",
            "source": "fixture-volume",
        },
        "source": {
            "kind": "injected",
            "identity": [info.st_dev, info.st_ino],
            "root_identity": [root_info.st_dev, root_info.st_ino],
            "path": str(provider),
        },
    }
    # The device number is from a real character device. The structured sysfs
    # fixture exercises retained joins only, not host GPU acquisition.
    devt = Path("/dev/null").stat().st_rdev
    major, minor = os.major(devt), os.minor(devt)
    device = {
        "major": major,
        "minor": minor,
        "fds": [3],
        "sysfs": {
            "major": major,
            "minor": minor,
            "subsystem": "drm",
            "pci_slot": "0000:01:00.0",
            "vendor": "0x10de",
            "device": "0x2204",
            "driver": "fixture",
            "device_path": "/sys/fixture",
        },
        "kernel": {"release": os.uname().release},
    }
    before = {
        "actor": receipt["actor"],
        "clock": receipt["clock"],
        "started_ns": 10,
        "ended_ns": 20,
        "live": True,
        "objects": [obj],
        "devices": [device],
        "publication_before": None,
        "publication_after": None,
    }
    after = copy.deepcopy(before)
    after.update(
        started_ns=30,
        ended_ns=40,
        publication_before=[1, 400],
        publication_after=[1, 400],
    )
    boundary = {
        "case": "psx-duckstation-vulkan",
        "boundary": "before-chord",
        "status": "incomplete",
        "clock": receipt["clock"],
        "emulator": {"pid": 20, "start": 200, "live": True},
        "launcher": {"pid": 10, "start": 100, "code": None},
    }
    proof: dict[str, object] = {
        "schema": 1,
        "status": "complete",
        "coverage": "observed",
        "receipt": receipt,
        "before": before,
        "after": after,
        "boundary": boundary,
        "boundary_identity": [1, 400],
        "selected_device": [major, minor],
        "source_roots": [
            {
                "source": str(tmp_path),
                "destination": "/usr/nvidia",
                "identity": [root_info.st_dev, root_info.st_ino],
            }
        ],
        "limits": [
            "non-atomic",
            "loaded-objects-not-exclusive-execution",
            "transients-not-excluded",
        ],
    }
    report: dict[str, object] = {
        "case": "psx-duckstation-vulkan",
        "media": {"identity": "b" * 32},
        "transition": {
            "emulator": {"pid": 20, "start": 200},
            "native_guide_start": True,
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
        },
        "renderer": {"pid": 20, "start": 200, "selected": "Vulkan", "active": "Vulkan"},
    }
    return proof, report


@pytest.mark.parametrize(
    "mutation",
    [
        "map",
        "root",
        "source",
        "gpu",
        "selected-gpu",
        "source-root",
        "bracket",
        "actor",
        "clock",
        "renderer",
        "exit",
    ],
)
def test_retained_join_rejects_missing_changed_source_device_and_lifetime(  # noqa: C901 - independent retained-proof mutations stay explicit.
    tmp_path: Path,
    mutation: str,
) -> None:
    """A valid structured join cannot hide independently changed required facts."""
    proof, report = _structured_bracket(tmp_path)
    validate_provider_evidence(proof, report)
    sample = record(proof["after"])
    objects = sample["objects"]
    devices = sample["devices"]
    assert isinstance(objects, list)
    assert isinstance(devices, list)
    obj = record(objects[0])
    if mutation == "map":
        obj["map_files_identity"] = [1, 999]
    elif mutation == "root":
        obj["actor_root_identity"] = [1, 999]
    elif mutation == "source":
        record(obj["source"])["identity"] = [1, 999]
    elif mutation == "gpu":
        record(record(devices[0])["sysfs"])["minor"] = 999
    elif mutation == "selected-gpu":
        proof["selected_device"] = [226, 999]
    elif mutation == "source-root":
        record(obj["source"])["root_identity"] = [1, 999]
    elif mutation == "bracket":
        sample["publication_before"] = None
    elif mutation == "actor":
        sample["actor"] = {**record(sample["actor"]), "start": 201}
    elif mutation == "clock":
        sample["clock"] = {**record(sample["clock"]), "time_namespace": [1, 999]}
    elif mutation == "renderer":
        record(report["renderer"])["active"] = "OpenGL"
    else:
        record(report["transition"])["same_emulator_exited"] = False
    with pytest.raises(ProviderError):
        validate_provider_evidence(proof, report)


def test_provider_version_like_names_are_not_identity_gates(tmp_path: Path) -> None:
    """Loaded image and injected objects stay distinct despite misleading names."""
    proof, report = _structured_bracket(tmp_path)
    before, after = record(proof["before"]), record(proof["after"])
    for sample in (before, after):
        objects = sample["objects"]
        assert isinstance(objects, list)
        record(objects[0])["path"] = "/usr/nvidia/libimplementation-any-name.so"
        stock = tmp_path / "stock-570.so"
        if not stock.exists():
            stock.write_bytes(b"separate image object")
        info = stock.stat()
        objects.append(
            {
                "path": "/usr/lib/stock-570.so",
                "maps_identity": [info.st_dev, info.st_ino],
                "map_files_identity": [info.st_dev, info.st_ino],
                "actor_root_identity": [info.st_dev, info.st_ino],
                "mount": {
                    "id": 2,
                    "root": "/",
                    "point": "/",
                    "filesystem": "overlay",
                    "source": "overlay",
                },
                "source": {"kind": "image", "identity": [info.st_dev, info.st_ino]},
            }
        )
    validate_provider_evidence(proof, report)


def test_provider_failure_keeps_nested_original_errno_and_private_operands(
    tmp_path: Path,
) -> None:
    """A translated join refusal retains the actual missing backing operation."""
    missing = tmp_path / "private-mapped-source"
    with pytest.raises(FileNotFoundError) as original:
        missing.stat()
    message = "Provider mapped source acquisition failed"
    with pytest.raises(ProviderError, match=message) as translated:
        raise ProviderError(message) from original.value
    failure = provider_failure("map-files-source-join", translated.value)
    assert failure["operation"] == "map-files-source-join"
    causes = failure["causes"]
    assert isinstance(causes, list)
    assert record(causes[0])["class"] == "FileNotFoundError"
    assert record(causes[0])["errno"] == 2
    assert record(causes[0])["filename"] == str(missing)


def test_observer_deadline_only_tightens_original_host_budget() -> None:
    """A readiness transition cannot restart or enlarge observation time."""
    original_deadline = time.monotonic() + 3
    observer = ProviderObservation(
        command=[
            sys.executable,
            "-S",
            str(_HELPERS / "provider_exchange.py"),
            "missed",
        ],
        request={"action": "provider-observe"},
        deadline=original_deadline,
    )
    observer.limit_deadline(original_deadline + 60)
    assert observer.deadline == original_deadline
    observer.limit_deadline(original_deadline - 0.5)
    result = observer.finish()
    assert result["exchange"]["deadline"] == original_deadline - 0.5
    assert result["exchange"]["deadline_owner"] == "original-host-scenario"
    assert result["exchange"]["settled"] is True
    assert result["diagnostics"] == "failed"


def test_expired_observer_keeps_real_partial_bytes_through_owned_cleanup() -> None:
    """Deadline failure preserves buffered original bytes and distinct settlement."""
    with tempfile.TemporaryDirectory(prefix="g13p.", dir="/tmp") as temporary:
        address = str(Path(temporary) / "ready.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(address)
            listener.listen(1)
            listener.settimeout(2)
            observer = ProviderObservation(
                command=[
                    sys.executable,
                    "-S",
                    str(_HELPERS / "provider_exchange.py"),
                    "partial",
                ],
                request={"action": "provider-observe", "ready_socket": address},
                deadline=time.monotonic() + 3,
            )
            try:
                connection, _address = listener.accept()
                with connection:
                    connection.settimeout(2)
                    assert connection.recv(6) == b"ready\n"
                    observer.limit_deadline(time.monotonic() - 1)
                    partial_stdout: bytes | None = None
                    try:
                        result = observer.finish()
                    except ProviderObservationError as error:
                        partial_stdout = error.result["stdout"]
                        result = observer.finish(abort=True, cleanup_timeout=2)
                if partial_stdout is not None:
                    assert result["stdout"].startswith(partial_stdout)
                assert result["stdout"] == b"{private incomplete provider payload"
                assert (
                    result["stderr"] == b"unclassified provider fixture bytes\x00\xff\n"
                )
                assert result["diagnostics"] == "failed"
                assert result["exchange"]["settled"] is True
                assert result["exchange"]["payload_received"] is False
            finally:
                observer.finish(abort=True, cleanup_timeout=2)


class _CallbackTransport(RetainedEvidence):
    """Refuse native effects while running a real finite observation child."""

    def observation_command(self) -> list[str]:
        """Use the maintained private protocol failure fixture, never SSH/root."""
        return [sys.executable, "-S", str(_HELPERS / "provider_exchange.py"), "missed"]

    def control_prefix(self) -> bytes:
        """The direct owned fixture has no delivered source bundle."""
        return b""


class _CallbackCoordinator(Coordinator):
    """Exercise provider callbacks without starting a native session."""

    def begin_observation(self, case: NativeCase) -> None:
        """Invoke the owned child with the configured observation command."""
        self._start_provider(case)

    def finish_observation(self, case: NativeCase, *, abort: bool = False) -> None:
        """Retain settlement and private child bytes through the real callback."""
        self._settle_provider(case, abort=abort)


def _callback_owner(artifacts: Artifacts) -> _CallbackCoordinator:
    """Construct the real callback owner with effect-refusing retained transport."""
    project = Path(__file__).resolve().parents[3]
    config = NativeConfig(
        target_kind="ssh",
        target="fixture-only",
        target_identity=None,
        image="sha256:" + "a" * 64,
        source="worktree",
        stock_sha256="b" * 64,
        roots=None,
        inventory={"/usr/bin/python3": {}},
        render_node=None,
        video_caps=None,
        selectors=("system/packaged-runtime",),
        session_required=False,
        project_root=project,
        image_selection=LEGACY_SELECTION,
        build_id="c" * 32,
        catalog=load_catalog(
            project / "tests/assets/media/stock-es_systems-v43.1.cfg",
            selection=LEGACY_SELECTION,
        ),
    )
    return _CallbackCoordinator(
        config=config,
        transport=RetainedEvidence(artifacts.path),
        clock=SystemClock(),
        artifacts=artifacts,
        run_id=uuid4().hex,
    )


def test_real_owner_callback_retains_child_bytes_and_rejects_missed_target(
    tmp_path: Path,
) -> None:
    """The actual callback publishes independent child facts, never a GPU pass."""
    with Artifacts(tmp_path / "evidence", uuid4().hex) as artifacts:
        owner = _callback_owner(artifacts)
        owner.transport = _CallbackTransport(artifacts.path)
        case = NativeCase(
            name="psx-duckstation",
            case_id=uuid4().hex,
            token=uuid4().hex,
            payload={},
            runner={},
            report={"status": "passed"},
        )
        owner.begin_observation(case)
        owner.finish_observation(case)
        saved = json.loads(
            read_private_artifact(
                artifacts.path / "psx-duckstation-provider-observer-private.json"
            )
        )
        assert (
            base64.b64decode(saved["stderr_base64"])
            == b"unclassified provider fixture bytes\x00\xff\n"
        )
        assert (
            json.loads(base64.b64decode(saved["stdout_base64"]))["result"]["coverage"]
            == "missed"
        )
        assert saved["exchange"]["exit_observed"] is True
        assert saved["exchange"]["stdout_eof"] is True
        assert saved["exchange"]["stderr_eof"] is True
        assert saved["exchange"]["settled"] is True
        assert case.provider_settled is True
        assert case.diagnostic_failures[0]["operation"] == "acquire-renderer-provider"


@pytest.mark.parametrize("publication_available", [True, False])
def test_real_owner_callback_preserves_unsettled_failure_and_partial_output(
    tmp_path: Path,
    *,
    publication_available: bool,
) -> None:
    """Original unsettled child failure survives publication refusal and cleanup."""
    limits = ArtifactLimits() if publication_available else ArtifactLimits(artifact=128)
    with Artifacts(tmp_path / "evidence", uuid4().hex, limits=limits) as artifacts:
        owner = _callback_owner(artifacts)
        with tempfile.TemporaryDirectory(prefix="g13c.", dir="/tmp") as temporary:
            address = str(Path(temporary) / "ready.sock")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(address)
                listener.listen(1)
                listener.settimeout(2)
                observer = ProviderObservation(
                    command=[
                        sys.executable,
                        "-S",
                        str(_HELPERS / "provider_exchange.py"),
                        "partial-held",
                    ],
                    request={"action": "provider-observe", "ready_socket": address},
                    deadline=time.monotonic() + 3,
                )
                case = NativeCase(
                    name="psx-duckstation",
                    case_id=uuid4().hex,
                    token=uuid4().hex,
                    payload={},
                    runner={},
                    report={"status": "passed"},
                    provider_observer=observer,
                )
                try:
                    connection, _address = listener.accept()
                    with connection:
                        connection.settimeout(2)
                        assert connection.recv(6) == b"ready\n"
                        observer.limit_deadline(time.monotonic() - 1)
                        with pytest.raises(
                            NativeError, match="settlement is unresolved"
                        ) as caught:
                            owner.finish_observation(case)
                        assert isinstance(
                            caught.value.__cause__, ProviderObservationError
                        )
                        assert (
                            owner.interrupted
                            == "Provider observer settlement is unresolved"
                        )
                        assert case.provider_settled is False
                        assert not (
                            artifacts.path
                            / "psx-duckstation-provider-observer-private.json"
                        ).exists()
                        if publication_available:
                            assert (
                                artifacts.path
                                / (
                                    "psx-duckstation-"
                                    "provider-observer-partial-private.json"
                                )
                            ).is_file()
                        else:
                            assert any(
                                failure["operation"] == "retain-provider-partial-output"
                                for failure in case.diagnostic_failures
                            )
                    result = observer.finish(abort=True, cleanup_timeout=2)
                    assert result["stdout"] == b"{private incomplete provider payload"
                    assert (
                        result["stderr"]
                        == b"unclassified provider fixture bytes\x00\xff\n"
                    )
                    assert result["exchange"]["settled"] is True
                    if publication_available:
                        owner.finish_observation(case, abort=True)
                        saved = json.loads(
                            read_private_artifact(
                                artifacts.path
                                / "psx-duckstation-provider-observer-private.json"
                            )
                        )
                        assert (
                            base64.b64decode(saved["stdout_base64"]) == result["stdout"]
                        )
                        assert (
                            base64.b64decode(saved["stderr_base64"]) == result["stderr"]
                        )
                        assert case.provider_settled is True
                        assert (
                            owner.interrupted
                            == "Provider observer settlement is unresolved"
                        )
                finally:
                    observer.finish(abort=True, cleanup_timeout=2)
