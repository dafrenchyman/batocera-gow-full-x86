"""Local filesystem/process proofs for the fixed managed Wolf transaction."""

import os
import stat
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload import managed_wolf
from batocera_gow.host.remote_payload.activation import ActivationError, activate_config
from batocera_gow.host.remote_payload.managed_wolf import (
    ManagedServiceError,
    capture_fixed,
    managed_wolf_snapshot,
    restart_managed_wolf,
)

_WRAPPER = "/nix/store/" + "a" * 32 + "-wolf-compose-runner/bin/wolf-compose-runner"
_INTERPRETER = "/nix/store/" + "b" * 32 + "-bash/bin/bash"
_PROCESS_FIXTURE = str(Path(__file__).with_name("managed_service_fixture.py"))


class ServiceFixture:
    """Real protected-file/proc fixtures with systemctl replaced at process launch."""

    def __init__(self, path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Create owned service files, then install finite filesystem/process seams."""
        self.root = path / "wolf"
        self.root.mkdir()
        self.nix = path / "nix"
        self.store = self.nix / "store"
        self.store.mkdir(parents=True)
        self.unit = path / "wolf.service"
        self.unit.write_text(
            "[Service]\nExecStart=" + _WRAPPER + "\n", encoding="utf-8"
        )
        self.unit.chmod(0o644)
        self.wrapper = self.store / "runner" / "bin" / "wolf-compose-runner"
        self.wrapper.parent.mkdir(parents=True)
        self.wrapper.write_text("#!" + _INTERPRETER + "\nexit 0\n", encoding="utf-8")
        self.wrapper.chmod(0o555)
        self.interpreter = self.store / "bash" / "bin" / "bash"
        self.interpreter.parent.mkdir(parents=True)
        self.interpreter.write_bytes(b"ELF fixture")
        self.interpreter.chmod(0o555)
        self.proc = path / "proc"
        self.proc.mkdir()
        self.properties = {
            "Id": "wolf.service",
            "LoadState": "loaded",
            "ActiveState": "active",
            "SubState": "running",
            "FragmentPath": str(self.unit),
            "DropInPaths": "",
            "User": "root",
            "Group": "root",
            "DynamicUser": "no",
            "WorkingDirectory": str(self.root),
            "ExecStart": "{ path="
            + _WRAPPER
            + " ; argv[]="
            + _WRAPPER
            + " ; ignore_errors=no ; start_time=[Sun 2026-12-06 00:00:00 UTC]"
            + " ; stop_time=[n/a] ; pid=345 ; code=(null) ; status=0/0 }",
            "MainPID": "345",
            "NeedDaemonReload": "no",
            "RootDirectory": "",
            "RootImage": "",
        }
        self.calls: list[list[str]] = []
        self.restart_status = 0
        self.change_contract = False
        self.nonroot: set[Path] = set()
        self.process(pid=345, start=12345)
        self.show_file = path / "show.txt"
        self._filesystem(path, monkeypatch)
        self._commands(monkeypatch)

    def _filesystem(self, path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        real_path = Path
        real_lstat = Path.lstat
        real_stat = Path.stat
        protected = {path, *path.parents}

        def mapped(value: str | Path) -> Path:
            if str(value) == _WRAPPER:
                return self.wrapper
            if str(value) == _INTERPRETER:
                return self.interpreter
            return real_path(value)

        def metadata(value: Path, info: os.stat_result) -> os.stat_result:
            # The temporary mount stands in for root-owned /etc, /nix and /proc.
            if value.parent == self.root and value.name.startswith("config.toml"):
                return info
            fields = list(info)
            fields[4] = 1000 if value in self.nonroot else 0
            if value in protected:
                fields[0] = int(fields[0]) & ~0o022
            return os.stat_result(
                fields,
                {
                    "st_atime_ns": info.st_atime_ns,
                    "st_mtime_ns": info.st_mtime_ns,
                    "st_ctime_ns": info.st_ctime_ns,
                },
            )

        def lstat(value: Path) -> os.stat_result:
            return metadata(value, real_lstat(value))

        def file_stat(value: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            return metadata(value, real_stat(value, follow_symlinks=follow_symlinks))

        monkeypatch.setattr(managed_wolf, "Path", mapped)
        monkeypatch.setattr(managed_wolf, "_UNIT_PATH", self.unit)
        monkeypatch.setattr(managed_wolf, "_PROC_ROOT", self.proc)
        monkeypatch.setattr(Path, "lstat", lstat)
        monkeypatch.setattr(Path, "stat", file_stat)

    def _commands(self, monkeypatch: pytest.MonkeyPatch) -> None:
        real_popen = subprocess.Popen

        def launch(
            args: Sequence[str], *, stdout: int, stderr: int
        ) -> subprocess.Popen[bytes]:
            self.calls.append(list(args))
            if list(args[:3]) == ["systemctl", "show", "wolf.service"]:
                self.show_file.write_text(
                    "\n".join(
                        key + "=" + value for key, value in self.properties.items()
                    )
                    + "\n",
                    encoding="utf-8",
                )
                command = [
                    sys.executable,
                    _PROCESS_FIXTURE,
                    "child",
                    "show",
                    str(self.show_file),
                ]
            elif list(args) == ["systemctl", "restart", "wolf.service"]:
                if self.restart_status == 0:
                    self.process(pid=346, start=12399)
                    self.properties["MainPID"] = "346"
                    if self.change_contract:
                        self.unit.chmod(0o600)
                command = [
                    sys.executable,
                    _PROCESS_FIXTURE,
                    "child",
                    "restart",
                    str(self.restart_status),
                ]
            else:
                message = "Unexpected process command"
                raise AssertionError(message)
            return real_popen(command, stdout=stdout, stderr=stderr)

        monkeypatch.setattr(subprocess, "Popen", launch)

    def process(self, *, pid: int, start: int) -> None:
        """Provide Linux proc-format identity with a shell-interpreted wrapper."""
        process = self.proc / str(pid)
        process.mkdir()
        fields = ["S", *["0"] * 18, str(start), "0"]
        (process / "stat").write_text(
            f"{pid} (wolf runner) " + " ".join(fields), encoding="utf-8"
        )
        (process / "status").write_text(
            "Name:\twolf runner\nUid:\t0\t0\t0\t0\n", encoding="utf-8"
        )
        (process / "cmdline").write_bytes(
            (_INTERPRETER + "\0" + _WRAPPER + "\0").encode()
        )
        (process / "exe").symlink_to(self.interpreter)
        (process / "cwd").symlink_to(self.root)


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ServiceFixture:
    """Keep all service state temporary and replace only filesystem/process seams."""
    return ServiceFixture(tmp_path, monkeypatch)


def test_snapshot_binds_shell_script_process_and_restart_contract(
    service: ServiceFixture,
) -> None:
    """A real shell executable is admitted only with the exact installed wrapper."""
    before = managed_wolf_snapshot(root=service.root)
    assert set(before) == {"contract", "process"}
    process = before["process"]
    assert isinstance(process, dict)
    assert process["pid"] == 345
    assert process["start"] == 12345
    assert process["uids"] == [0, 0, 0, 0]
    assert process["cmdline"] == [_INTERPRETER, _WRAPPER]
    after = restart_managed_wolf(before, root=service.root)
    assert after["contract"] == before["contract"]
    assert after["process"] != before["process"]
    expected_show = [
        "systemctl",
        "show",
        "wolf.service",
        "--no-pager",
        (
            "--property=Id,LoadState,ActiveState,SubState,FragmentPath,DropInPaths,"
            "User,Group,DynamicUser,WorkingDirectory,ExecStart,MainPID,"
            "NeedDaemonReload,RootDirectory,RootImage"
        ),
    ]
    expected_restart = ["systemctl", "restart", "wolf.service"]
    assert [args for args in service.calls if args[1] == "restart"] == [
        expected_restart
    ]
    assert all(args in [expected_show, expected_restart] for args in service.calls)


@pytest.mark.parametrize("argv", [[_WRAPPER], [_INTERPRETER, _WRAPPER]])
def test_exact_wrapper_argv_forms_are_admitted(
    service: ServiceFixture, argv: list[str]
) -> None:
    """Do not assume proc exe names a script rather than its interpreter."""
    (service.proc / "345/cmdline").write_bytes(("\0".join(argv) + "\0").encode())
    assert managed_wolf_snapshot(root=service.root)["process"] is not None


@pytest.mark.parametrize(
    "argv",
    [
        ["wolf-compose-runner"],
        [_INTERPRETER],
        [_INTERPRETER, _WRAPPER, "--other"],
        ["/bin/bash", _WRAPPER],
        [_WRAPPER + ".other"],
    ],
)
def test_guessed_names_and_extra_arguments_refuse(
    service: ServiceFixture, argv: list[str]
) -> None:
    """Neither a plausible basename nor extra wrapper arguments prove ownership."""
    (service.proc / "345/cmdline").write_bytes(("\0".join(argv) + "\0").encode())
    with pytest.raises(ManagedServiceError):
        managed_wolf_snapshot(root=service.root)
    assert all(args[1] == "show" for args in service.calls)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Id", "standalone.service"),
        ("FragmentPath", "/unknown.service"),
        ("LoadState", "not-found"),
        ("ActiveState", "inactive"),
        ("SubState", "exited"),
        ("DropInPaths", "/untrusted/override.conf"),
        ("User", "wolf"),
        ("DynamicUser", "yes"),
        ("WorkingDirectory", "/untrusted"),
        ("ExecStart", "/usr/bin/docker compose up"),
        ("NeedDaemonReload", "yes"),
        ("MainPID", "0"),
        ("RootDirectory", "/other"),
    ],
)
def test_unknown_service_refuses_before_restart(
    service: ServiceFixture, field: str, value: str
) -> None:
    """Standalone and altered unit contracts never fall back to container restart."""
    service.properties[field] = value
    with pytest.raises(ManagedServiceError) as caught:
        managed_wolf_snapshot(root=service.root)
    assert "Unknown" not in str(caught.value)
    assert all(args[1] == "show" for args in service.calls)


@pytest.mark.parametrize("target", ["unit", "wrapper", "root"])
@pytest.mark.parametrize("violation", ["owner", "writable"])
def test_actual_service_files_must_be_root_owned_and_not_writable(
    service: ServiceFixture, target: str, violation: str
) -> None:
    """Unit claims cannot substitute for actual filesystem ownership and policy."""
    paths = {"unit": service.unit, "wrapper": service.wrapper, "root": service.root}
    path = paths[target]
    if violation == "owner":
        service.nonroot.add(path)
    else:
        path.chmod(0o777)
    with pytest.raises(ManagedServiceError):
        managed_wolf_snapshot(root=service.root)


@pytest.mark.parametrize("change", ["start", "uid", "argv", "cwd", "exe"])
def test_changed_process_identity_refuses_restart(
    service: ServiceFixture, change: str
) -> None:
    """A MainPID alone cannot authorize restarting a different process."""
    before = managed_wolf_snapshot(root=service.root)
    process = service.proc / "345"
    if change == "start":
        path = process / "stat"
        path.write_text(
            path.read_text(encoding="utf-8").replace("12345", "54321"), encoding="utf-8"
        )
    elif change == "uid":
        (process / "status").write_text(
            "Uid:\t1000\t1000\t1000\t1000\n", encoding="utf-8"
        )
    elif change == "argv":
        (process / "cmdline").write_bytes(b"wolf-compose-runner\0")
    else:
        link = process / change
        link.unlink()
        link.symlink_to(service.unit if change == "exe" else service.root.parent)
    with pytest.raises(ManagedServiceError):
        restart_managed_wolf(before, root=service.root)
    assert all(args[1] == "show" for args in service.calls)


def test_restart_failure_keeps_original_private_status_and_samples(
    service: ServiceFixture,
) -> None:
    """A failed managed restart propagates once without fallback or a retry."""
    before = managed_wolf_snapshot(root=service.root)
    service.restart_status = 7
    with pytest.raises(ManagedServiceError) as caught:
        restart_managed_wolf(before, root=service.root)
    assert caught.value.facts["class"] == "CalledProcessError"
    assert caught.value.facts["status"] == 7
    assert caught.value.facts["stdout"] == "private output"
    assert caught.value.facts["stderr"] == "private secret"
    assert "private" not in str(caught.value)
    assert isinstance(caught.value.__cause__, subprocess.CalledProcessError)
    assert sum(args[1] == "restart" for args in service.calls) == 1


def test_restart_reobserves_and_refuses_changed_stable_contract(
    service: ServiceFixture,
) -> None:
    """Successful systemctl exit does not establish the replacement unit contract."""
    before = managed_wolf_snapshot(root=service.root)
    service.change_contract = True
    with pytest.raises(ManagedServiceError):
        restart_managed_wolf(before, root=service.root)
    assert sum(args[1] == "restart" for args in service.calls) == 1


def test_changed_stable_metadata_refuses_before_restart(
    service: ServiceFixture,
) -> None:
    """Even a still-valid unit mode change invalidates the exact authorization."""
    before = managed_wolf_snapshot(root=service.root)
    service.unit.chmod(0o600)
    with pytest.raises(ManagedServiceError):
        restart_managed_wolf(before, root=service.root)
    assert all(args[1] == "show" for args in service.calls)


def test_managed_restart_failure_retains_changed_config_and_original_backup(
    service: ServiceFixture,
) -> None:
    """The real transaction does not roll back or retry a failed managed restart."""
    config = service.root / "config.toml"
    config.write_text("original", encoding="utf-8")
    saved = service.root / "config.toml.backup"
    expected = managed_wolf_snapshot(root=service.root)
    service.restart_status = 7
    ownership: list[bool] = []
    with pytest.raises(ManagedServiceError) as caught:
        activate_config(
            config_path=config,
            expected_config="original",
            text="changed",
            idle=lambda: None,
            restart=lambda: restart_managed_wolf(expected, root=service.root),
            ownership=ownership.append,
            backup=lambda: saved.write_bytes(config.read_bytes()),
        )
    assert caught.value.facts["status"] == 7
    assert config.read_text(encoding="utf-8") == "changed"
    assert saved.read_text(encoding="utf-8") == "original"
    assert ownership == [False]
    assert sum(args[1] == "restart" for args in service.calls) == 1


def test_capture_keeps_complete_large_json_and_bounds_failure_samples() -> None:
    """Catalogue output above 64 KiB remains complete, not silently truncated."""
    output = capture_fixed(
        [sys.executable, _PROCESS_FIXTURE, "child", "emit", "100000", "0"], timeout=10
    )
    assert output == "x" * 100000
    with pytest.raises(ManagedServiceError) as caught:
        capture_fixed(
            [sys.executable, _PROCESS_FIXTURE, "child", "emit", "100000", "9"],
            timeout=10,
        )
    assert caught.value.facts["status"] == 9
    assert caught.value.facts["stdout_bytes"] == 100000
    assert caught.value.facts["stdout_truncated"] is True
    sample = caught.value.facts["stdout"]
    assert isinstance(sample, str)
    assert len(sample.encode()) <= 4096


def test_capture_refuses_oversize_success_and_preserves_timeout() -> None:
    """Successful oversize output and an unsettled child are not valid JSON results."""
    with pytest.raises(ManagedServiceError) as caught:
        capture_fixed(
            [sys.executable, _PROCESS_FIXTURE, "child", "emit", "4194305", "0"],
            timeout=10,
        )
    assert caught.value.facts["stdout_bytes"] == 4194305
    assert caught.value.facts["class"] == "ValueError"
    with pytest.raises(ManagedServiceError) as timed_out:
        capture_fixed([sys.executable, _PROCESS_FIXTURE, "child", "sleep"], timeout=0.2)
    assert timed_out.value.facts["class"] == "TimeoutExpired"
    assert isinstance(timed_out.value.__cause__, subprocess.TimeoutExpired)


def test_capture_preserves_original_errno(tmp_path: Path) -> None:
    """A missing fixed executable retains its original OS failure without a leak."""
    with pytest.raises(ManagedServiceError) as caught:
        capture_fixed([str(tmp_path / "absent-private-executable")], timeout=10)
    assert caught.value.facts["class"] == "FileNotFoundError"
    assert caught.value.facts["errno"] == 2
    assert "absent-private" not in str(caught.value)


def test_backup_precedes_write_and_preserves_original_metadata(tmp_path: Path) -> None:
    """Back up original bytes, then preserve config owner, mode and xattrs."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    config.chmod(0o640)
    os.setxattr(config, "user.gow-test", b"original attribute")
    before = config.stat()
    saved = tmp_path / "backup.toml"
    events: list[str] = []
    ownership: list[bool] = []

    def backup() -> None:
        assert config.read_text(encoding="utf-8") == "original"
        assert config.stat().st_ino == before.st_ino
        saved.write_bytes(config.read_bytes())
        events.append("backup")

    def restart() -> None:
        assert config.read_text(encoding="utf-8") == "changed"
        events.append("restart")

    assert activate_config(
        config_path=config,
        expected_config="original",
        text="changed",
        idle=lambda: None,
        restart=restart,
        ownership=ownership.append,
        backup=backup,
    )
    after = config.stat()
    assert saved.read_text(encoding="utf-8") == "original"
    assert after.st_ino != before.st_ino
    assert (after.st_uid, after.st_gid, stat.S_IMODE(after.st_mode)) == (
        before.st_uid,
        before.st_gid,
        0o640,
    )
    assert os.getxattr(config, "user.gow-test") == b"original attribute"
    assert events == ["backup", "restart"]
    assert ownership == [False, True]


@pytest.mark.parametrize("failure", ["changed", "callback", "restart"])
def test_backup_and_activation_failures_retain_original_state(
    tmp_path: Path, failure: str
) -> None:
    """Refuse post-backup edits and preserve original callback/restart failures."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    before = config.stat()
    ownership: list[bool] = []
    restarts: list[str] = []
    backups: list[str] = []
    error = OSError(5, "original private failure")

    def backup() -> None:
        backups.append(config.read_text(encoding="utf-8"))
        if failure == "changed":
            config.write_text("concurrent", encoding="utf-8")
        elif failure == "callback":
            raise error

    def restart() -> None:
        restarts.append("restart")
        raise error

    with pytest.raises(ActivationError if failure == "changed" else OSError) as caught:
        activate_config(
            config_path=config,
            expected_config="original",
            text="changed",
            idle=lambda: None,
            restart=restart,
            ownership=ownership.append,
            backup=backup,
        )
    assert backups == ["original"]
    assert (
        config.read_text(encoding="utf-8")
        == {"changed": "concurrent", "callback": "original", "restart": "changed"}[
            failure
        ]
    )
    assert ownership == ([False] if failure == "restart" else [])
    assert restarts == (["restart"] if failure == "restart" else [])
    if failure != "restart":
        assert config.stat().st_ino == before.st_ino
    else:
        assert config.stat().st_ino != before.st_ino
    if failure != "changed":
        assert caught.value is error
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.toml"]


def test_unchanged_config_does_not_invoke_backup_or_restart(tmp_path: Path) -> None:
    """Optional backups do not add effects to an already-applied configuration."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    events: list[str] = []
    assert not activate_config(
        config_path=config,
        expected_config="original",
        text="original",
        idle=lambda: None,
        restart=lambda: events.append("restart"),
        ownership=lambda active: events.append(str(active)),
        backup=lambda: events.append("backup"),
    )
    assert events == []


def test_changed_source_refuses_before_backup(tmp_path: Path) -> None:
    """A backup callback is not an effect available before fresh source comparison."""
    config = tmp_path / "config.toml"
    config.write_text("concurrent", encoding="utf-8")
    effects: list[str] = []
    with pytest.raises(ActivationError):
        activate_config(
            config_path=config,
            expected_config="original",
            text="changed",
            idle=lambda: None,
            restart=lambda: effects.append("restart"),
            ownership=lambda active: effects.append(str(active)),
            backup=lambda: effects.append("backup"),
        )
    assert config.read_text(encoding="utf-8") == "concurrent"
    assert effects == []


@pytest.mark.parametrize("mutation", ["mode", "xattr", "inode"])
def test_same_bytes_metadata_change_after_backup_refuses_replacement(
    tmp_path: Path,
    mutation: str,
) -> None:
    """An operator metadata edit cannot be erased by the final atomic replacement."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    config.chmod(0o640)
    backup = tmp_path / "backup.toml"
    effects: list[str] = []

    def retain_and_change() -> None:
        backup.write_bytes(config.read_bytes())
        if mutation == "mode":
            config.chmod(0o600)
        elif mutation == "xattr":
            os.setxattr(config, "user.operator", b"new policy")
        else:
            replacement = tmp_path / "operator-edit"
            replacement.write_bytes(config.read_bytes())
            replacement.chmod(0o640)
            replacement.replace(config)

    with pytest.raises(ActivationError, match="source config changed"):
        activate_config(
            config_path=config,
            expected_config="original",
            text="candidate",
            idle=lambda: None,
            restart=lambda: effects.append("restart"),
            ownership=lambda _active: effects.append("ownership"),
            backup=retain_and_change,
        )
    assert config.read_text(encoding="utf-8") == "original"
    assert backup.read_text(encoding="utf-8") == "original"
    assert effects == []
    if mutation == "mode":
        assert stat.S_IMODE(config.stat().st_mode) == 0o600
    elif mutation == "xattr":
        assert os.getxattr(config, "user.operator") == b"new policy"
