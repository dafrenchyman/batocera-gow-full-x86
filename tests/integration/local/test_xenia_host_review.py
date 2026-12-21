"""Synthetic review controls never establish licensed guest or native acceptance."""

import base64
import copy
import dataclasses
import json
import subprocess
import sys
from pathlib import Path
from typing import override

import pytest

from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import (
    Coordinator,
    consume_native_review,
    main,
    review_xenia_artifacts,
    sanitize,
    selected_probe_evidence,
)
from batocera_gow.host.native_matrix import review_xenia_report
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.xenia import observed_input
from batocera_gow.runtime.emulator_lifecycle import PrivateOutput
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.media_catalog import emulator_case, load_catalog
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .audio_fixtures import audio_health
from .mrboom_host_fixtures import legacy_mrboom_probe, mrboom_probe, mutable_receipt
from .test_native_integration import FakeClock, World, config, fixture_png
from .test_xenia_native import encode, samples

V44 = ImageSelection("44", "v3", "stock-labwc")
PROJECT_ROOT = Path(__file__).resolve().parents[3]

CASE = "xbox360-xenia-canary"
CAPTURES = (
    "xenia-fresh-before-input.png",
    "xenia-fresh-after-input.png",
    "xenia-cold-before-input.png",
    "xenia-cold-after-input.png",
)


def judgments() -> dict[str, object]:
    """Describe fixture-only states rather than assert an actual private title."""
    return {
        phase: {
            "rendered_content": True,
            "controller_response": True,
            "before": "Synthetic selected guest start screen",
            "after": "Synthetic selected guest profile screen",
            "response": "Start opened the profile screen",
        }
        for phase in ("fresh", "cold")
    }


def review_report() -> dict[str, object]:
    """Model already-validated coordinator rows at the public review seam."""
    captures = {CASE + "-" + name: CASE + "-" + name for name in CAPTURES}
    return {
        "schema": 1,
        "status": "passed",
        "selectors": ["xenia/canary"],
        "image": "sha256:" + "d" * 64,
        "build_id": "f" * 32,
        **ImageSelection("44", "v3", "stock-labwc").record(),
        "evidence_complete": True,
        "cleanup_complete": True,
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
                "captures": captures,
                "evidence": {"assertions_validated": True},
                "cleanup": {
                    "status": "passed",
                    "lobby_absent": True,
                    "container_absent": True,
                    "state_removed": True,
                },
            }
        ],
    }


def apply_judgment_fault(fault: str, decisions: dict[str, object]) -> None:
    """Corrupt only the independently supplied cold-session visual judgment."""
    if fault == "missing-cold":
        decisions.pop("cold")
    elif fault in (
        "render-false",
        "response-false",
        "truthy-response",
        "empty-response",
    ):
        cold = record(decisions["cold"])
        if fault == "render-false":
            cold["rendered_content"] = False
        elif fault == "response-false":
            cold["controller_response"] = False
        elif fault == "truthy-response":
            cold["controller_response"] = 1
        else:
            cold["response"] = " "
        decisions["cold"] = cold


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing-cold",
        "render-false",
        "response-false",
        "truthy-response",
        "empty-response",
        "missing-frame",
        "machine-failed",
        "cleanup-failed",
        "health-failed",
        "audio-proof-missing",
        "overlay",
        "blank-reviewer",
    ],
)
def test_review_requires_independent_fresh_and_cold_render_and_response(
    fault: str,
) -> None:
    """Recognition and producer flags cannot fill missing or false judgments."""
    report = review_report()
    decisions = judgments()
    reviewer = "independent-reviewer"
    row = record(sequence(report["cases"])[0])
    captures = dict(record(row["captures"]))
    artifacts = {name: str(path) for name, path in captures.items()}
    apply_judgment_fault(fault, decisions)
    if fault == "missing-frame":
        artifacts.pop(CASE + "-xenia-cold-after-input.png")
    elif fault == "machine-failed":
        report["status"] = "failed"
    elif fault == "cleanup-failed":
        report["cleanup_complete"] = False
    elif fault == "health-failed":
        report["service_health"] = {"status": "failed"}
    elif fault == "audio-proof-missing":
        health = record(report["service_health"])
        health.pop("pulse_audio")
        report["service_health"] = {**health, "pulse_sinks": 1, "pulse_sources": 1}
    elif fault == "overlay":
        report["experimental_overlay"] = True
    elif fault == "blank-reviewer":
        reviewer = " "
    original = copy.deepcopy(report)
    if fault != "none":
        with pytest.raises(NativeError):
            review_xenia_report(
                report=report,
                reviewer=reviewer,
                judgments=decisions,
                artifacts=artifacts,
            )
    else:
        reviewed = review_xenia_report(
            report=report, reviewer=reviewer, judgments=decisions, artifacts=artifacts
        )
        assert reviewed["acceptance_complete"] is True
        assert record(reviewed["visual_acceptance"])["judgments"] == decisions
        assert record(sequence(reviewed["cases"])[0])["visual_acceptance"] == "accepted"
    assert report == original


