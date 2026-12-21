"""Exercise native state ownership on real temporary filesystems."""

import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.native_remote import (
    NativeError,
    Operations,
    OwnedState,
    identity,
    open_directory,
    startup_processes,
)
from batocera_gow.host.native_transport import validate_native_transport
from batocera_gow.runtime.media_catalog import load_catalog
from batocera_gow.runtime.mounted_media import (
    MediaError,
    inspect_media,
    select_media,
    write_selection,
)
from batocera_gow.runtime.native_checks import qualified_input
from batocera_gow.runtime.native_diagnostics import input_permitted
from batocera_gow.runtime.resources import publish_bytes, publish_json
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.privileged_coverage import fixture_command

from .test_native_integration import fixture_record, legacy_transport_receipts


def test_exclusive_allocation_and_removal_preserve_foreign_state(
    tmp_path: Path,
) -> None:
    """Only a matching run allocation can authorize recursive removal."""
    foreign = tmp_path / "profile-data" / "user" / "WolfExperimental"
    foreign.mkdir(parents=True)
    (foreign / "save").write_text("keep", encoding="utf-8")
    state = OwnedState(tmp_path, "a" * 32, "secret-owner", os.getuid(), os.getgid())
    pin = state.allocate()
    (state.path / "userdata").mkdir()
    (state.path / "userdata" / "save").write_text("test", encoding="utf-8")
    with pytest.raises((FileExistsError, NativeError)):
        state.allocate()
    state.remove(pin)
    assert not state.path.exists()
    assert (foreign / "save").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("run_id", ["../foreign", "/absolute", "", "a/b", "."])
def test_traversal_never_allocates(tmp_path: Path, run_id: str) -> None:
    """Names cannot escape the dedicated test-runs parent."""
    with pytest.raises(NativeError):
        OwnedState(tmp_path, run_id, "token", os.getuid(), os.getgid())
    assert list(tmp_path.iterdir()) == []


def test_replaced_home_is_retained(tmp_path: Path) -> None:
    """A valid ownership token does not override an inode replacement."""
    state = OwnedState(tmp_path, "b" * 32, "token", os.getuid(), os.getgid())
    pin = state.allocate()
    original = state.path.with_name("original")
    state.path.rename(original)
    state.path.mkdir()
    (state.path / "foreign").write_text("keep", encoding="utf-8")
    with pytest.raises(NativeError):
        state.remove(pin)
    assert (state.path / "foreign").exists()
    assert original.exists()


def test_symlinked_parent_and_replaced_marker_are_refused(tmp_path: Path) -> None:
    """Rejected links never authorize removing their foreign targets."""
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    (root / "test-runs").symlink_to(foreign, target_is_directory=True)
    state = OwnedState(root, "c" * 32, "token", os.getuid(), os.getgid())
    with pytest.raises((OSError, NativeError)):
        state.allocate()
    assert list(foreign.iterdir()) == []
    (root / "test-runs").unlink()
    pin = state.allocate()
    marker = state.path / ".native-owner"
    marker.unlink()
    marker.symlink_to(foreign / "precious")
    with pytest.raises((OSError, NativeError)):
        state.remove(pin)
    assert state.path.exists()


def test_directory_open_refuses_intermediate_symlink(tmp_path: Path) -> None:
    """Anchoring every component is stronger than checking the leaf only."""
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    with pytest.raises(NotADirectoryError):
        open_directory(tmp_path / "link" / "child")
    descriptor = open_directory(tmp_path / "real")
    try:
        assert identity(os.fstat(descriptor)) == identity((tmp_path / "real").stat())
    finally:
        os.close(descriptor)


def test_atomic_report_publication_preserves_existing_evidence(tmp_path: Path) -> None:
    """A completed JSON file appears only once and cannot replace any file."""
    path = tmp_path / "report.json"
    publish_json(path, {"status": "passed"})
    original = path.read_bytes()
    assert path.stat().st_mode & 0o077 == 0
    assert not path.with_name("report.json.partial").exists()
    with pytest.raises(FileExistsError):
        publish_json(path, {"status": "different"})
    assert path.read_bytes() == original
    assert not path.with_name("report.json.partial").exists()


