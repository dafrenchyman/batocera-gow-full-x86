"""Exercise actual root-owned publication and hostile filesystem replacements."""

import json
import os
import sys
import tempfile
from pathlib import Path

from batocera_gow.host.remote_payload.native.observations.evidence import (
    collect_evidence,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from batocera_gow.runtime.input.receipt import publish_stock_game_receipt

scenario = sys.argv[1]
with tempfile.TemporaryDirectory(prefix="stock-game-receipt-") as temporary:
    root = Path(temporary)
    if scenario.startswith("collect-"):
        case = sys.argv[2] if len(sys.argv) > 2 else "mrboom-mrboom"
        if case not in (
            "mrboom-mrboom",
            "psx-duckstation",
            "xbox-xemu",
            "xbox360-xenia-canary",
        ):
            raise ValueError(case)
        display_backend = sys.argv[3] if len(sys.argv) > 3 else "stock-labwc"
        if display_backend not in ("stock-labwc", "xwayland-openbox"):
            raise ValueError(display_backend)
        state = OwnedState(root, "0" * 32 + "-" + case, "owned-test", 1000, 1000)
        pin = state.allocate()
        control = state.path / ".native-control"
        info = control.stat()
        value: dict[str, object] = {
            "status": "passed",
            "event": "gameStop",
            "caller": {"pid": 42},
        }
        if scenario not in ("collect-missing", "collect-terminal-missing"):
            publish_stock_game_receipt(control, (info.st_dev, info.st_ino), value)
        if scenario == "collect-wrong-owner":
            os.chown(control / "stock-game-stop.json", 1000, 1000)
        if scenario == "collect-malformed":
            (control / "stock-game-stop.json").write_bytes(b"{")
        identifier = sys.argv[4]
        _, marker, control_name = identifier.partition("/refusal/")
        probe: dict[str, object] = {"status": "failed" if marker else "passed"}
        if marker:
            boundary = (
                "stock-launcher" if control_name == "launcher-error" else "before-chord"
            )
            probe["intentional_fault"] = {
                "control": control_name,
                "boundary": boundary,
                "applied": True,
            }
            probe["expected_refusal"] = {
                "control": control_name,
                "boundary": boundary,
                "status": "observed",
            }
        if scenario == "collect-terminal-missing":
            probe.update(
                status="failed",
                chord={"pressed": True, "released": True},
                termination_observation={
                    "emulator": {"live": False},
                    "launcher": {"code": 0},
                },
            )
        report = state.path / ".native-evidence/emulator-probe.json"
        report.write_text(json.dumps(probe), encoding="utf-8")
        report.chmod(0o600)
        os.chown(report, 1000, 1000)
        os.environ["PATH"] = "/unavailable-docker-after-runtime-exit"
        operation = Operations(
            {
                "timeout": 5,
                "wolf_container": "not-a-real-container",
                "api_socket": "/not-a-real-socket",
                "files": ["emulator-probe.json"],
                "display_backend": display_backend,
                "release": "44" if display_backend == "stock-labwc" else "43.1",
                "cpu_variant": "v3" if display_backend == "stock-labwc" else "generic",
                "canonical_id": identifier,
            }
        )
        result = collect_evidence(context=operation, state=state, pin=pin)
        sys.stdout.write(json.dumps(result) + "\n")
        raise SystemExit
    control = root / "control"
    control.mkdir(mode=0o755)
    info = control.stat()
    expected = info.st_dev, info.st_ino
    value = {"status": "passed", "event": "gameStop", "caller": {"pid": 42}}
    target = control / "stock-game-stop.json"
    if scenario == "replaced-directory":
        control.rename(root / "old")
        control.mkdir(mode=0o755)
    elif scenario == "symlink-directory":
        control.rename(root / "old")
        control.symlink_to(root / "old", target_is_directory=True)
    elif scenario == "wrong-owner":
        os.chown(control, 1000, 1000)
    elif scenario == "writable-directory":
        control.chmod(0o777)
    elif scenario == "occupied-file":
        target.write_text("other owner")
    elif scenario == "symlink-file":
        outside = root / "outside"
        outside.write_text("untouched")
        target.symlink_to(outside)
    try:
        publish_stock_game_receipt(control, expected, value)
    except OSError as error:
        result = {"refused": True, "error_type": type(error).__name__}
    else:
        result = {
            "refused": False,
            "receipt": json.loads(target.read_text()),
            "uid": target.stat().st_uid,
            "mode": target.stat().st_mode & 0o777,
            "nlink": target.stat().st_nlink,
        }
        try:
            publish_stock_game_receipt(control, expected, {"event": "replacement"})
        except FileExistsError:
            result["repeat_refused"] = True
        result["original_retained"] = json.loads(target.read_text()) == value
    if scenario == "occupied-file":
        result["other_retained"] = target.read_text() == "other owner"
    if scenario == "symlink-file":
        result["outside_retained"] = (root / "outside").read_text() == "untouched"
    sys.stdout.write(json.dumps(result) + "\n")
