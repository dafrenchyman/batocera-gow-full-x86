"""Preserve native frontend identity contracts."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend.identity import (
    confined_process,
    native_status,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.selection import profile_selection
from tests.unit.runtime.diagnostics.frontend.process_fixtures import owned_root_command


@pytest.mark.parametrize("drop_bounding", [False, True])
@pytest.mark.parametrize("profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
def test_live_confined_process_requires_exact_identity_and_owned_ancestry(
    *, drop_bounding: bool, profile: str
) -> None:
    """A retained ceiling is legacy-only; identity, ancestry and NNP stay required."""
    executable = shutil.which("setpriv")
    if executable is None:
        pytest.skip("actual setpriv is required for this Linux identity boundary")
    uid, gid = os.getuid(), os.getgid()
    if drop_bounding and uid != 0:
        pytest.skip("clearing actual capability bounds requires root CAP_SETPCAP")
    if not drop_bounding:
        fields = dict(
            line.split(":", 1)
            for line in Path("/proc/self/status").read_text().splitlines()
            if ":" in line
        )
        if int(fields["CapBnd"], 16) == 0:
            pytest.skip("this caller already has no retained capability bound")
    identity: list[str] = []
    if uid == 0:
        uid, gid = 1000, 1000
        identity = ["--reuid", str(uid), "--regid", str(gid), "--groups", str(gid)]
    command = [
        executable,
        *identity,
        "--inh-caps=-all",
        "--ambient-caps=-all",
        *(["--bounding-set=-all"] if drop_bounding else []),
        "--no-new-privs",
        "--",
        sys.executable,
        "-S",
        str(Path(__file__).parents[1] / "executable_fixtures/process.py"),
    ]
    child = subprocess.Popen(command, stdout=subprocess.PIPE)  # noqa: S603 - exact setpriv/Python and stdlib-only owned fixture argv.
    try:
        assert child.stdout is not None
        assert child.stdout.readline() == b"ready\n"
        selection = profile_selection(profile)
        if not drop_bounding and profile == "batocera-v44-v3":
            with pytest.raises(DiagnosticError, match="ancestry not observed"):
                confined_process(
                    pid=child.pid,
                    uid=uid,
                    gid=gid,
                    ancestor=os.getpid(),
                    selection=selection,
                )
            return
        snapshot = confined_process(
            pid=child.pid, uid=uid, gid=gid, ancestor=os.getpid(), selection=selection
        )
        assert snapshot["pid"] == child.pid
        assert snapshot["uid"] == uid
        assert snapshot["gid"] == gid
        assert snapshot["capability_free"] is True
        assert snapshot["no_new_privileges"] is True
        assert snapshot["start"] != 0
        capabilities = snapshot["capabilities"]
        assert isinstance(capabilities, dict)
        if drop_bounding:
            assert capabilities["CapBnd"] == "0000000000000000"
        else:
            assert int(str(capabilities["CapBnd"]), 16) != 0
        for key in ("CapInh", "CapPrm", "CapEff", "CapAmb"):
            assert capabilities[key] == "0000000000000000"
        with pytest.raises(DiagnosticError, match="identity differs"):
            confined_process(
                pid=child.pid,
                uid=uid + 1,
                gid=gid,
                ancestor=os.getpid(),
                selection=selection,
            )
        with pytest.raises(DiagnosticError, match=r"outside.*ancestry"):
            confined_process(
                pid=child.pid,
                uid=uid,
                gid=gid,
                ancestor=child.pid,
                selection=selection,
            )
    finally:
        child.kill()
        child.wait(timeout=5)
        if child.stdout is not None:
            child.stdout.close()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "route",
        "evdev-route",
        "parent-keyboard",
        "parent-pointer",
        "final",
        "descriptors",
        "pid",
        "error",
    ],
)
def test_native_status_requires_root_owned_final_evdev_and_parent_seat_routes(
    tmp_path: Path, fault: str
) -> None:
    """Configured parent routes do not replace the retained final evdev proof."""
    path = tmp_path / "status.json"
    assert native_status(path) is None
    status: dict[str, object] = {
        "ready": True,
        "display_backend": "stock-labwc",
        "route": "stock-final-keyboard-to-LabWC-libinput",
        "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
        "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
        "sources": [
            {"role": "final", "name": "batocera hotkeys", "source_pid": os.getpid()}
        ],
        "compositor_pid": os.getpid(),
        "input_fds": [5],
    }
    if fault == "route":
        status["display_backend"] = "xwayland-openbox"
    elif fault == "evdev-route":
        status["route"] = "foreign"
    elif fault == "parent-keyboard":
        status.pop("parent_keyboard_route")
    elif fault == "parent-pointer":
        status.pop("parent_pointer_route")
    elif fault == "final":
        status["sources"] = []
    elif fault == "descriptors":
        status["input_fds"] = []
    elif fault == "pid":
        status["compositor_pid"] = 0
    elif fault == "error":
        status["error"] = "owned device lost"
    path.write_text(json.dumps(status))
    path.chmod(0o600)
    subprocess.run(  # noqa: S603 - bounded ownership of this disposable status only.
        owned_root_command("chown", "0:0", str(path)), check=True, timeout=5
    )
    # The root-owned file must remain readable to the actual test application.
    subprocess.run(  # noqa: S603 - fixed readable mode of the same owned file.
        owned_root_command("chmod", "0644", str(path)), check=True, timeout=5
    )
    if fault != "none":
        with pytest.raises(DiagnosticError):
            native_status(path)
    else:
        assert native_status(path) == status