def xenia_probe() -> tuple[dict[str, object], dict[str, object]]:
    """Model two separately pinned launches with raw root callbacks."""
    probe, original_receipt = mrboom_probe()
    probe.pop("menu_chords")
    probe.pop("session_timing")
    profile: dict[str, object] = {
        "name": "synthetic-suite",
        "definition": "/opt/gow-full-x86/suite-gamepad.json",
        "template": "/opt/gow-full-x86/suite-es-input.cfg",
        "event_device": [13, 78],
        "guid": "03" * 16,
        "qualified_controls": ["a", "start"],
        "stock_controller_config_consumed": True,
    }
    probe.update(
        case=CASE,
        system="xbox360",
        backend="xenia-canary",
        core="xenia-canary",
        assertions="stock-native-observed-exit-v3",
        negative_control="none",
        image_selection=V44.record(),
        profile=profile,
        media={"identity": "1" * 32, "catalog_id": "44:v3:stock-catalog"},
        prerequisites={"firmware": "none-declared-for-selected-disc"},
        backend_identity={
            "executable": "/usr/xenia-canary/xenia_canary.exe",
            "variant": "xenia-canary",
        },
        pad_discovery={
            "event_device": [13, 78],
            "discovery_mode": {"udev_selected": True},
            "publication": {
                "properties": {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1"},
                "classifier_path": "/usr/bin/udevadm",
            },
            "sdl_object": {
                "status": "mapped",
                "inventory_path": StockContract(V44).sdl2,
            },
            "udev_object": {
                "status": "mapped",
                "inventory_path": "/lib/libudev.so.1.6.3",
            },
        },
        captures=[
            {
                "path": name,
                "width": 1,
                "height": 1,
                "mechanism": "stock grim/wlr-screencopy",
            }
            for name in CAPTURES
        ],
    )
    consumption = record(probe["native_device_consumption"])
    consumption.update(
        input_source="stock-Winebus-Windows-SDL",
        stock_exit_context="xenia",
        prefix_pad_readers=[{"pid": 95, "start": 935}],
        windows_samples="raw-and-mapped-press-axis-release",
        pad_device=[13, 78],
        opened_devices=[[13, 78]],
        environment={
            "suite_mapping_consumed": True,
            "sdl_mapping_guid": "03" * 16,
            "WINEARCH": "win64",
            "WINEPREFIX": "/userdata/system/wine-bottles/xbox360",
            "SDL_JOYSTICK_HIDAPI": "0",
        },
    )
    probe["native_device_consumption"] = consumption
    forwarding = record(record(probe["chord"])["ordinary_forwarding"])
    forwarding.update(
        context=["xenia", {"exit": [56, 62]}],
        expected_keys=[56, 62],
        events=[[1, key, value] for value in (1, 0) for key in (56, 62)],
    )
    chord = record(probe["chord"])
    chord["ordinary_forwarding"] = forwarding
    probe["chord"] = chord
    sessions: list[object] = []
    receipts: dict[str, object] = {}
    for index, phase in enumerate(("fresh", "cold")):
        emulator = {"pid": 91 + index * 100, "start": 931 + index * 100}
        launcher = {"pid": 90 + index * 100, "start": 930 + index * 100, "code": 0}
        transition = copy.deepcopy(record(probe["transition"]))
        transition.pop("interaction", None)
        transition.update(emulator=emulator)
        display = record(transition["stock_launch_display"])
        display.update(
            active_pid=emulator["pid"],
            exact_backend_loaded=True,
            selected_disc_open=True,
            render_window=True,
            non_dialog=True,
        )
        transition["stock_launch_display"] = display
        receipt = copy.deepcopy(original_receipt)
        receipt.update(
            emulator=emulator,
            launcher=launcher,
            arguments=[
                "gameStop",
                "xbox360",
                "xenia-canary",
                "xenia-canary",
                "/userdata/roms/xbox360/synthetic.iso",
            ],
        )
        session: dict[str, object] = {
            "phase": phase,
            "prefix_identity": [1, 99],
            "cold_after_exit": True,
            "prefix_readiness": {
                "before_launch": "absent" if phase == "fresh" else "ready",
                "warm": "ready",
                "cold_after_exit": True,
            },
            "process_observers_closed": True,
            "transition": transition,
            "termination_observation": {
                "mechanism": "pidfd-and-stock-launcher",
                "emulator": {**emulator, "live": False},
                "launcher": launcher,
                "launcher_source": StockContract(V44).launcher_source,
            },
            "chord": copy.deepcopy(chord),
            "native_device_consumption": copy.deepcopy(consumption),
            "stock_completion": {
                "window_absent": True,
                "default_context_reset": True,
                "autonomous_launcher_exit": False,
                "hook_receipt": receipt,
            },
            "windows_observer": observed_input(encode(samples()), 0),
            "gpu_libraries": {
                "status": "passed",
                "cuda": "libcuda.so.570.1",
                "vulkan_driver": "libGLX_nvidia.so.570.1",
                "injected_dependencies": ["libnvidia-gpucomp.so.570.1"],
                "stock_library_path_replaced": True,
                "cuda_preload": True,
                **emulator,
            },
            "guest_response": {
                "status": "pending-visual-review",
                "actions": [
                    "A-plus-left-X",
                    "neutral-release",
                    "Start",
                    "neutral-release",
                ],
                "before": "xenia-" + phase + "-before-input.png",
                "after": "xenia-" + phase + "-after-input.png",
            },
        }
        sessions.append(session)
        receipts[phase] = receipt
    probe.update(record(sessions[-1]))
    probe["xenia_sessions"] = sessions
    return probe, receipts


def publish_windows_observation(*, root: Path, payload: bytes, phase: str) -> Path:
    """Record a real local child's fixture bytes through the Canary publisher."""
    probe = EmulatorProbe(root, case=CASE)
    probe.xenia_phase = phase
    echo = Path(__file__).parent / "native_executable_fixtures/native_request_child.py"
    with subprocess.Popen(  # noqa: S603 - fixed in-tree fixture, payload on stdin.
        [
            sys.executable,
            str(echo),
            "echo-result",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        assert child.stderr is not None
        output = PrivateOutput(child.stdout)
        errors = PrivateOutput(child.stderr)
        child.stdin.write(payload)
        child.stdin.close()
        child.wait(timeout=3)
        complete = output.read_complete(timeout=1)
        assert complete == payload
        assert errors.read_complete(timeout=1) == b""
        probe.finish_windows_observer(
            observer=child, output=output, errors=errors, complete_payload=complete
        )
    return root / f"xenia-{phase}-windows-observer.json"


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


def apply_session_fault(fault: str, probe: dict[str, object]) -> None:
    """Corrupt one retained cold-session assertion without changing its summary."""
    sessions = sequence(probe["xenia_sessions"])
    session = record(sessions[1])
    if fault == "same-prefix":
        session["prefix_identity"] = [1, 100]
    elif fault == "same-process":
        fresh = record(sessions[0])
        session["transition"] = {
            **record(session["transition"]),
            "emulator": copy.deepcopy(record(fresh["transition"])["emulator"]),
        }
        session["termination_observation"] = {
            **record(session["termination_observation"]),
            "launcher": copy.deepcopy(
                record(fresh["termination_observation"])["launcher"]
            ),
        }
    elif fault == "missing-cold":
        probe["xenia_sessions"] = sessions[:1]
        return
    elif fault == "discovery-only":
        session["windows_observer"] = {
            **record(session["windows_observer"]),
            "sampled_press_axis_release": False,
        }
    elif fault == "warm":
        session["prefix_readiness"] = {
            **record(session["prefix_readiness"]),
            "warm": "pending",
        }
    elif fault == "gpu":
        session["gpu_libraries"] = {**record(session["gpu_libraries"]), "pid": 999}
    elif fault == "process-open":
        session["process_observers_closed"] = False
    elif fault == "neutral":
        chord = record(session["chord"])
        chord["ordinary_forwarding"] = {
            **record(chord["ordinary_forwarding"]),
            "neutral": False,
        }
        session["chord"] = chord
    sessions[1] = session
    probe["xenia_sessions"] = sessions


def apply_artifact_fault(fault: str, root: Path) -> None:
    """Change one captured file without altering the case's claimed outcome."""
    if fault == "missing-frame":
        (root / (CASE + "-xenia-cold-after-input.png")).unlink()
    elif fault == "callback":
        path = root / (CASE + "-stock-game-stop-receipt.json")
        receipts = json.loads(path.read_bytes())
        receipts["cold"]["independent"] = False
        path.write_bytes(json.dumps(receipts).encode())
    elif fault.startswith("observer-"):
        path = root / (CASE + "-xenia-cold-windows-observer.json")
        observer = json.loads(path.read_bytes())
        state = observer["output_state"]
        if fault == "observer-copy":
            payload = encode(samples()[:2] + samples()[-1:])
            observer.update(
                stdout_base64=base64.b64encode(payload).decode(), bytes=len(payload)
            )
            state.update(
                retained_bytes=len(payload),
                snapshot_bytes=len(payload),
                observed_bytes=len(payload),
            )
        elif fault == "observer-missing-count":
            del state["retained_bytes"]
        elif fault == "observer-count-mismatch":
            state["snapshot_bytes"] -= 1
        elif fault == "observer-open-stream":
            state["eof"] = False
        else:
            state["draining"] = True
        path.write_bytes(json.dumps(observer).encode())


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing-frame",
        "same-prefix",
        "missing-cold",
        "discovery-only",
        "observer-copy",
        "observer-missing-count",
        "observer-count-mismatch",
        "observer-open-stream",
        "observer-still-draining",
        "callback",
        "warm",
        "gpu",
        "process-open",
        "neutral",
        "overlay",
        "health",
        "forced",
        "summary",
        "same-process",
        "schema",
    ],
)
def test_artifact_review_replays_complete_native_proof_before_publication(
    tmp_path: Path,
    fault: str,
) -> None:
    """An accepted title description cannot repair a causal machine failure."""
    raw, stock = published_xenia_files(tmp_path)
    report = json.loads(raw.read_bytes())
    probe_path = raw.parent / (CASE + "-emulator-probe.json")
    probe = json.loads(probe_path.read_bytes())
    apply_session_fault(fault, probe)
    apply_artifact_fault(fault, raw.parent)
    if fault == "overlay":
        report["cases"][0]["isolation"]["effective_mounts"].append(
            {
                "destination": "/opt/gow-full-x86/batocera_gow",
                "kind": "bind",
                "writable": False,
            }
        )
    elif fault == "health":
        report["service_health"]["pulse_socket"] = False
    elif fault == "forced":
        probe["cleanup"]["forced_emulator_teardown"] = True
    elif fault == "schema":
        report["schema"] = 2
    if fault != "summary":
        report["cases"][0]["report"] = sanitize(probe)
    else:
        report["cases"][0]["report"]["backend_identity"]["executable"] = "/wrong"
    probe_path.write_bytes(json.dumps(probe).encode())
    raw.write_bytes(json.dumps(report).encode())
    original = raw.read_bytes()
    if fault == "none":
        reviewed = review_xenia_artifacts(
            report_path=raw,
            stock_manifest=stock,
            reviewer="independent",
            judgments=judgments(),
            project_root=PROJECT_ROOT,
        )
        consumed = consume_native_review(
            report_path=raw,
            reviewed_path=reviewed / "report.json",
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
        )
        assert consumed["acceptance_complete"] is True
        proof = json.loads((reviewed / (CASE + "-qualification.json")).read_bytes())
        assert proof["qualification"]["identity"]["media"] == "1" * 32
        assert proof["qualification"]["identity"]["build_id"] == "f" * 32
        assert proof["qualification"]["identity"]["backend"] == "xenia-canary"
    else:
        with pytest.raises((NativeError, OSError, ValueError, KeyError)):
            review_xenia_artifacts(
                report_path=raw,
                stock_manifest=stock,
                reviewer="independent",
                judgments=judgments(),
                project_root=PROJECT_ROOT,
            )
    assert raw.read_bytes() == original


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "judgment-false",
        "frame-copy",
        "probe-copy",
        "proof-image",
        "proof-build",
        "proof-media",
        "proof-observation",
        "raw-copy",
    ],
)
def test_xenia_review_consumption_rejects_changed_authority(
    tmp_path: Path,
    damage: str,
) -> None:
    """The real consumer recomputes review and exact qualification from raw bytes."""
    raw, stock = published_xenia_files(tmp_path)
    directory = review_xenia_artifacts(
        report_path=raw,
        stock_manifest=stock,
        reviewer="independent",
        judgments=judgments(),
        project_root=PROJECT_ROOT,
    )
    reviewed = directory / "report.json"
    if damage == "judgment-false":
        document = json.loads(reviewed.read_bytes())
        document["visual_acceptance"]["judgments"]["cold"]["controller_response"] = (
            False
        )
        reviewed.write_bytes(json.dumps(document).encode())
    elif damage in ("frame-copy", "probe-copy", "raw-copy"):
        name = {
            "frame-copy": CASE + "-xenia-cold-after-input.png",
            "probe-copy": CASE + "-emulator-probe.json",
            "raw-copy": "original-report.json",
        }[damage]
        path = directory / name
        path.write_bytes(path.read_bytes() + b"\\n")
    elif damage.startswith("proof-"):
        path = directory / (CASE + "-qualification.json")
        proof = json.loads(path.read_bytes())
        if damage == "proof-observation":
            proof["observations"]["cleanup_complete"] = False
        else:
            key = damage.removeprefix("proof-")
            proof["qualification"]["identity"][
                "build_id" if key == "build" else key
            ] = "other"
        path.write_bytes(json.dumps(proof).encode())
    if damage == "none":
        assert (
            consume_native_review(
                report_path=raw,
                reviewed_path=reviewed,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
            )["acceptance_complete"]
            is True
        )
    else:
        with pytest.raises((NativeError, OSError, ValueError, KeyError)):
            consume_native_review(
                report_path=raw,
                reviewed_path=reviewed,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
            )