def test_serialization_failure_cannot_publish_partial_report(tmp_path: Path) -> None:
    """Invalid observations never become a visible completion marker."""
    with pytest.raises(TypeError):
        publish_json(tmp_path / "report.json", {"invalid": object()})
    assert list(tmp_path.iterdir()) == []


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
                Path(__file__).with_name("native_executable_fixtures")
                / "check_input_permission.py"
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


@pytest.mark.parametrize("image_profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "catalog",
        "media",
        "selection",
        "system",
        "profile",
        "writable-firmware",
        "image-selection",
    ],
)
# Keep the complete stock replay and each real filesystem mutation in one scenario.
def test_installed_qualified_replay_uses_selected_stock_catalog(  # noqa: PLR0915
    tmp_path: Path, damage: str, image_profile: str
) -> None:
    """Real packaged readers bind paths, stock structure and controller mapping."""
    installed = tmp_path / "opt/gow-full-x86"
    installed.mkdir(parents=True)
    packaged = profile_selection(image_profile)
    (installed / "image-selection.json").write_text(
        json.dumps(packaged.record()), encoding="utf-8"
    )
    catalog = tmp_path / "usr/share/emulationstation/es_systems.cfg"
    catalog.parent.mkdir(parents=True)
    catalog.write_bytes(
        (
            Path("tests/assets/media") / StockContract(packaged).catalog_asset
        ).read_bytes()
    )
    roms = tmp_path / "home/retro/userdata/roms"
    (roms / "nes").mkdir(parents=True)
    (tmp_path / "userdata").symlink_to(roms.parent, target_is_directory=True)
    media = roms / "nes/synthetic.nes"
    media.write_bytes(b"not executable console content")
    selection = select_media(
        inspect_media(load_catalog(catalog, selection=packaged).system("nes"), roms),
        lambda _count: 0,
    )
    replay = tmp_path / "home/retro/.native-replay"
    replay.mkdir(parents=True, mode=0o700)
    write_selection(replay / "selection.json", selection)
    template = installed / "suite-es-input.cfg"
    template.write_text("synthetic mapping {guid}", encoding="utf-8")
    definition = installed / "suite-gamepad.json"
    definition.write_text("synthetic controller definition", encoding="utf-8")
    expected: dict[str, object] = {
        "image_selection": packaged.record(),
        "backend": "libretro",
        "system": selection.system,
        "media": {"identity": selection.identity},
        "profile": {
            "guid": "a" * 32,
            "mapping": "synthetic mapping " + "a" * 32,
            "template": "/opt/gow-full-x86/suite-es-input.cfg",
            "definition": "/opt/gow-full-x86/suite-gamepad.json",
        },
    }
    if damage == "image-selection":
        expected["image_selection"] = {}
    if damage == "catalog":
        catalog.write_text("<systemList><system>", encoding="utf-8")
    elif damage == "media":
        media.write_bytes(b"changed synthetic content")
    elif damage == "selection":
        alternate = roms / "nes/alternate.nes"
        alternate.write_bytes(b"different synthetic non-ROM content")
        replacement = select_media(
            inspect_media(
                load_catalog(catalog, selection=packaged).system("nes"), roms
            ),
            lambda _count: 0,
        )
        (replay / "selection.json").unlink()
        write_selection(replay / "selection.json", replacement)
    elif damage == "system":
        expected["system"] = "snes"
    elif damage == "profile":
        template.write_text("changed mapping", encoding="utf-8")
    elif damage == "writable-firmware":
        expected["backend"] = "xemu"
        bios = tmp_path / "userdata/bios"
        bios.mkdir()
        (bios / "mcpx_1.0.bin").write_bytes(b"synthetic non-firmware")
        (bios / "Complex_4627.bin").write_bytes(b"synthetic non-firmware")
        hdd = tmp_path / "usr/share/xemu/data/xbox_hdd.qcow2"
        hdd.parent.mkdir(parents=True)
        hdd.write_bytes(b"synthetic non-firmware")
        expected["prerequisites"] = {
            "mcpx": {"identity": "/userdata/bios/mcpx_1.0.bin"},
            "bios": {"identity": "/userdata/bios/Complex_4627.bin"},
            "hdd": {"source_identity": "/usr/share/xemu/data/xbox_hdd.qcow2"},
        }
    errors = {
        "catalog": MediaError,
        "media": MediaError,
        "writable-firmware": ValueError,
    }
    if damage in errors:
        with pytest.raises(errors[damage]):
            qualified_input(expected, root=tmp_path)
    else:
        assert qualified_input(expected, root=tmp_path) is (damage == "none")
    assert not (tmp_path / "home/retro/.native-control/lease").exists()


