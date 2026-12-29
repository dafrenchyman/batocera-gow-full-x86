"""Owned service files and finite systemctl process observations."""

import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload.deployment import managed_wolf

WRAPPER = "/nix/store/" + "a" * 32 + "-wolf-compose-runner/bin/wolf-compose-runner"
INTERPRETER = "/nix/store/" + "b" * 32 + "-bash/bin/bash"
PROCESS_FIXTURE = str(Path(__file__).with_name("managed_service_fixture.py"))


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
        self.unit.write_text("[Service]\nExecStart=" + WRAPPER + "\n", encoding="utf-8")
        self.unit.chmod(0o644)
        self.wrapper = self.store / "runner" / "bin" / "wolf-compose-runner"
        self.wrapper.parent.mkdir(parents=True)
        self.wrapper.write_text("#!" + INTERPRETER + "\nexit 0\n", encoding="utf-8")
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
            + WRAPPER
            + " ; argv[]="
            + WRAPPER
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
            if str(value) == WRAPPER:
                return self.wrapper
            if str(value) == INTERPRETER:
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
                    PROCESS_FIXTURE,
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
                    PROCESS_FIXTURE,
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
            (INTERPRETER + "\0" + WRAPPER + "\0").encode()
        )
        (process / "exe").symlink_to(self.interpreter)
        (process / "cwd").symlink_to(self.root)


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ServiceFixture:
    """Keep all service state temporary and replace only filesystem/process seams."""
    return ServiceFixture(tmp_path, monkeypatch)