def test_selected_probe_retains_session_proof_without_arbitrary_environment() -> None:
    """Private receipts survive replay, while unrelated generated variables do not."""
    probe, _ = xenia_probe()
    session = record(sequence(probe["xenia_sessions"])[0])
    consumption = record(session["native_device_consumption"])
    environment = record(consumption["environment"])
    environment["UNRELATED_PRIVATE_VALUE"] = "fixture-private-marker"
    consumption["environment"] = environment
    session["native_device_consumption"] = consumption
    probe["xenia_sessions"] = [session, sequence(probe["xenia_sessions"])[1]]
    retained = selected_probe_evidence(probe)
    restored = record(sequence(retained["xenia_sessions"])[0])
    assert "backend" not in restored
    assert restored["stock_completion"] == session["stock_completion"]
    assert "fixture-private-marker" not in json.dumps(retained)
    assert "/userdata/roms/xbox360/synthetic.iso" not in json.dumps(sanitize(retained))
    assert sanitize(retained) == sanitize(probe)


def failed_selection_probe() -> dict[str, object]:
    """Model the real pre-selection failure, not an initialized guest or session."""
    return {
        "schema": 1,
        "case": CASE,
        "system": "xbox360",
        "backend": "xenia-canary",
        "core": "xenia-canary",
        "assertions": "stock-native-observed-exit-v3",
        "negative_control": "none",
        "image_selection": V44.record(),
        "status": "failed",
        "errors": ["Native emulator observation failed", "MediaError"],
        "native_device_consumption": {"status": "untested"},
        "environment": {"PRIVATE_VALUE": "must-not-be-retained"},
    }