def test_qualified_reader_process_refuses_private_malformed_request(
    tmp_path: Path,
) -> None:
    """The installed process returns only a refusal for malformed private input."""
    # Fixed installed module argv; private input travels only over stdin.
    process = subprocess.run(
        [sys.executable, "-B", "-m", "batocera_gow.runtime.native_checks", "qualified"],
        input=json.dumps({"private": str(tmp_path / "private-title")}),
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert process.returncode == 0
    assert json.loads(process.stdout) == {"matched": False}
    assert process.stderr == ""


def test_partial_allocation_failure_removes_only_new_owned_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failed ownership setup removes its partial allocation, never foreign data."""
    foreign = tmp_path / "test-runs" / "foreign"
    foreign.mkdir(parents=True)
    (foreign / "save").write_bytes(b"keep foreign state")
    state = OwnedState(tmp_path, "f" * 32, "owner", os.getuid(), os.getgid())

    def refuse_ownership(
        _path: str,
        _uid: int,
        _gid: int,
        *,
        dir_fd: int,
        follow_symlinks: bool,
    ) -> None:
        """Fail a real ownership boundary after partial state has been created.

        Args:
            _path: Child selected by the allocator for ownership setup.
            _uid: Intended application user.
            _gid: Intended application group.
            dir_fd: Open descriptor anchoring the newly allocated home.
            follow_symlinks: Whether the allocator would follow a child link.

        Raises:
            OSError: Always, to simulate failed filesystem ownership setup.
        """
        assert not follow_symlinks
        assert os.stat(".native-control", dir_fd=dir_fd).st_ino
        message = "Synthetic ownership setup failure"
        raise OSError(message)

    monkeypatch.setattr(os, "chown", refuse_ownership)
    with pytest.raises(OSError, match="Synthetic ownership setup failure"):
        state.allocate()
    assert not state.path.exists()
    assert (foreign / "save").read_bytes() == b"keep foreign state"


def test_owned_native_menu_evidence_is_collectable_without_broadening_file_access(
    tmp_path: Path,
) -> None:
    """Real pinned private files cross the helper; arbitrary names still refuse."""
    state = OwnedState(tmp_path, "f" * 32, "token", os.getuid(), os.getgid())
    pin = state.allocate()
    names = [
        "retroarch-wayland.png",
        "retroarch-wayland.log",
        "retroarch-x11.png",
        "retroarch-x11.log",
        "mrboom-launcher-private.json",
        "xenia-failure-log-private.json",
        "xenia-failure-setup-leaf-private.json",
    ]
    for name in names:
        publish_bytes(state.path / ".native-evidence" / name, name.encode())
    operation = Operations(
        {
            "timeout": 2,
            "files": names,
            "wolf_container": "unused-filesystem-only",
            "api_socket": str(tmp_path / "unused.sock"),
        }
    )

    result = operation.collect_evidence(state, pin)

    files = result["files"]
    assert isinstance(files, dict)
    assert {name: base64.b64decode(value) for name, value in files.items()} == {
        name: name.encode() for name in names
    }
    operation.request["files"] = ["../foreign"]
    with pytest.raises(NativeError, match="Invalid selected evidence"):
        operation.collect_evidence(state, pin)
    state.remove(pin)
    assert not state.path.exists()


def test_stock44_startup_roles_exclude_private_arguments() -> None:
    """Actual44 executable/script shapes retain roles without exposing argv."""
    observed = startup_processes(
        b"PID PPID UID COMMAND\n"
        b"10 1 1000 /usr/bin/python3.14 /opt/gow-full-x86/runtime.py "
        b"native-client private\n"
        b"11 1 1000 /usr/bin/python3.14 /opt/gow-full-x86/stock_hotkeys.py private\n"
        b"13 1 1000 /usr/bin/python3.14 /opt/gow-full-x86/native_frontend.py private\n"
        b"14 1 1000 /usr/bin/labwc private\n"
        b"15 1 0 /sbin/udevd --resolve-names=never\n",
        "complete",
    )

    assert observed["status"] == "complete"
    roles = observed["roles"]
    assert isinstance(roles, list)
    assert [role["role"] for role in roles] == [
        "runtime-native-client",
        "stock-hotkeys",
        "frontend-observer",
        "window-manager",
        "stock-udev",
    ]
    assert "private" not in json.dumps(observed)


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "duplicate-environment",
        "control-mode",
        "control-pin",
        "collision",
        "dead-init",
    ],
)
def test_keyboard_seed_publication_pins_real_root_state_and_closes_actual_pidfd(
    tmp_path: Path, fault: str
) -> None:
    """Only the Docker/image boundary is modeled; ownership, files and PID are real."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root-owned request publication requires sudo")
    fixture = (
        Path(__file__).with_name("native_executable_fixtures") / "keyboard_seed.py"
    )
    completed = subprocess.run(  # noqa: S603 - fixed maintained root fixture; bounded owned filesystem/process only.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert list(tmp_path.iterdir()) == []
    assert completed.stderr == ""
    observed: object = json.loads(completed.stdout)
    assert isinstance(observed, dict)
    assert observed["descriptor_delta"] == 0
    assert observed["owned_absent"] is True
    if fault == "success":
        assert observed["seeded"] is True
        assert observed["binding_matches"] is True
        assert observed["owner"] == [0, 0]
        assert observed["mode"] == 0o600
    else:
        assert "refused" in observed
        assert observed["published"] is (fault == "collision")
    if fault == "collision":
        assert observed["foreign_preserved"] is True


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "host-command",
        "changed-config-command",
        "reader-command",
        "wrong-selection",
    ],
)
def test_legacy_transport_seed_binds_supervisor_command_and_packaged_init(
    tmp_path: Path, fault: str
) -> None:
    """Actual root state/pidfds retain43 supervisor argv, not44 entrypoint facts."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root-owned request publication requires sudo")
    fixture = (
        Path(__file__).with_name("native_executable_fixtures") / "legacy_init_seed.py"
    )
    completed = subprocess.run(  # noqa: S603 - bounded owned root fixture, no Docker/devices.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    observed = json.loads(completed.stdout)
    assert observed["owned_absent"] is True
    if fault in {"host-command", "changed-config-command"}:
        assert observed["host_refused"] == "NativeError"
        assert observed["published"] is False
    elif fault in {"reader-command", "wrong-selection"}:
        assert observed["seeded"] is True
        assert observed["reader_refused"] == "DiagnosticError"
    else:
        assert observed["seeded"] is True
        assert observed["binding_matches"] is True


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "shell-commandword",
        "shell-wrong-tail",
        "shell-executable",
        "wrong-session-python",
        "wrong-command",
        "wrong-init-role",
        "wrong-session",
        "wrong-source",
        "wrong-start",
        "wrong-root",
        "namespace",
        "executable",
        "wrong-parent",
        "no-visibility",
        "top-unavailable",
        "ambiguous",
        "dead",
        "dies-during",
        "changed-during",
    ],
)
def test_legacy_required_hotkeys_public_integrity_pins_owned_process_roles(
    tmp_path: Path, fault: str
) -> None:
    """Actual pidfds close role races; Docker argv never authenticates a role."""
    fixture = (
        Path(__file__).with_name("native_executable_fixtures")
        / "legacy_required_hotkeys.py"
    )
    completed = subprocess.run(  # noqa: S603 - owned temp processes, no Docker or device effects.
        [
            sys.executable,
            "-m",
            "tests.integration.local.native_executable_fixtures.legacy_required_hotkeys",
            str(tmp_path),
            fault,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert fixture.is_file()
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    observed = json.loads(completed.stdout)
    assert observed["descriptor_delta"] == 0
    assert observed["reaped"] is True
    assert observed["descendants_reaped"] is True
    if fault not in {"success", "shell-commandword"}:
        assert "refused" in observed
        assert "proof" not in observed
        expected_codes = {
            "wrong-command": "legacy-role-binding",
            "wrong-init-role": "native-init-binding",
            "wrong-session": "legacy-role-binding",
            "shell-wrong-tail": "legacy-role-binding",
            "shell-executable": "legacy-role-binding",
            "wrong-session-python": "legacy-role-binding",
            "wrong-source": "legacy-role-installed-binding",
            "wrong-start": "legacy-role-installed-binding",
            "wrong-root": "legacy-role-installed-binding",
            "namespace": "legacy-role-binding",
            "executable": "legacy-role-binding",
            "wrong-parent": "legacy-role-binding",
            "top-unavailable": "legacy-role-visibility",
            "ambiguous": "legacy-role-ambiguous",
            "changed-during": "legacy-role-changed",
        }
        if fault in expected_codes:
            assert observed["failure"] == {
                "category": "native",
                "code": expected_codes[fault],
                "errno": None,
            }
        assert observed["inspections"] == (
            1
            if fault
            in {
                "wrong-source",
                "wrong-start",
                "wrong-root",
                "dies-during",
                "changed-during",
            }
            else 0
        )
        return
    assert observed["inspections"] == 1
    proof = observed["proof"]
    assert set(proof) == {
        "source",
        "init",
        "creator",
        "session",
        "creator_role",
        "session_role",
        "required_relation",
    }
    assert proof["source"] == "root-host-proc-inspection"
    assert proof["creator_role"] == "runtime-hotkeys"
    assert proof["session_role"] == "runtime-session"
    assert proof["required_relation"] == "LegacySession-required-hotkeys"
    for role, pid, parent in (("creator", 23, 22), ("session", 22, 1)):
        receipt = proof[role]
        assert set(receipt) == {
            "pid",
            "parent",
            "start",
            "pid_namespace_device",
            "pid_namespace_inode",
            "executable_device",
            "executable_inode",
            "host_pid",
        }
        assert receipt["pid"] == pid
        assert receipt["parent"] == parent
        assert receipt["host_pid"] == observed[role + "_host"]
        assert receipt["start"] > 0
        for key in ("pid_namespace_device", "pid_namespace_inode"):
            assert receipt[key] == proof["init"][key]
        assert receipt["executable_device"] == proof["init"]["executable_device"]
        assert receipt["executable_inode"] == proof["init"]["executable_inode"]


def keyboard_lifecycle(fault: str) -> dict[str, object]:
    """Run the actual diagnostic owner with real resources, not real input."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root keyboard owner requires sudo")
    completed = subprocess.run(  # noqa: S603 - fixed maintained fixture, ordinary resources only.
        fixture_command(
            sudo,
            sys.executable,
            "-m",
            "tests.integration.local.native_executable_fixtures.keyboard_lifecycle",
            fault,
            application_uid=0,
        ),
        capture_output=True,
        text=True,
        timeout=35,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    observed: object = json.loads(completed.stdout)
    assert isinstance(observed, dict)
    assert observed["descriptor_delta"] == 0
    assert observed["holder_reaped"] is True
    assert observed["final_exists"] is True
    if fault in ("cycle", "renewed-lease"):
        assert observed["holder_stderr"] == ""
    assert observed["observation_descriptors_closed"] is True
    return {str(key): item for key, item in observed.items()}


@pytest.mark.parametrize("fault", ["cycle", "renewed-lease"])
def test_diagnostic_owner_keeps_source_live_in_app_home_and_same_final(
    fault: str,
) -> None:
    """An app-owned 0750 home allows a complete cycle without granting holder caps."""
    observed = keyboard_lifecycle(fault)
    assert observed["holder_lease_observed"] is True
    assert "refused" not in observed
    phases = observed["phase_receipts"]
    assert isinstance(phases, list)
    assert [phase["phase"] for phase in phases] == ["live", "down", "up", "withdrawn"]
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    observations = receipt["observations"]
    assert isinstance(observations, dict)
    assert [edge[1:] for edge in observations["raw"]] == [[139, 1], [139, 0]]
    assert [edge[1:] for edge in observations["final"]] == [[57, 1], [57, 0]]
    raw, final = observations["raw"], observations["final"]
    assert raw[0][0] <= final[0][0] <= raw[1][0] <= final[1][0]
    assert observations["neutral"] is True
    assert observed["final_unchanged"] is True
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    assert receipt["cleanup"]["same_final"] is True
    assert receipt["cleanup"]["errors"] == []
    if fault == "renewed-lease":
        replacement = observed["lease_replacement"]
        assert isinstance(replacement, dict)
        assert replacement["previous"] != replacement["current"]
        assert replacement["previous_contents"] == {"expires": 0}
        assert observed["lease_observations"] == [
            {"stage": "validated", "identity": replacement["previous"]},
            {"stage": "validated", "identity": replacement["current"]},
        ]


def test_lease_open_notification_does_not_prove_completed_validation() -> None:
    """Poisoning an already-open old inode refuses even after atomic renewal."""
    observed = keyboard_lifecycle("renewed-lease-before-read")
    replacement = observed["lease_replacement"]
    assert isinstance(replacement, dict)
    assert replacement["previous"] != replacement["current"]
    assert replacement["previous_contents"] == {"expires": 0}
    assert observed["lease_observations"] == [
        {"stage": "opened", "identity": replacement["previous"]},
        {
            "stage": "refused",
            "identity": replacement["previous"],
            "error": "InterruptedError",
            "reason": "Native input permission expired or was revoked",
        },
    ]
    assert observed["holder_lease_observed"] is False
    assert observed["holder_exit"] == 0
    assert observed["holder_stderr"] == ""
    assert observed["refused"] == "InterruptedError"
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    assert observed["final_unchanged"] is True
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    assert receipt["phase"] == "withdrawn"
    assert receipt["observations"]["neutral"] is True
    assert receipt["observations"]["raw"] == []
    assert receipt["observations"]["final"] == []
    assert receipt["cleanup"]["same_final"] is True
    assert receipt["cleanup"]["errors"] == []


@pytest.mark.parametrize(
    "fault",
    [
        "abort",
        "close",
        "cancel",
        "lease",
        "lease-revoked",
        "focus",
        "frontend-death",
        "client-death",
        "holder-death",
        "request",
    ],
)
def test_diagnostic_held_loss_neutralizes_before_remove_and_reaps(fault: str) -> None:
    """A live owner must release even after permission, focus or a process is lost."""
    observed = keyboard_lifecycle(fault)
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    assert receipt["phase"] == "withdrawn"
    assert receipt["observations"]["neutral"] is True
    assert receipt["cleanup"]["errors"] == []
    assert receipt["cleanup"]["same_final"] is True
    trace = observed["trace"]
    assert isinstance(trace, list)
    assert [entry["edge"] for entry in trace if "edge" in entry] == [[139, 1], [139, 0]]
    removals = [entry for entry in trace if entry.get("notification") == "remove"]
    assert removals
    assert removals[0]["final_active"] == []
    assert removals[0]["holder_live"] is (
        fault not in ("holder-death", "lease-revoked")
    )
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    assert observed["final_unchanged"] is True
    if fault not in ("abort", "close", "client-death"):
        assert "refused" in observed


def test_diagnostic_partial_allocation_refuses_without_leaking_holder_or_readers() -> (
    None
):
    """Unexpected source capabilities fail after allocation, before any source edge."""
    observed = keyboard_lifecycle("capabilities")
    assert observed["refused"] == "DiagnosticError"
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    trace = observed["trace"]
    assert isinstance(trace, list)
    assert not [entry for entry in trace if "edge" in entry]
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    assert receipt["phase"] == "withdrawn"


@pytest.mark.parametrize(
    "fault", ["foreign-node", "foreign-socket", "foreign-metadata", "final-replaced"]
)
def test_diagnostic_cleanup_preserves_replacements_and_refuses_false_absence(
    fault: str,
) -> None:
    """Foreign ordinary files survive cleanup; changed final cannot claim continuity."""
    observed = keyboard_lifecycle(fault)
    assert observed["foreign_preserved"] is True
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    if fault == "foreign-socket":
        assert "refused" not in observed
        assert receipt["phase"] == "withdrawn"
    else:
        assert "refused" in observed
        assert receipt["phase"] != "withdrawn"
        assert receipt["cleanup"]["errors"]
        if fault == "final-replaced":
            assert receipt["cleanup"].get("same_final") is not True
        else:
            missing = "node_absent" if fault == "foreign-node" else "metadata_absent"
            assert receipt["cleanup"][missing] is False


def _assert_collection_lifecycle(observed: dict[str, object], backend: str) -> None:
    """No pre-seed proof is invented; bound legacy durable evidence stays strict."""
    lifecycle = observed["lifecycle"]
    assert isinstance(lifecycle, dict)
    pending = lifecycle["pending"]
    assert isinstance(pending, dict)
    assert set(pending) == {"files", "unavailable"}
    files = pending["files"]
    assert isinstance(files, dict)
    assert set(files) == {"startup.json"}
    assert base64.b64decode(str(files["startup.json"])) == b'{"phase":"ready"}'
    early = lifecycle["bound_without_app"]
    assert isinstance(early, dict)
    assert "transport_inspection_failure" not in early
    legacy = backend == "xwayland-openbox"
    assert ("transport_root" in early) is legacy
    if legacy:
        collected = observed["collection"]
        assert isinstance(collected, dict)
        assert early["transport_root"] == collected["transport_root"]
    invalid_early = lifecycle["invalid_non_none_without_app"]
    assert isinstance(invalid_early, list)
    for response in invalid_early:
        assert isinstance(response, dict)
        assert (response.get("transport_inspection_failure") is True) is legacy
        assert "transport_root" not in response
    invalid_report = lifecycle["invalid_with_app"]
    assert isinstance(invalid_report, list)
    for response in invalid_report:
        assert isinstance(response, dict)
        assert response.get("transport_inspection_failure") is True
        assert "transport_root" not in response


def _assert_malformed_transport_rejected(
    collected: dict[str, object], backend: str
) -> None:
    """The real retained malformed payload cannot pass either public host reducer."""
    root = collected["transport_root"]
    assert isinstance(root, dict)
    assert root["receipt"] is None
    assert base64.b64decode(str(root["bytes_base64"])) == b"not-json"
    files = collected["files"]
    assert isinstance(files, dict)
    consumers = json.loads(base64.b64decode(str(files["transport-probe.json"])))
    release, observer = (
        ("43.1", "x11") if backend == "xwayland-openbox" else ("44", "wayland")
    )
    with pytest.raises(NativeError):
        validate_native_transport(
            {"binding": root["binding"], "root": root, "consumers": consumers},
            expected={"release": release, "backend": observer},
        )


@pytest.mark.parametrize("backend", ["stock-labwc", "xwayland-openbox"])
@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "preseed",
        "malformed",
        "result-mode",
        "result-owner",
        "result-link",
        "result-hardlink",
        "changed-seed",
        "control-race",
    ],
)
def test_durable_transport_collection_retains_actual_root_bytes_after_init_exit(
    tmp_path: Path,
    fault: str,
    backend: str,
) -> None:
    """Only Docker identity is modeled; root ownership, races and files are actual."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root-owned durable transport collection requires sudo")
    fixture = (
        Path(__file__).with_name("native_executable_fixtures") / "transport_result.py"
    )
    completed = subprocess.run(  # noqa: S603 - fixed maintained root fixture, owned files/processes only.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            backend + ":" + fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    observed: object = json.loads(completed.stdout)
    assert isinstance(observed, dict)
    assert observed["descriptor_delta"] == 0
    assert observed["owned_absent"] is True
    assert observed["init_reaped"] is True
    assert observed["app_retained"] is True
    collected = observed["collection"]
    assert isinstance(collected, dict)
    retained = fault in ("success", "malformed", "preseed")
    assert observed["root_retained"] is retained
    assert observed["observation_retained"] is retained
    assert observed["raw_retained"] is retained
    assert ("transport_root" in collected) is retained
    assert observed["malformed_retained"] is (fault == "malformed")
    if retained:
        assert observed["raw_matches"] is True
        assert observed["receipt_matches"] is True
        assert observed["current_compositor"] == "unobserved"
        if fault != "malformed":
            assert "transport_inspection_failure" not in collected
    else:
        assert collected.get("transport_inspection_failure") is True
        assert all(
            field not in observed
            for field in ("raw_matches", "receipt_matches", "current_compositor")
        )
    if fault == "preseed":
        _assert_collection_lifecycle(observed, backend)
    if fault == "malformed":
        _assert_malformed_transport_rejected(collected, backend)


@pytest.mark.parametrize(
    ("fault", "operation", "error_class", "error_number"),
    [
        ("terminal-pin", "source-pin", "NativeError", None),
        ("terminal-missing", "metadata-directory-open", "FileNotFoundError", 2),
        ("terminal-link", "metadata-directory-open", "NotADirectoryError", 20),
        ("terminal-identity", "metadata-directory-identity", "NativeError", None),
        ("terminal-fstat", "metadata-directory-identity", "PermissionError", 13),
        ("terminal-stat", "metadata-entry-stat", "PermissionError", 13),
        ("terminal-retired", "complete", None, None),
        ("terminal-udev-link", "udev-directory-open", "NotADirectoryError", 20),
        ("terminal-retired-home", "owned-home", "NativeError", None),
        ("terminal-retired-reappeared", "owned-home-recheck", "NativeError", None),
        ("terminal-retired-sysfs", "sysfs-observation", "PermissionError", 13),
        ("terminal-success", "complete", None, None),
    ],
)
def test_terminal_collection_retains_exact_failed_operation_and_observed_pins(
    tmp_path: Path,
    fault: str,
    operation: str,
    error_class: str | None,
    error_number: int | None,
) -> None:
    """Public collect retains actual file failures without accepting kernel proof."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("root-owned durable terminal collection requires sudo")
    fixture = (
        Path(__file__).with_name("native_executable_fixtures") / "transport_result.py"
    )
    completed = subprocess.run(  # noqa: S603 - maintained owned filesystem fixture.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            "xwayland-openbox:" + fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    collected = json.loads(completed.stdout)
    observed = collected["transport_root"]
    assert observed["terminal_lifecycle"] == {"container": "absent"}
    inspection = observed["terminal_kernel_inspection"]
    assert inspection["operation"] == operation
    if error_class is None:
        assert "transport_inspection_failure" not in collected
        assert "exception_class" not in inspection
        assert observed["terminal_kernel"]["metadata_absent"] is True
        if fault == "terminal-retired":
            assert inspection["metadata_absence"] == {
                "publication": "retired-udev",
                "parent": inspection["observed_home"],
            }
            assert inspection["observed_home"] == inspection["expected_home"]
            assert inspection["home_rechecked"] is True
            evidence, expected = legacy_transport_receipts()
            fixture_record(evidence["root"])["terminal_kernel"] = observed[
                "terminal_kernel"
            ]
            validate_native_transport(evidence, expected=expected)
    else:
        assert collected["transport_inspection_failure"] is True
        assert "terminal_kernel" not in observed
        assert inspection["exception_class"] == error_class
        assert inspection["errno"] == error_number
    if fault == "terminal-fstat":
        assert len(inspection["expected_metadata_directory"]) == 5
        assert "observed_metadata_directory" not in inspection
    elif fault != "terminal-retired" and operation in (
        "metadata-directory-identity",
        "metadata-entry-stat",
        "complete",
    ):
        expected = inspection["expected_metadata_directory"]
        actual = inspection["observed_metadata_directory"]
        assert len(expected) == len(actual) == 5
        assert (expected == actual) is (fault != "terminal-identity")
    else:
        assert "observed_metadata_directory" not in inspection
