"""Root-only device-free admission and shared production supervisor authority."""

import base64
import os
import pwd
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.environment import initialize_library_cache
from batocera_gow.runtime.session.identity import HOME, account, identity
from batocera_gow.runtime.session.process import ProcessSupervisor, launch_process

from .commands import SystemCommands
from .contracts import APP_UMASK
from .evidence import ProbeEvidence
from .observations import file_record
from .preparation import admit_fresh_home, bridge_environment, mount_record


class SystemSetup:
    """Keep one admission, application state and production supervision owner."""

    def __init__(self, selection: ImageSelection, evidence: ProbeEvidence) -> None:
        """Borrow the selected stock contract and case evidence owner."""
        self.selection = selection
        self.evidence = evidence
        self.uid, self.gid = identity(os.environ)
        self.environment: dict[str, str] = {}
        self.active_home: Path | None = None
        self.supervisor = ProcessSupervisor(
            process_factory=launch_process, monotonic=time.monotonic, sleep=time.sleep
        )
        self.evidence.check_cancelled = self.check_cancelled
        self.observed: dict[str, object] = {}
        self.children: list[dict[str, object]] = []
        self.commands = SystemCommands(self)

    def check_cancelled(self) -> None:
        """Refuse body actions after a recorded termination request."""
        self.supervisor.check(())

    def prepare(self) -> dict[str, object]:
        """Establish real app identity, loader, executable home and PID1 ownership."""
        self.supervisor.install_signals()
        self.check_cancelled()
        if os.geteuid() != 0 or os.getpid() != 1 or not self.uid or not self.gid:
            message = (
                "Device-free system adapter requires root container PID1 "
                "and nonroot app"
            )
            raise RuntimeError(message)
        if (
            Path.cwd() != RUNTIME_ROOT
            or os.environ.get("PYTHONPATH")
            or sys.version_info[:2] != self.selection.python_minor
        ):
            message = "Actual selected stock interpreter and installed cwd required"
            raise RuntimeError(message)
        if HOME.is_symlink() or not HOME.is_dir():
            message = "Owned disposable system home required"
            raise RuntimeError(message)
        ownership = admit_fresh_home(HOME)
        os.umask(APP_UMASK)
        user = account(self.uid, self.gid)
        initialize_library_cache()
        bridge_record = file_record(RUNTIME_ROOT / "bridge.env")
        self.observed["bridge"] = bridge_record
        if bridge_record.get("kind") != "file":
            message = "Installed bridge must be a regular file"
            raise RuntimeError(message)
        bridge = bridge_environment(
            base64.b64decode(str(bridge_record["bytes_base64"])).decode("utf-8")
        )
        os.chown(HOME, self.uid, self.gid)
        self.environment = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": "/userdata/system",
            "USER": user,
            "LOGNAME": user,
            "LANG": "C.UTF-8",
            "PUID": str(self.uid),
            "PGID": str(self.gid),
            "GOW_DEBUG": os.environ.get("GOW_DEBUG", "0"),
            **bridge,
        }
        for path in (HOME, Path("/tmp")):  # noqa: S108 - inspect the effective mount, do not allocate in it.
            if mount_record(path)["executable"] is not True:
                message = "System fixture home/tmp must permit execution"
                raise RuntimeError(message)
        root_policy = dict(
            line.split(":", 1)
            for line in Path("/proc/self/status")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.startswith(("CapEff:", "NoNewPrivs:"))
        )
        self.observed = {
            "root_uid": os.geteuid(),
            "root_gid": os.getegid(),
            "root_pid": os.getpid(),
            "root_groups": os.getgroups(),
            "root_policy": {key: value.strip() for key, value in root_policy.items()},
            "adapter": "device-free-system",
            "owned_state": ownership,
            "entrypoint": ["/usr/bin/python3", "/opt/gow-full-x86/integration.py"],
            "python": sys.version,
            "executable": sys.executable,
            "cwd": str(Path.cwd()),
            "runtime_origin": __file__,
            "app_uid": self.uid,
            "app_gid": self.gid,
            "app_groups": [self.gid],
            "account": pwd.getpwuid(self.uid).pw_name,
            "mounts": [mount_record(HOME), mount_record(Path("/tmp"))],  # noqa: S108 - inspect the effective mount, do not allocate in it.
            "environment": self.environment,
            "loader": "production-ldconfig-X",
            "adoption": "container-pid1-production-ProcessSupervisor",
            "normal_session": False,
        }
        return self.observed

    def app_argv(self, argv: Sequence[str]) -> list[str]:
        """Use the installed privilege drop for both app commands and census."""
        return [
            self.environment["GOW_SETPRIV"],
            "--reuid",
            str(self.uid),
            "--regid",
            str(self.gid),
            "--groups",
            str(self.gid),
            "--no-new-privs",
            "--",
            *argv,
        ]

    def close(self) -> None:
        """Settle owned groups and require the isolated kernel child set empty."""
        self.supervisor.close()
        try:
            child, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            self.observed["children_reaped"] = True
            return
        message = "Device-free adapter has unreaped or live adopted children: " + str(
            child
        )
        raise RuntimeError(message)

    def command(
        self,
        argv: Sequence[str],
        *,
        app: bool = False,
        environment: Mapping[str, str] | None = None,
        timeout: float = 60,
        natural_wait_argv: Sequence[str] | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        """Run an admitted command through the sole command lifetime owner."""
        return self.commands.command(
            argv=argv,
            app=app,
            environment=environment,
            timeout=timeout,
            natural_wait_argv=natural_wait_argv,
        )