@pytest.mark.parametrize(
    "session_field",
    [{}, {"xenia_sessions": None}, {"xenia_sessions": {}}, {"xenia_sessions": "bad"}],
    ids=["missing", "null", "object", "text"],
)
def test_failed_xenia_preserves_unobserved_session_field(
    session_field: dict[str, object],
) -> None:
    """A producer failure cannot become a serializer failure or invented session."""
    probe = {**failed_selection_probe(), **session_field}
    original = copy.deepcopy(probe)
    retained = selected_probe_evidence(probe)
    assert retained["status"] == "failed"
    assert retained["errors"] == ["Native emulator observation failed", "MediaError"]
    assert ("xenia_sessions" in retained) == ("xenia_sessions" in session_field)
    assert retained.get("xenia_sessions") == session_field.get("xenia_sessions")
    assert "environment" not in retained
    assert "windows_observer" not in retained
    assert "guest_response" not in retained
    assert probe == original


@pytest.mark.parametrize(
    "session_field",
    [
        {},
        {"xenia_sessions": None},
        {"xenia_sessions": {}},
        {"xenia_sessions": "bad"},
        {"xenia_sessions": [None]},
    ],
    ids=["missing", "null", "object", "text", "malformed-row"],
)
def test_passed_xenia_still_rejects_missing_or_malformed_session_proof(
    session_field: dict[str, object],
) -> None:
    """Failed-producer retention never relaxes the successful proof boundary."""
    probe = {**failed_selection_probe(), **session_field, "status": "passed"}
    with pytest.raises(NativeError):
        selected_probe_evidence(probe)


