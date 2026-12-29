"""Receiver isolation, stock evidence and operator admission."""

import importlib.util
import json
import os
import stat
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.input.receiver.context import CONTEXT
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    STATUS,
    ProbeError,
    file_identity,
    object_record,
    require,
    sources,
)
from batocera_gow.runtime.diagnostics.input.receiver.legacy_source import EVMAPY
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.resources import publish_json

from .polling import wait_for
from .x11_receiver import Receiver

if TYPE_CHECKING:
    from .preparation_contract import PreparationOwner


def record_evidence(self: "PreparationOwner", extra_paths: Iterable[Path] = ()) -> None:
    """Record app credentials and selected stock inputs used by the case.

    Args:
        self: Borrowed scenario owner receiving the observed stock evidence.
        extra_paths: Additional stock files used by the selected native case.
    """
    fields = {"Uid", "Gid", "CapEff", "CapPrm", "CapAmb", "NoNewPrivs"}
    credentials = {}
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition(":")
        if separator and key in fields:
            credentials[key] = value.strip()
    self.result["app_credentials"] = credentials
    require(set(credentials) == fields, "application credential evidence is incomplete")
    paths = [Path("/usr/bin/hotkeygen"), Path("/usr/bin/evmapy"), *extra_paths]
    paths.extend(
        Path("/etc/hotkeygen") / (name + ".conf")
        for name in ("default_mapping", "default_context", "common_context")
    )
    specification = importlib.util.find_spec("evmapy")
    if specification is None or not specification.submodule_search_locations:
        message = "packaged evmapy Python modules are unavailable"
        raise ProbeError(message)
    for directory in specification.submodule_search_locations:
        paths.extend(sorted(Path(directory).glob("*.py")))
    self.stock_paths = sorted(set(paths))
    self.stock_baseline = {str(path): path.read_bytes() for path in self.stock_paths}
    self.stock_evidence = {"unchanged": False}
    self.result["stock_integrity"] = self.stock_evidence


def record_final_stock(self: "PreparationOwner") -> None:
    """Compare the observed stock inputs directly after diagnostic cleanup."""
    evidence = self.stock_evidence
    if evidence is None:
        return
    unchanged = all(
        path.read_bytes() == self.stock_baseline[str(path)] for path in self.stock_paths
    )
    evidence["unchanged"] = unchanged
    require(unchanged, "packaged stock input files changed during diagnostic")


def status() -> dict[str, object]:
    """Read a safe supervisor status and validate its record-array boundary."""
    try:
        info = STATUS.lstat()
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == 0
            and not info.st_mode & 0o022,
            "unsafe supervisor status file",
        )
        data = object_record(json.loads(STATUS.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return {}
    require(
        not data.get("error"),
        "supervisor reported failure: " + str(data.get("error")),
    )
    sources(data)
    return data


def setup(self: "PreparationOwner") -> None:
    """Validate isolation and the operator gate before allocating input."""
    destination = os.environ.get("GOW_INPUT_TRIAL_RESULTS")
    if not destination or not Path(destination).is_absolute():
        message = "GOW_INPUT_TRIAL_RESULTS must be an absolute results directory"
        raise ProbeError(message)
    directory = Path(destination)
    require(directory.is_dir(), "results directory does not exist")
    self.output = directory / "transport-probe.json"
    require(
        not self.output.exists() and not self.output.is_symlink(),
        "refusing to overwrite an existing transport-probe.json",
    )
    require(os.getuid() != 0, "probe must run as the non-root application UID")
    require(
        Path("/.dockerenv").exists() and Path("/usr/bin/hotkeygen").is_file(),
        "probe requires the actual stock container",
    )
    require(
        os.environ.get("DISPLAY") == ":0" and os.environ.get("XAUTHORITY"),
        "missing authenticated stock X11 app environment",
    )
    require(
        not any(key in os.environ for key in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET")),
        "application Wayland environment is forbidden",
    )
    self.record_evidence()
    if os.environ.get("GOW_NATIVE_RESULTS"):
        publish_json(
            directory / "startup.json",
            {"uid": os.getuid(), "gid": os.getgid(), "mode": "stock-receivers"},
        )
    self.wait_operator_gate(directory)

    def final_ready() -> dict[str, object] | None:
        data = self.status()
        finals = [
            source
            for source in sources(data)
            if source.get("name") == "batocera hotkeys"
        ]
        if not data.get("ready") or not data.get("worker_connected") or not finals:
            return None
        require(len(finals) == 1, "expected exactly one pinned stock final device")
        return finals[0]

    final = wait_for("connected XTEST worker and pinned final source", final_ready, 25)
    self.source_records.append(final)
    # Stock evdev is deliberately loaded only after native permission.
    self.evdev = importlib.import_module("evdev")
    require(
        EVMAPY.is_dir() and not EVMAPY.is_symlink(),
        "stock evmapy runtime directory missing",
    )
    require(
        not list(EVMAPY.glob("*.json")),
        "existing controller configurations would exceed trial scope",
    )
    require(
        not any(
            path.exists() or path.is_symlink()
            for path in (EVMAPY / "evmapy.socket", EVMAPY / "ready")
        ),
        "existing evmapy state is not owned by this trial",
    )
    if CONTEXT.exists() or CONTEXT.is_symlink():
        require(stat.S_ISREG(CONTEXT.lstat().st_mode), "unsafe hotkeygen context")
        self.context_identity = file_identity(CONTEXT)
        self.context_bytes = CONTEXT.read_bytes()
        self.original_context = object_record(json.loads(self.context_bytes))
        if not isinstance(self.original_context.get("name"), str):
            message = "stock context name is not a string"
            raise ProbeError(message)
        object_record(self.original_context.get("keys"))
    self.context_saved = True
    self.work = Path(tempfile.mkdtemp(prefix="gow-input-trial-", dir="/var/run"))
    self.work_identity = file_identity(self.work)
    self.receiver = Receiver()
    self.new_pad()
    self.start_evmapy()


def wait_operator_gate(self: "PreparationOwner", directory: Path) -> None:
    """Require the owned inspection gate before allowing any synthetic input."""
    gate_value = os.environ.get("GOW_INPUT_TRIAL_GATE")
    if not gate_value or not Path(gate_value).is_absolute():
        message = "GOW_INPUT_TRIAL_GATE must name an absolute inspection gate file"
        raise ProbeError(message)
    gate = Path(gate_value)
    require(
        gate.parent.resolve() == directory.resolve()
        or (
            os.environ.get("GOW_NATIVE_LEASE") == str(gate)
            and gate.parent.name == ".native-control"
            and gate.parent.parent.resolve() == directory.parent.resolve()
        ),
        "operator gate must be inside the owned results/control directory",
    )

    def gate_open() -> bool:
        try:
            info = gate.lstat()
        except FileNotFoundError:
            return False
        require(
            stat.S_ISREG(info.st_mode),
            "operator gate is not a regular non-symlink file",
        )
        return True

    wait_for(
        "operator container-inspection gate before creating input",
        gate_open,
        90,
        check_permission=False,
    )
    input_permitted()
    self.result["operator_gate_observed"] = True
