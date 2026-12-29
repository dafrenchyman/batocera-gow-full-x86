"""Selected-guest Xemu judgments and original retained publications."""

import json
from pathlib import Path

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.projection import (
    sanitize,
    selected_probe_evidence,
)
from tests.integration.local.native.reports.xemu.native_fixtures import (
    native_xemu_fixture,
)
from tests.integration.local.native.validation.audio.fixtures import audio_health
from tests.integration.local.native.validation.evidence_fixtures import fixture_png

CASE = "xbox-xemu"


def guest_judgments() -> dict[str, object]:
    """Describe synthetic selected-content pixels, never real private media."""
    return {
        "selected_guest": True,
        "bios_only": False,
        "description": "Synthetic selected guest title, not Xbox firmware animation",
    }


def published_xemu_files(tmp_path: Path) -> tuple[Path, Path]:
    """Retain real private files around modeled external native observations."""
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700, parents=True)
    _, world, probe, receipt, configuration = native_xemu_fixture()
    blobs = {
        CASE + "-emulator-probe.json": json.dumps(
            selected_probe_evidence(probe)
        ).encode(),
        CASE + "-stock-game-stop-receipt.json": json.dumps(receipt).encode(),
        CASE + "-selection.json": json.dumps(
            {
                "schema": 1,
                "system": "xbox",
                "identity": record(probe["media"])["identity"],
                "entry": world.selection_entry,
            }
        ).encode(),
        CASE + "-selected.log": b"synthetic selected diagnostic",
        CASE + "-emulator-before-exit.png": fixture_png(),
    }
    for name, data in blobs.items():
        path = directory / name
        path.write_bytes(data)
        path.chmod(0o600)
    report = {
        "schema": 1,
        "run_id": "a6" * 16,
        "status": "passed",
        "tier": "xbox-smoke",
        "image": configuration.image,
        "source": configuration.source,
        "stock_sha256": configuration.stock_sha256,
        "build_id": configuration.build_id,
        **configuration.image_selection.record(),
        "render_node": configuration.render_node,
        "video_caps": configuration.video_caps,
        "requested_mode": {"width": 1, "height": 1, "refresh": 60},
        "preflight": {"runtime_local": "/run/fixture-sockets"},
        "evidence_complete": True,
        "cleanup_complete": True,
        "acceptance_complete": False,
        "service_health": {
            "wolf_id": "a" * 64,
            "wolf_started": "fixture",
            "wolf_running": True,
            "pulse_socket": True,
            "pulse_audio": audio_health(),
        },
        "cases": [
            {
                "name": CASE,
                "status": "passed",
                "visual_acceptance": "unreviewed",
                "report": sanitize(probe),
                "captures": {name: name for name in blobs},
                "evidence": {"assertions_validated": True},
                "cleanup": {
                    "status": "passed",
                    "lobby_absent": True,
                    "container_absent": True,
                    "state_removed": True,
                },
                "isolation": {
                    "private_pid_ipc_network": True,
                    "default_seccomp": True,
                    "automatic_home_udev": True,
                    "readonly_content": True,
                    "effective_mounts": [
                        {"destination": name, "kind": "bind", "writable": writable}
                        for name, writable in (
                            ("/home/retro", True),
                            ("/run/udev", True),
                            ("/home/retro/userdata/roms", False),
                            ("/home/retro/userdata/bios", False),
                            ("/usr/bin/fake-udev", False),
                        )
                    ],
                },
            }
        ],
    }
    raw = directory / "report.json"
    raw.write_bytes(json.dumps(report).encode())
    raw.chmod(0o600)
    stock = tmp_path / "stock.json"
    stock.write_bytes(json.dumps({"entries": configuration.inventory}).encode())
    return raw, stock


def damage_retained_xemu(raw: Path, fault: str) -> None:
    """Corrupt a retained authority, not the reducer's return value."""
    if fault in ("missing-frame", "missing-receipt"):
        suffix = (
            "emulator-before-exit.png"
            if fault == "missing-frame"
            else "stock-game-stop-receipt.json"
        )
        (raw.parent / (CASE + "-" + suffix)).unlink()
    elif fault == "changed-stock-callback":
        path = raw.parent / (CASE + "-stock-game-stop-receipt.json")
        receipt = record(json.loads(path.read_bytes()))
        receipt["stock_dispatched"] = False
        path.write_bytes(json.dumps(receipt).encode())
    elif fault in ("source-overlay", "failed-cleanup"):
        report = record(json.loads(raw.read_bytes()))
        row = record(sequence(report["cases"])[0])
        if fault == "source-overlay":
            isolation = record(row["isolation"])
            mounts = sequence(isolation["effective_mounts"])
            mounts.append(
                {
                    "destination": "/opt/gow-full-x86/emulator_probe.py",
                    "kind": "bind",
                    "writable": False,
                }
            )
            isolation["effective_mounts"] = mounts
            row["isolation"] = isolation
        else:
            row["cleanup"] = {**record(row["cleanup"]), "state_removed": False}
        report["cases"] = [row]
        raw.write_bytes(json.dumps(report).encode())