def test_failed_xenia_collection_retains_original_producer_before_refusal(
    tmp_path: Path,
) -> None:
    """Persist the actual failed probe, then refuse completion and qualification."""
    probe = failed_selection_probe()
    probe["unsupported_environment"] = {"ENV_VALUE": "must-not-be-retained"}
    probe["opaque_configuration"] = {"private_setting": "must-not-be-retained"}
    settings = dataclasses.replace(
        config(),
        image_selection=V44,
        build_id="f" * 32,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory={
            path: {"path": path} for path in emulator_case(CASE).inventory_paths(V44)
        },
    )
    staged = {
        "emulator-probe.json": json.dumps(probe).encode(),
        "selected.log": b"Native emulator observation failed\nMediaError\n",
    }

    class FailedProducer(World):
        """Model retained transport bytes only, without a native launch."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Deliver the original failure through the real collection consumer."""
            if value["action"] != "collect":
                return super().request(value, timeout)
            return {
                "files": {
                    name: base64.b64encode(data).decode()
                    for name, data in staged.items()
                    if name in sequence(value["files"])
                }
            }

    artifacts = Artifacts(tmp_path / "failed-collected", "5" * 32)
    clock = FakeClock()
    coordinator = Coordinator(
        config=settings,
        transport=FailedProducer(clock),
        clock=clock,
        artifacts=artifacts,
        run_id="5" * 32,
    )
    try:
        coordinator.active_definition = get_case("xenia/canary")
        case = coordinator.make_case(CASE)
        with pytest.raises(
            NativeError, match="Independent stock gameStop receipt unavailable"
        ):
            coordinator.collect(case, 2)
        captured = json.loads(
            (artifacts.path / (CASE + "-emulator-probe.json")).read_bytes()
        )
        assert captured["status"] == "failed"
        assert captured["errors"] == probe["errors"]
        assert "xenia_sessions" not in captured
        assert "must-not-be-retained" not in json.dumps(captured)
        assert case.report == probe
        with pytest.raises(NativeError, match="Native probe did not pass"):
            coordinator.validate_report(case)
        assert not list(artifacts.path.glob("*-qualification.json"))
    finally:
        artifacts.close()


