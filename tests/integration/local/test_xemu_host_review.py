"""Selected-guest review controls over synthetic files, not native acceptance."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.native_integration import (
    consume_native_review,
    main,
    review_xemu_artifacts,
    sanitize,
    selected_probe_evidence,
)
from batocera_gow.host.native_remote import NativeError, record, sequence

from .audio_fixtures import audio_health
from .test_mrboom_host import native_xemu_fixture
from .test_native_integration import fixture_png

CASE = "xbox-xemu"
PROJECT_ROOT = Path(__file__).resolve().parents[3]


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


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing",
        "bios-only",
        "truthy",
        "empty-description",
        "missing-frame",
        "missing-receipt",
        "changed-stock-callback",
        "source-overlay",
        "failed-cleanup",
    ],
)
def test_xemu_review_requires_selected_guest_and_all_machine_gates(
    tmp_path: Path, fault: str
) -> None:
    """Neither BIOS pixels nor review replace actor, stock or cleanup proof."""
    raw, stock = published_xemu_files(tmp_path)
    judgments = guest_judgments()
    if fault == "missing":
        judgments = {}
    elif fault == "bios-only":
        judgments.update(
            selected_guest=False, bios_only=True, description="Xbox boot animation"
        )
    elif fault == "truthy":
        judgments["selected_guest"] = 1
    elif fault == "empty-description":
        judgments["description"] = " "
    damage_retained_xemu(raw, fault)
    original = raw.read_bytes()
    if fault != "none":
        with pytest.raises((NativeError, OSError)):
            review_xemu_artifacts(
                raw,
                stock,
                reviewer="independent",
                judgments=judgments,
                project_root=PROJECT_ROOT,
            )
    else:
        reviewed = review_xemu_artifacts(
            raw,
            stock,
            reviewer="independent",
            judgments=judgments,
            project_root=PROJECT_ROOT,
        )
        consumed = consume_native_review(
            raw, reviewed / "report.json", stock, project_root=PROJECT_ROOT
        )
        assert consumed["acceptance_complete"] is True
        assert record(consumed["visual_acceptance"])["judgments"] == judgments
        assert (reviewed / (CASE + "-qualification.json")).exists()
    assert raw.read_bytes() == original
    assert record(json.loads(raw.read_bytes()))["acceptance_complete"] is False


def test_xemu_review_cli_and_consumer_refuse_changed_retained_frame(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Public CLI and replay share exact bytes, not a copied success marker."""
    raw, stock = published_xemu_files(tmp_path)
    judgments_path = tmp_path / "judgments.json"
    judgments_path.write_bytes(json.dumps(guest_judgments()).encode())
    judgments_path.chmod(0o600)
    assert (
        main(
            [
                "review",
                "--review-report",
                str(raw),
                "--stock-manifest",
                str(stock),
                "--review-case",
                CASE,
                "--reviewer",
                "cli-reviewer",
                "--judgments",
                str(judgments_path),
                "--project-root",
                str(PROJECT_ROOT),
            ]
        )
        == 0
    )
    reviewed = Path(capsys.readouterr().out.strip())
    consumed = consume_native_review(raw, reviewed, stock, project_root=PROJECT_ROOT)
    assert consumed["acceptance_complete"] is True
    (reviewed.parent / (CASE + "-emulator-before-exit.png")).write_bytes(b"changed")
    with pytest.raises(NativeError):
        consume_native_review(raw, reviewed, stock, project_root=PROJECT_ROOT)
