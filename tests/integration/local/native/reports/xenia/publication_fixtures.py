"""Original current and selected43 Xenia review artifact publications."""

import copy
import json
from pathlib import Path

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.projection import (
    sanitize,
    selected_probe_evidence,
)
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.reports.mrboom.model_fixtures import (
    legacy_mrboom_probe,
    mutable_receipt,
)
from tests.integration.local.native.reports.xenia.session_fixtures import (
    V44,
    xenia_probe,
)
from tests.integration.local.native.reports.xenia.windows_observation_fixtures import (
    encode,
    publish_windows_observation,
    samples,
)
from tests.integration.local.native.validation.evidence_fixtures import fixture_png
from tests.integration.local.native.validation.xenia_review_fixtures import (
    CAPTURES,
    CASE,
    review_report,
)


def published_xenia_files(tmp_path: Path) -> tuple[Path, Path]:
    """Retain private filesystem evidence over modeled native observations."""
    root = tmp_path / "native"
    root.mkdir(mode=0o700, parents=True)
    probe, receipts = xenia_probe()
    payload = encode(samples())
    blobs = {
        CASE + "-emulator-probe.json": json.dumps(
            selected_probe_evidence(probe)
        ).encode(),
        CASE + "-stock-game-stop-receipt.json": json.dumps(receipts).encode(),
        CASE + "-selection.json": json.dumps(
            {
                "schema": 1,
                "system": "xbox360",
                "identity": "1" * 32,
                "entry": "xbox360/synthetic.iso",
            }
        ).encode(),
        CASE + "-selected.log": b"synthetic selected diagnostic",
        **{CASE + "-" + name: fixture_png() for name in CAPTURES},
        **{
            CASE + "-xenia-" + phase + "-windows-observer.json": (
                publish_windows_observation(
                    root=tmp_path, payload=payload, phase=phase
                ).read_bytes()
            )
            for phase in ("fresh", "cold")
        },
    }
    for name, data in blobs.items():
        path = root / name
        path.write_bytes(data)
        path.chmod(0o600)
    report = review_report()
    report.update(
        run_id="2" * 32,
        selectors=["xenia/canary"],
        source="e" * 40,
        stock_sha256="c" * 64,
        render_node="/dev/dri/renderD128",
        video_caps="video/x-raw",
        requested_mode={"width": 1, "height": 1, "refresh": 60},
        preflight={"runtime_local": "/run/fixture-sockets"},
    )
    row = record(sequence(report["cases"])[0])
    row.update(
        report=sanitize(probe),
        captures={name: name for name in blobs},
        isolation={
            "private_pid_ipc_network": True,
            "default_seccomp": True,
            "automatic_home_udev": True,
            "readonly_content": True,
            "effective_mounts": [
                {"destination": destination, "kind": "bind", "writable": writable}
                for destination, writable in (
                    ("/home/retro", True),
                    ("/run/udev", True),
                    ("/home/retro/userdata/roms", False),
                    ("/home/retro/userdata/bios", False),
                    ("/usr/bin/fake-udev", False),
                )
            ],
        },
    )
    report["cases"] = [row]
    raw = root / "report.json"
    raw.write_bytes(json.dumps(report).encode())
    raw.chmod(0o600)
    stock = tmp_path / "stock.json"
    stock.write_bytes(
        json.dumps(
            {
                "entries": {
                    path: {"path": path}
                    for path in emulator_case(CASE).inventory_paths(V44)
                }
            }
        ).encode()
    )
    return raw, stock


def published_legacy_xenia_files(
    tmp_path: Path,
) -> tuple[Path, Path, dict[str, object]]:
    """Retain selected43 fresh/cold evidence for public review consumers."""
    record = mutable_receipt

    raw, stock = published_xenia_files(tmp_path)
    selection = ImageSelection("43.1", "generic", "xwayland-openbox")
    report = record(json.loads(raw.read_bytes()))
    report.update(selection.record())
    probe, _receipts = xenia_probe()
    legacy = legacy_mrboom_probe()
    probe["image_selection"] = selection.record()
    record(probe["media"])["catalog_id"] = "43.1:generic:stock-catalog"
    record(record(probe["pad_discovery"])["sdl_object"])["inventory_path"] = (
        StockContract(selection).sdl2
    )
    sessions = [record(value) for value in sequence(probe["xenia_sessions"])]
    for session in sessions:
        session["legacy_default_context"] = copy.deepcopy(
            legacy["legacy_default_context"]
        )
        completion = copy.deepcopy(record(legacy["legacy_stock_completion"]))
        transition = record(session["transition"])
        completion["emulator"] = transition["emulator"]
        completion["launcher"] = record(session["termination_observation"])["launcher"]
        display = record(transition["stock_launch_display"])
        window = copy.deepcopy(
            record(record(legacy["transition"])["stock_launch_display"])["window"]
        )
        record(window).update(record(transition["emulator"]))
        display["window"] = window
        display["protocol"] = "x11"
        session["legacy_stock_completion"] = completion
        record(session["termination_observation"])["launcher_source"] = StockContract(
            selection
        ).launcher_source
        consumption = record(session["native_device_consumption"])
        consumption.pop("final_route")
        consumption["display_protocol"] = "x11"
        chord = record(session["chord"])
        chord["route"] = "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
        forwarding = record(chord["ordinary_forwarding"])
        forwarding.update(route=chord["route"], device=completion["device_before"])
        forwarding["event_reader"] = copy.deepcopy(completion["event_reader"])
        forwarding["non_key_events"] = []
        forwarding.pop("admission")
        session["backend_identity"] = {
            "variant": "xenia-canary",
            "executable": "/usr/xenia-canary/xenia_canary.exe",
            "wine": "/usr/wine/wine-proton/bin/wine64",
            "wine_loader": "/usr/wine/wine-proton/bin/wine64-preloader",
            "wine_server_parented": False,
            "copied_pe_matches_stock": True,
            "stock_source": StockContract(selection).emulator_sources("xenia-canary"),
            "process": {
                **record(transition["emulator"]),
                "parent": record(
                    record(session["termination_observation"])["launcher"]
                )["pid"],
                "uid": 1000,
                "prefix": "/userdata/system/wine-bottles/xbox360",
                "argv": [
                    "/userdata/system/wine-bottles/xbox360/xenia-canary/xenia_canary.exe",
                    "z:/userdata/roms/xbox360/synthetic.iso",
                ],
            },
        }
        record(session["stock_completion"]).update(
            autonomous_launcher_exit=True,
            hook_receipt=None,
        )
        for capture in sequence(transition["captures"]):
            record(capture)["mechanism"] = "authenticated-libX11-XGetImage-stock-Pillow"
    for capture in sequence(probe["captures"]):
        record(capture)["mechanism"] = "authenticated-libX11-XGetImage-stock-Pillow"
    probe.update(sessions[-1])
    probe["xenia_sessions"] = sessions
    row = record(sequence(report["cases"])[0])
    record(row["captures"]).pop(CASE + "-stock-game-stop-receipt.json")
    row["report"] = sanitize(probe)
    raw.write_bytes(json.dumps(report).encode())
    (raw.parent / (CASE + "-emulator-probe.json")).write_bytes(
        json.dumps(selected_probe_evidence(probe)).encode(),
    )
    stock.write_bytes(
        json.dumps(
            {
                "entries": {
                    path: {"path": path}
                    for path in emulator_case(CASE).inventory_paths(selection)
                },
            }
        ).encode()
    )
    return raw, stock, probe