def test_review_cli_uses_existing_local_publication_protocol(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Review needs no native authority and publishes consumable independent proof."""
    raw, stock = published_xenia_files(tmp_path)
    decisions = tmp_path / "judgments.json"
    decisions.write_bytes(json.dumps(judgments()).encode())
    decisions.chmod(0o600)
    assert (
        main(
            [
                "review",
                "--review-case",
                CASE,
                "--project-root",
                str(PROJECT_ROOT),
                "--review-report",
                str(raw),
                "--stock-manifest",
                str(stock),
                "--reviewer",
                "independent",
                "--judgments",
                str(decisions),
            ]
        )
        == 0
    )
    reviewed = Path(capsys.readouterr().out.strip())
    assert (
        consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
        )["acceptance_complete"]
        is True
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [("identity", "9" * 32), ("system", "psx"), ("schema", 2)],
)
def test_stale_selection_refuses_review_before_publication(
    tmp_path: Path, field: str, value: object
) -> None:
    """Independent judgments cannot authorize media other than the observed disc."""
    raw, stock = published_xenia_files(tmp_path)
    selection_path = raw.parent / (CASE + "-selection.json")
    selected = json.loads(selection_path.read_bytes())
    selected[field] = value
    selection_path.write_bytes(json.dumps(selected).encode())
    before = set(raw.parent.iterdir())
    with pytest.raises(NativeError, match="selection differs"):
        review_xenia_artifacts(
            report_path=raw,
            stock_manifest=stock,
            reviewer="independent",
            judgments=judgments(),
            project_root=PROJECT_ROOT,
        )
    assert set(raw.parent.iterdir()) == before


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "unreviewed",
        "false-review",
        "missing-original",
        "missing-observer",
        "other-image",
        "other-build",
        "other-media",
        "overlay",
    ],
)
def test_historical_xenia_review_requires_consumable_independent_exact_proof(
    tmp_path: Path,
    fault: str,
) -> None:
    """Historical specialized proof remains consumable, not current qualification."""
    raw, stock = published_xenia_files(tmp_path)
    directory = review_xenia_artifacts(
        report_path=raw,
        stock_manifest=stock,
        reviewer="independent",
        judgments=judgments(),
        project_root=PROJECT_ROOT,
    )
    reviewed = directory / "report.json"
    document = json.loads(reviewed.read_bytes())
    if fault == "other-image":
        document["image"] = "sha256:" + "9" * 64
    elif fault == "other-build":
        document["build_id"] = "9" * 32
    if fault == "unreviewed":
        document["cases"][0]["visual_acceptance"] = "unreviewed"
    elif fault == "false-review":
        document["visual_acceptance"]["judgments"]["fresh"]["rendered_content"] = False
    elif fault == "missing-original":
        (directory / "original-report.json").unlink()
    elif fault == "missing-observer":
        (directory / (CASE + "-xenia-cold-windows-observer.json")).unlink()
    elif fault == "overlay":
        document["experimental_overlay"] = True
    reviewed.write_bytes(json.dumps(document).encode())
    if fault == "other-media":
        path = directory / (CASE + "-selection.json")
        selected = json.loads(path.read_bytes())
        selected["identity"] = "9" * 32
        path.write_bytes(json.dumps(selected).encode())
    if fault == "none":
        admitted = consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
        )
        assert admitted["acceptance_complete"] is True
        proof = json.loads((directory / (CASE + "-qualification.json")).read_bytes())
        identity = proof["qualification"]["identity"]
        assert identity["case"] == CASE
        assert identity["media"] == "1" * 32
        assert identity["build_id"] == "f" * 32
        assert identity["image_profile"] == "batocera-v44-v3"
        assert (directory / "original-report.json").read_bytes() == raw.read_bytes()
    else:
        with pytest.raises((NativeError, OSError, ValueError, KeyError)):
            consume_native_review(
                report_path=raw,
                reviewed_path=reviewed,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
            )


def test_historical_xenia_review_cannot_be_promoted_to_current_qualification(
    tmp_path: Path,
) -> None:
    """The schema3/settled-context loader does not adopt an old review fixture."""
    raw, stock = published_xenia_files(tmp_path)
    directory = review_xenia_artifacts(
        report_path=raw,
        stock_manifest=stock,
        reviewer="independent",
        judgments=judgments(),
        project_root=PROJECT_ROOT,
    )
    document = json.loads((directory / "report.json").read_bytes())
    settings = dataclasses.replace(
        config(("xenia/canary",)),
        image=document["image"],
        source=document["source"],
        build_id=document["build_id"],
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=V44,
        ),
        inventory=record(json.loads(stock.read_bytes())["entries"]),
    )
    clock = FakeClock()
    world = World(clock)
    with Artifacts(tmp_path / "next", "3" * 32) as artifacts:
        coordinator = Coordinator(
            config=settings,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id="3" * 32,
        )
        with pytest.raises(
            NativeError, match="Unsupported current integration report contract"
        ):
            coordinator.load_qualification(directory / (CASE + "-qualification.json"))
    assert world.requests == []


def test_xenia_collection_preserves_both_exclusive_boundary_publications(
    tmp_path: Path,
) -> None:
    """Cold-session observations cannot collide with or overwrite fresh evidence."""
    raw, stock = published_xenia_files(tmp_path)
    inventory = record(json.loads(stock.read_bytes())["entries"])
    settings = dataclasses.replace(
        config(),
        image_selection=V44,
        build_id="f" * 32,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory=inventory,
    )
    staged = {
        "xenia-fresh-emulator-before-chord.json": b'{"phase":"fresh"}',
        "xenia-cold-emulator-before-chord.json": b'{"phase":"cold"}',
    }

    class Boundaries(World):
        """Return only requested independently staged fresh/cold boundary bytes."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Model the delivered collection boundary without native side effects."""
            if value["action"] != "collect":
                return super().request(value, timeout)
            return {
                "files": {
                    name: base64.b64encode(data).decode()
                    for name, data in staged.items()
                    if name in sequence(value["files"])
                }
            }

    artifacts = Artifacts(tmp_path / "collected", "4" * 32)
    clock = FakeClock()
    coordinator = Coordinator(
        config=settings,
        transport=Boundaries(clock),
        clock=clock,
        artifacts=artifacts,
        run_id="4" * 32,
    )
    try:
        coordinator.active_definition = get_case("xenia/canary")
        case = coordinator.make_case(CASE)
        coordinator.collect(case, 2)
        for name, data in staged.items():
            path = artifacts.path / (CASE + "-" + name)
            assert json.loads(path.read_bytes()) == json.loads(data)
        assert raw.exists()
    finally:
        artifacts.close()


def test_xenia_review_cli_uses_explicit_project_root_from_another_directory(
    tmp_path: Path,
) -> None:
    """The installed CLI reads its declared catalog, never the caller's cwd."""
    raw, stock = published_xenia_files(tmp_path)
    decisions = tmp_path / "independent-judgments.json"
    decisions.write_bytes(json.dumps(judgments()).encode())
    decisions.chmod(0o600)
    outside = tmp_path / "outside-project"
    outside.mkdir(mode=0o700)
    result = subprocess.run(  # noqa: S603 - current interpreter and literal module; all paths are owned fixtures.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native_integration",
            "review",
            "--review-case",
            CASE,
            "--project-root",
            str(PROJECT_ROOT),
            "--review-report",
            str(raw),
            "--stock-manifest",
            str(stock),
            "--reviewer",
            "independent",
            "--judgments",
            str(decisions),
        ],
        cwd=outside,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    reviewed = Path(result.stdout.strip())
    assert (
        consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
        )["acceptance_complete"]
        is True
    )
    with pytest.raises(NativeError, match="explicit project root"):
        consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
        )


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


def damage_legacy_xenia_argv(
    *, sessions: list[dict[str, object]], selection: ImageSelection, fault: str
) -> None:
    """Retain the argv-padding positive and every malformed argv negative control."""
    record = mutable_receipt
    if fault == "argv-padding":
        for session in sessions:
            process = record(record(session["backend_identity"])["process"])
            process["argv"] = [
                StockContract(selection).wine,
                *sequence(process["argv"]),
                *([""] * 44),
            ]
    elif fault.startswith("argv-"):
        process = record(record(sessions[1]["backend_identity"])["process"])
        argv = [StockContract(selection).wine, *sequence(process["argv"])]
        if fault == "argv-interior-empty":
            process["argv"] = [*argv[:2], "", argv[2], ""]
        elif fault == "argv-nontext":
            process["argv"] = [*argv, None, ""]
        elif fault == "argv-all-empty":
            process["argv"] = ["", "", ""]
        elif fault == "argv-missing":
            process["argv"] = []
        elif fault == "argv-extra-tail":
            process["argv"] = [*argv, "--unexpected", ""]
        elif fault == "argv-control":
            process["argv"] = [*argv[:2], str(argv[2]) + "\n", ""]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "callback",
        "warm",
        "neutral",
        "discovery-only",
        "loader",
        "argv",
        "argv-padding",
        "argv-interior-empty",
        "argv-nontext",
        "argv-all-empty",
        "argv-missing",
        "argv-extra-tail",
        "argv-control",
        "actor-replaced",
        "parent",
        "reader",
    ],
)
def test_selected43_xenia_review_replays_synchronous_fresh_and_cold(
    tmp_path: Path,
    fault: str,
) -> None:
    """Selected43 still needs Linux, Windows and separately reviewed guest facts."""
    record = mutable_receipt
    raw, stock, probe = published_legacy_xenia_files(tmp_path)
    report = record(json.loads(raw.read_bytes()))
    selection = ImageSelection("43.1", "generic", "xwayland-openbox")
    sessions = [record(value) for value in sequence(probe["xenia_sessions"])]
    if fault == "callback":
        record(sessions[1]["stock_completion"])["hook_receipt"] = {"status": "passed"}
    else:
        apply_session_fault(fault, probe)
    if fault in ("loader", "argv", "parent"):
        backend = record(sessions[1]["backend_identity"])
        if fault == "loader":
            backend["wine_loader"] = (
                "/usr/wine/wine-proton/lib/wine/x86_64-unix/wine64-preloader"
            )
        elif fault == "argv":
            record(backend["process"])["argv"] = ["/usr/bin/other"]
        else:
            record(backend["process"])["parent"] = 1
    damage_legacy_xenia_argv(sessions=sessions, selection=selection, fault=fault)
    if fault == "actor-replaced":
        process = record(record(sessions[1]["backend_identity"])["process"])
        process["pid"] = 999
    if fault == "reader":
        forwarding = record(record(sessions[1]["chord"])["ordinary_forwarding"])
        record(forwarding["event_reader"])["node_identity"] = [4, 51, 0]
    row = record(sequence(report["cases"])[0])
    record(row["captures"]).pop(CASE + "-stock-game-stop-receipt.json", None)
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
    original = raw.read_bytes()
    if fault in ("none", "argv-padding"):
        reviewed = (
            review_xenia_artifacts(
                report_path=raw,
                stock_manifest=stock,
                reviewer="legacy-reviewer",
                judgments=judgments(),
                project_root=PROJECT_ROOT,
            )
            / "report.json"
        )
        consumed = consume_native_review(
            raw,
            reviewed,
            stock,
            project_root=PROJECT_ROOT,
        )
        assert consumed["acceptance_complete"] is True
        assert raw.read_bytes() == original
    else:
        with pytest.raises(NativeError):
            review_xenia_artifacts(
                report_path=raw,
                stock_manifest=stock,
                reviewer="legacy-reviewer",
                judgments=judgments(),
                project_root=PROJECT_ROOT,
            )
