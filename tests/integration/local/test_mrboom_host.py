"""Synthetic host evidence exercises fail-closed reducers, not native acceptance."""

import base64
import copy
import dataclasses
import json
import os
from pathlib import Path
from typing import override
from uuid import uuid4

import pytest

from batocera_gow.host.media_qualification import load_cases
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    NativeConfig,
    consume_native_review,
    main,
    review_mrboom_artifacts,
    selected_probe_evidence,
)
from batocera_gow.host.native_matrix import (
    MRBOOM_CAPTURES,
    aggregate_regression,
    case_identity,
    review_mrboom_report,
    validate_mrboom_evidence,
    validate_native_final_route,
)
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.runtime.integration_cases import RECEIVER_CASES, get_case
from batocera_gow.runtime.media_catalog import (
    emulator_case,
    emulator_cases,
    load_catalog,
)
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.mrboom_host_fixtures import (
    STOCK_CONTENT,
    legacy_mrboom_probe,
    mrboom_probe,
    mutable_receipt,
)
from tests.integration.local.test_parent_input_gate import completed_parent_gate

from .test_native_integration import (
    DuckstationWorld,
    FakeClock,
    NativeTransportWorld,
    World,
    XemuWorld,
    config,
    duckstation_config,
    execute,
    fixture_inventory,
    fixture_png,
    xemu_config,
)

V44 = ImageSelection("44", "v3", "stock-labwc")


@pytest.mark.parametrize(
    "failure",
    [
        "skipped-hook",
        "nonexecutable-hook",
        "refused-request",
        "missing-receipt",
        "observer-after-ready",
        "stale-pass",
        "forced-cleanup",
        "late-exit",
        "launcher-pending",
        "window-retained",
        "context-retained",
        "device-replaced",
        "admission-changed",
        "private-content",
        "private-media-identity",
        "self-reviewed",
        "missing-menu",
        "wrong-emulator-pin",
        "wrong-launcher-pin",
        "notification-missing",
        "notification-wrong-node",
        "request-late",
    ],
)
def test_mrboom_later_failures_cannot_reuse_initial_readiness(failure: str) -> None:  # noqa: C901, PLR0912, PLR0915 - independently mutate every required later observation.
    """Every required later observation vetoes an otherwise ready/passing report."""
    probe, receipt = mrboom_probe()
    transition = record(probe["transition"])
    interaction = record(transition["interaction"])
    probe["transition"], transition["interaction"] = transition, interaction
    if failure == "skipped-hook":
        receipt["stock_dispatched"] = False
    elif failure == "nonexecutable-hook":
        receipt["effective_executable"] = False
    elif failure == "refused-request":
        receipt["request_accepted"] = False
    elif failure == "missing-receipt":
        receipt = {}
    elif failure == "observer-after-ready":
        interaction["observer_error"] = "later toplevel query failed"
    elif failure == "stale-pass":
        interaction["passed"] = False
    elif failure == "forced-cleanup":
        transition["forced_teardown"] = True
    elif failure == "late-exit":
        interaction["exit_seconds"] = 10.001
    elif failure == "launcher-pending":
        transition["launcher_code"] = None
    elif failure == "window-retained":
        interaction["window_absent"] = False
    elif failure == "context-retained":
        interaction["default_context_reset"] = False
    elif failure == "device-replaced":
        receipt["device_after"] = {"devt": os.makedev(13, 78)}
    elif failure == "admission-changed":
        receipt["admission_after"] = [{"fd": 18}]
    elif failure == "private-content":
        media = record(probe["media"])
        media["origin"] = "mounted-library"
        probe["media"] = media
    elif failure == "private-media-identity":
        media = record(probe["media"])
        media["identity"] = "mrboom/private-title.libretro"
        probe["media"] = media
    elif failure == "self-reviewed":
        interaction["visual_acceptance"] = "accepted"
    elif failure == "missing-menu":
        interaction["menu_open"] = {"delivered": True, "captures": []}
    elif failure == "wrong-emulator-pin":
        receipt["emulator"] = {"pid": 91, "start": 932}
    elif failure == "wrong-launcher-pin":
        receipt["launcher"] = {"pid": 90, "start": 933}
    elif failure == "notification-missing":
        receipt["notification_observed"] = {}
    elif failure == "notification-wrong-node":
        receipt["notification_observed"] = {
            "action": "change",
            "node": "/dev/input/event78",
            "monotonic_ns": 4123,
        }
    elif failure == "request-late":
        receipt["request_seconds"] = 4.001
    # Receipt equality alone must not turn a bad root outcome into success.
    interaction["hook_receipt"] = copy.deepcopy(receipt)
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
        )


def test_stock_command_context_survives_independent_mrboom_reduction() -> None:
    """Stock defaults mix command strings with final-keyboard key mappings."""
    probe, receipt = mrboom_probe()
    context = [
        "emulationstation",
        {"menu": 57, "bezels": [54, 131], "screenshot": "batocera-screenshot"},
    ]
    receipt["baseline_context"] = context
    receipt["reset_context"] = copy.deepcopy(context)
    interaction = record(record(probe["transition"])["interaction"])
    interaction["hook_receipt"] = copy.deepcopy(receipt)
    transition = record(probe["transition"])
    transition["interaction"] = interaction
    probe["transition"] = transition
    assert (
        len(
            validate_mrboom_evidence(
                probe=probe,
                receipt=receipt,
                stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
                geometry=(1, 1),
            )
        )
        == 4
    )


def test_identical_rasters_are_not_human_menu_acceptance() -> None:
    """Machine transitions never supply independent human content judgments."""
    probe, receipt = mrboom_probe()
    captures = validate_mrboom_evidence(
        probe,
        receipt,
        stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
        geometry=(1, 1),
    )
    assert len(captures) == 4
    assert [item["path"] for item in captures] == list(MRBOOM_CAPTURES)
    assert (
        record(record(probe["transition"])["interaction"])["visual_acceptance"]
        == "unreviewed"
    )
    validate_native_final_route(record(probe["native_device_consumption"]))


@pytest.mark.parametrize("damage", ["wrong-device", "foreign-fd", "empty", "duplicate"])
def test_wayland_keyboard_requires_real_same_final_labwc_admission(damage: str) -> None:
    """A pad open or a claimed route cannot replace final keyboard FD evidence."""
    probe, _ = mrboom_probe()
    consumption = record(probe["native_device_consumption"])
    route = record(consumption["final_route"])
    consumption["final_route"] = route
    if damage == "wrong-device":
        consumption["final_device"] = [13, 78]
    elif damage == "foreign-fd":
        route["admission"] = [{"fd": 17, "node_identity": [4, 51, os.makedev(13, 78)]}]
    elif damage == "empty":
        route["admission"] = []
    else:
        route["admission"] = sequence(route["admission"]) * 2
    with pytest.raises(NativeError):
        validate_native_final_route(consumption)


@pytest.mark.parametrize(
    ("selection", "catalog"),
    [
        (
            ImageSelection("43.1", "generic", "xwayland-openbox"),
            Path("tests/assets/media/stock-es_systems-v43.1.cfg"),
        ),
        (V44, Path("tests/assets/media/stock-es_systems-v44.cfg")),
    ],
)
def test_selected_matrix_requires_shipped_mrboom(
    selection: ImageSelection, catalog: Path
) -> None:
    """Neither release can replace a missing shipped row with other emulator exits."""
    declarations = load_cases(catalog_path=catalog, selection=selection)
    assert next(
        case for case in declarations if case.identifier == "mrboom-mrboom"
    ).required
    rows: list[dict[str, object]] = [
        {"name": name, "status": "passed"}
        for name in (
            "frontend",
            "receivers",
            *(case.identifier for case in emulator_cases(selection)),
        )
    ]
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    pending = aggregate_regression(
        rows,
        receivers,
        evidence_complete=True,
        cleanup_complete=True,
        selection=selection,
    )
    assert pending["status"] == "failed"
    assert pending["full_regression_gate"] is False
    assert pending["acceptance_complete"] is False
    for disposition in ("skipped-no-media", "not-run", "failed", "blocked"):
        altered = copy.deepcopy(rows)
        next(row for row in altered if row["name"] == "mrboom-mrboom").update(
            status=disposition, reason="Skipped: no compatible mounted media"
        )
        reduced = aggregate_regression(
            altered,
            receivers,
            evidence_complete=True,
            cleanup_complete=True,
            selection=selection,
        )
        assert reduced["full_regression_gate"] is False
        assert reduced["status"] == "failed"
        mrboom = next(
            record(row)
            for row in sequence(reduced["regression_matrix"])
            if record(row)["system"] == "mrboom"
        )
        assert mrboom["status"] == disposition
        assert "mrboom-mrboom" not in sequence(reduced["emulator_exit_cases"])
        assert len(sequence(reduced["emulator_exit_cases"])) == 8


@pytest.mark.parametrize("display", ["wayland", "x11"])
def test_mrboom_plan_and_runner_do_not_require_or_mount_private_media(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    display: str,
) -> None:
    """Maintained selection works with no external library, not a one-off runner."""
    assert (
        main(
            [
                "list",
                "mrboom/" + display,
                "--image-profile",
                "batocera-v44-v3",
            ]
        )
        == 0
    )
    planned = record(json.loads(capsys.readouterr().out))
    assert [record(row)["id"] for row in sequence(planned["cases"])] == [
        "mrboom/" + display
    ]
    assert planned["native_effects"] is False
    assert record(sequence(planned["cases"])[0])["display"] == display
    declaration = emulator_case("mrboom-mrboom")
    native_config = dataclasses.replace(
        config(),
        roots=None,
        selectors=("mrboom/" + display,),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory={path: {"path": path} for path in declaration.inventory_paths(V44)},
        mrboom_display=display,
    )
    artifacts = Artifacts(tmp_path / "artifacts", "1" * 32)
    try:
        clock = FakeClock()
        coordinator = Coordinator(
            config=native_config,
            transport=World(clock),
            clock=clock,
            artifacts=artifacts,
            run_id="1" * 32,
        )
        coordinator.active_definition = get_case("mrboom/" + display)
        case = coordinator.make_case("mrboom-mrboom")
        runner = record(case.payload["runner"])
        assert runner["mounts"] == []
        assert coordinator.base("inspect", case)["content_roots"] is None
        assert "GOW_EMULATOR_CASE=mrboom-mrboom" in sequence(runner["env"])
        assert "GOW_MRBOOM_DISPLAY=" + display in sequence(runner["env"])
    finally:
        artifacts.close()


@pytest.mark.parametrize("display", ["wayland", "x11"])
def test_shipped_only_run_reaches_protected_preflight_without_private_roots(
    tmp_path: Path,
    display: str,
) -> None:
    """A refused native preflight remains observable without requiring a library."""

    class RefusedPreflight(World):
        def __init__(self, clock: FakeClock) -> None:
            super().__init__(clock)
            self.protected: object = None

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "preflight":
                self.protected = value["protected"]
                msg = "Deliberate preflight refusal"
                raise NativeError(msg)
            return super().request(value, timeout)

    declaration = emulator_case("mrboom-mrboom")
    settings = dataclasses.replace(
        config(),
        roots=None,
        selectors=("mrboom/" + display,),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory={path: {"path": path} for path in declaration.inventory_paths(V44)},
        mrboom_display=display,
    )
    artifacts = Artifacts(tmp_path / "artifacts", "3" * 32)
    try:
        clock = FakeClock()
        world = RefusedPreflight(clock)
        coordinator = Coordinator(settings, world, clock, artifacts, "3" * 32)
        report = coordinator.run()
        assert world.protected == [str(Path(settings.host_root) / "profile-data")]
        assert report["status"] == "failed"
        assert report["errors"] == []
        rows = sequence(report["cases"])
        assert len(rows) == len(coordinator.cases) == 1
        failure = record(record(rows[0])["original_failure"])
        assert failure["class"] == "NativeError"
        assert failure["message"] == "Deliberate preflight refusal"
        assert record(record(rows[0])["cleanup"]) == {
            "status": "passed",
            "allocation": "not-started",
        }
    finally:
        artifacts.close()


def test_review_requires_all_four_independent_judgments_and_present_files() -> None:
    """A machine pass, one menu image or a missing capture cannot award review."""
    captures = {
        "mrboom-mrboom-" + name: "mrboom-mrboom-" + name for name in MRBOOM_CAPTURES
    }
    report: dict[str, object] = {
        "status": "passed",
        **V44.record(),
        "evidence_complete": True,
        "cleanup_complete": True,
        "cases": [
            {
                "name": "mrboom-mrboom",
                "status": "passed",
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
    with pytest.raises(NativeError):
        review_mrboom_report(
            report,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES[:2],
            artifacts=captures,
        )
    changed = dict(captures)
    del changed["mrboom-mrboom-mrboom-menu-open-1.png"]
    with pytest.raises(NativeError):
        review_mrboom_report(
            report, reviewer="operator", accepted=MRBOOM_CAPTURES, artifacts=changed
        )
    reviewed = review_mrboom_report(
        report, reviewer="operator", accepted=MRBOOM_CAPTURES, artifacts=captures
    )
    assert reviewed["acceptance_complete"] is True
    assert record(reviewed["visual_acceptance"])["reviewer"] == "operator"
    assert "visual_acceptance" not in report


def published_mrboom_files(
    tmp_path: Path, *, image: str = "sha256:" + "d" * 64
) -> tuple[Path, Path, Path, bytes]:
    """Publish historical schema1 review component inputs, not native acceptance."""
    root = tmp_path / "native"
    root.mkdir(mode=0o700)
    probe, receipt = mrboom_probe()
    blobs = {
        "mrboom-mrboom-emulator-probe.json": json.dumps(
            selected_probe_evidence(probe)
        ).encode(),
        "mrboom-mrboom-stock-game-stop-receipt.json": json.dumps(receipt).encode(),
        **{"mrboom-mrboom-" + name: fixture_png() for name in MRBOOM_CAPTURES},
    }
    for name, data in blobs.items():
        path = root / name
        path.write_bytes(data)
        path.chmod(0o600)
    stock = tmp_path / "stock.json"
    stock.write_text(
        json.dumps({"entries": {STOCK_CONTENT: {"path": STOCK_CONTENT}}}),
        encoding="utf-8",
    )
    report: dict[str, object] = {
        "schema": 1,
        "status": "passed",
        "evidence_complete": True,
        "cleanup_complete": True,
        "selectors": ["mrboom/wayland"],
        "image": image,
        "source": "e" * 40,
        "build_id": "f" * 32,
        "stock_inventory": {STOCK_CONTENT: {"path": STOCK_CONTENT}},
        **V44.record(),
        "requested_mode": {"width": 1, "height": 1, "refresh": 60},
        "mrboom_display": "wayland",
        "cases": [
            {
                "name": "mrboom-mrboom",
                "status": "passed",
                "report": probe,
                "captures": {name: name for name in blobs},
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
    original = json.dumps(report).encode()
    report_path = root / "report.json"
    report_path.write_bytes(original)
    report_path.chmod(0o600)
    reviewed_path = review_mrboom_artifacts(
        report_path, stock, reviewer="operator", accepted=MRBOOM_CAPTURES
    )
    return report_path, stock, reviewed_path / "report.json", original


@pytest.fixture
def reviewed_mrboom_files(tmp_path: Path) -> tuple[Path, Path, Path, bytes]:
    """Borrow one retained review transaction for behavioral consumer tests."""
    return published_mrboom_files(tmp_path)


def test_review_publishes_separate_bound_proof_and_preserves_original(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
) -> None:
    """Real private-file review never overwrites history or blesses changed bytes."""
    report_path, stock, reviewed_report, original = reviewed_mrboom_files
    root = report_path.parent
    reviewed_path = reviewed_report.parent
    assert report_path.read_bytes() == original
    reviewed_bytes = (reviewed_path / "report.json").read_bytes()
    reviewed = record(json.loads(reviewed_bytes))
    assert reviewed["original_report_path"] == "original-report.json"
    proof = record(
        json.loads((reviewed_path / "mrboom-mrboom-qualification.json").read_bytes())
    )
    assert proof["report"] == "report.json"
    assert record(proof["qualification"])["status"] == "qualified"
    assert (reviewed_path / "original-report.json").read_bytes() == original
    (root / "mrboom-mrboom-mrboom-title.png").unlink()
    with pytest.raises(NativeError):
        review_mrboom_artifacts(
            report_path, stock, reviewer="operator", accepted=MRBOOM_CAPTURES
        )


@pytest.mark.parametrize(
    "damage",
    ["unsafe-reference", "stock-inventory", "missing-geometry", "observer-capture"],
)
@pytest.mark.parametrize("caller", ["api", "cli"])
def test_review_refuses_changed_independent_authorities(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    capsys: pytest.CaptureFixture[str],
    damage: str,
    caller: str,
) -> None:
    """Human acceptance cannot replace exact inventory, geometry or observer proof."""
    raw, stock, _, _ = reviewed_mrboom_files
    report = json.loads(raw.read_bytes())
    row = report["cases"][0]
    if damage == "unsafe-reference":
        row["captures"]["../foreign.png"] = "a" * 64
    elif damage == "stock-inventory":
        inventory = json.loads(stock.read_bytes())
        del inventory["entries"][STOCK_CONTENT]
        stock.write_text(json.dumps(inventory), encoding="utf-8")
    elif damage == "missing-geometry":
        del report["requested_mode"]["width"]
    else:
        name = "mrboom-mrboom-emulator-probe.json"
        probe_path = raw.parent / name
        probe = json.loads(probe_path.read_bytes())
        probe["transition"]["captures"][0]["path"] = "missing-capture.png"
        probe_path.write_text(json.dumps(probe), encoding="utf-8")
        row["captures"][name] = name
    raw.write_text(json.dumps(report), encoding="utf-8")
    before = {
        path: path.read_bytes() for path in raw.parent.iterdir() if path.is_file()
    }
    directories = set(raw.parent.iterdir())
    if caller == "api":
        with pytest.raises(NativeError):
            review_mrboom_artifacts(
                raw, stock, reviewer="operator", accepted=MRBOOM_CAPTURES
            )
    else:
        arguments = [
            "review",
            "--review-case",
            "mrboom-mrboom",
            "--review-report",
            str(raw),
            "--stock-manifest",
            str(stock),
            "--reviewer",
            "operator",
        ]
        for name in MRBOOM_CAPTURES:
            arguments.extend(["--accept-capture", name])
        assert main(arguments) == 2
        assert capsys.readouterr().out == ""
    assert set(raw.parent.iterdir()) == directories
    assert {path: path.read_bytes() for path in before} == before


def mutate_review_proof(path: Path, damage: str) -> None:
    """Change one external proof authority without changing its enclosing review."""
    proof = json.loads(path.read_bytes())
    if damage == "proof-schema":
        proof["schema"] = 2
    elif damage == "proof-report":
        proof["report"] = "original-report.json"
    elif damage == "proof-profile":
        proof["qualification"]["identity"]["profile"] = "different-profile"
    elif damage == "proof-qualifier":
        proof["qualification"]["status"] = "unqualified"
    elif damage == "proof-runtime":
        proof["qualification"]["identity"]["build_id"] = "0" * 32
    elif damage == "proof-identity":
        proof["qualification"]["identity"]["image"] = "sha256:" + "0" * 64
    else:
        proof["observations"]["native_device_consumed"] = False
    path.write_text(json.dumps(proof), encoding="utf-8")


@pytest.mark.parametrize(
    "damage",
    [
        "original-copy",
        "capture-copy",
        "review-status",
        "reviewer",
        "judgment",
        "proof-schema",
        "proof-report",
        "proof-profile",
        "proof-qualifier",
        "proof-runtime",
        "proof-identity",
        "proof-observations",
    ],
)
def test_review_consumer_rejects_changed_retained_authority(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    damage: str,
) -> None:
    """Derived review must match raw bytes and independently recomputed proof."""
    raw, stock, reviewed, original = reviewed_mrboom_files
    assert consume_native_review(raw, reviewed, stock)["acceptance_complete"] is True
    proof_path = reviewed.parent / "mrboom-mrboom-qualification.json"
    if damage in ("original-copy", "capture-copy"):
        name = (
            "original-report.json"
            if damage == "original-copy"
            else "mrboom-mrboom-mrboom-title.png"
        )
        path = reviewed.parent / name
        path.write_bytes(path.read_bytes() + b"\n")
    elif damage in ("review-status", "reviewer", "judgment"):
        report = json.loads(reviewed.read_bytes())
        visual = report["visual_acceptance"]
        if damage == "review-status":
            visual["status"] = "unreviewed"
        elif damage == "reviewer":
            visual["reviewer"] = " "
        else:
            visual["judgments"]["mrboom-title.png"] = "unreviewed"
        reviewed.write_text(json.dumps(report), encoding="utf-8")
    else:
        mutate_review_proof(proof_path, damage)
    retained = {
        path: path.read_bytes() for path in reviewed.parent.iterdir() if path.is_file()
    }
    with pytest.raises(NativeError):
        consume_native_review(raw, reviewed, stock)
    assert raw.read_bytes() == original
    assert {path: path.read_bytes() for path in retained} == retained


@pytest.mark.parametrize(
    "failure",
    [
        "old-mode",
        "wrong-geometry",
        "missing-config",
        "disagrees",
        "problems",
        "config-refresh",
        "wrong-display",
    ],
)
def test_mrboom_requires_fresh_producer_and_actual_selected_timing(
    failure: str,
) -> None:
    """Readiness or requested environment cannot stand in for actual output timing."""
    probe, receipt = mrboom_probe()
    timing = record(probe["session_timing"])
    producer = record(timing["producer"])
    inspection = record(timing["inspection"])
    probe["session_timing"], timing["producer"], timing["inspection"] = (
        timing,
        producer,
        inspection,
    )
    if failure == "old-mode":
        producer["refresh"] = 50
    elif failure == "wrong-geometry":
        producer["width"] = 1280
    elif failure == "missing-config":
        inspection["generated_config_selected"] = False
    elif failure == "disagrees":
        inspection["agrees"] = False
    elif failure == "problems":
        inspection["problems"] = ["later appendconfig could not be read"]
    elif failure == "config-refresh":
        inspection["configured_refresh"] = "59.94"
    else:
        consumption = record(probe["native_device_consumption"])
        consumption["display_protocol"] = "x11"
        probe["native_device_consumption"] = consumption
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
            refresh=60,
            display="wayland",
        )


@pytest.mark.parametrize(
    "damage", ["none", "private-path", "duplicate", "different-schema"]
)
def test_collected_mrboom_timing_survives_private_reduction(
    tmp_path: Path, damage: str
) -> None:
    """Only the selected disposable timing stack reaches the saved reducer."""
    probe, receipt = mrboom_probe()
    path = "/userdata/system/configs/retroarch/retroarchcustom.cfg"
    private = "/userdata/system/configs/retroarch/operator-private.cfg"
    inspection = mutable_receipt(mutable_receipt(probe["session_timing"])["inspection"])
    inspection["config_files"] = (
        [path, private]
        if damage == "private-path"
        else [path, path]
        if damage == "duplicate"
        else [path]
    )
    if damage == "different-schema":
        probe["system"] = "nes"
    probe["backend_identity"] = {
        "core": "mrboom",
        "config_files": [path],
        "config_paths": [private],
        "environment": {"FIXTURE": "not retained"},
    }
    inspection["config_payload"] = {"fixture": "not retained"}

    class TimingWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            assert "emulator-probe.json" in sequence(request["files"])
            return {
                "files": {
                    "emulator-probe.json": base64.b64encode(
                        json.dumps(probe).encode()
                    ).decode(),
                },
                "stock_game_stop_receipt": receipt,
            }

    clock = FakeClock()
    run_id = "2" * 32
    artifacts = Artifacts(tmp_path / "evidence", run_id)
    try:
        coordinator = Coordinator(
            config=dataclasses.replace(
                config(),
                selectors=("mrboom/wayland",),
                image_selection=V44,
                catalog=load_catalog(
                    Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
                ),
            ),
            transport=TimingWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id=run_id,
        )
        case = NativeCase(
            name="mrboom-mrboom",
            case_id=run_id + "-mrboom-mrboom",
            token=uuid4().hex,
            payload={},
            runner={},
            canonical_id="mrboom/wayland",
        )
        assert not coordinator.collect(case, 10)
        retained_path = artifacts.path / "mrboom-mrboom-emulator-probe.json"
        retained_bytes = retained_path.read_bytes()
        assert private.encode() not in retained_bytes
        assert b"not retained" not in retained_bytes
        retained = record(json.loads(retained_bytes))
        assert retained["backend_identity"] == {"core": "mrboom"}
        timing = record(record(retained["session_timing"])["inspection"])
        if damage == "none":
            assert timing["config_files"] == [path]
            assert (
                len(
                    validate_mrboom_evidence(
                        probe=retained,
                        receipt=receipt,
                        stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
                        geometry=(1, 1),
                        refresh=60,
                        display="wayland",
                    )
                )
                == 4
            )
        else:
            assert "config_files" not in timing
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "failure", ["none", "missing-log", "missing-refusal", "malformed-receipt"]
)
def test_collection_preserves_required_pre_chord_refusal_evidence(
    tmp_path: Path, failure: str
) -> None:
    """Not owing a gameStop receipt does not waive the declared refusal proof."""
    case_id = "duckstation/opengl/refusal/pre-chord-death"
    fault = {"control": "pre-chord-death", "boundary": "before-chord", "applied": True}
    condition = "Pinned emulator changed or died before chord"
    probe: dict[str, object] = {
        "case": "psx-duckstation",
        "backend": "duckstation",
        "status": "failed",
        "negative_control": "pre-chord-death",
        "intentional_fault": fault,
        "original_failure": {"class": "TransitionError", "message": condition},
        "cleanup": {"status": "passed"},
        "stock_integrity": {"unchanged": True},
    }
    if failure != "missing-refusal":
        probe["expected_refusal"] = {
            "control": "pre-chord-death",
            "boundary": "before-chord",
            "status": "observed",
            "condition": condition,
        }
    encoded_probe = base64.b64encode(json.dumps(probe).encode()).decode()
    files = {"emulator-probe.json": encoded_probe}
    if failure != "missing-log":
        files["selected.log"] = base64.b64encode(b"Original launcher output\n").decode()
    response: dict[str, object] = {"files": files}
    if failure == "malformed-receipt":
        response["stock_game_stop_receipt_failure"] = {
            "operation": "read-stock-game-stop-receipt",
            "class": "JSONDecodeError",
            "message": "Malformed independent root receipt",
            "errno": None,
        }

    class RefusalWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            assert request["canonical_id"] == case_id
            return response

    clock = FakeClock()
    run_id = "2" * 32
    artifacts = Artifacts(tmp_path / "evidence", run_id)
    try:
        coordinator = Coordinator(
            config=dataclasses.replace(
                config(),
                selectors=(case_id,),
                image_selection=V44,
                catalog=load_catalog(
                    Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
                ),
                negative_control="pre-chord-death",
            ),
            transport=RefusalWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id=run_id,
        )
        case = NativeCase(
            name="psx-duckstation",
            case_id=run_id + "-psx-duckstation",
            token=uuid4().hex,
            payload={},
            runner={},
            canonical_id=case_id,
        )
        if failure == "malformed-receipt":
            with pytest.raises(NativeError, match="Independent stock gameStop receipt"):
                coordinator.collect(case, 10)
            receipt_failure = response["stock_game_stop_receipt_failure"]
            assert case.diagnostic_failures == [receipt_failure]
        else:
            assert not coordinator.collect(case, 10)
        assert case.stock_game_stop_receipt is None
        assert (artifacts.path / "psx-duckstation-emulator-probe.json").is_file()
        if failure == "none":
            coordinator.validate_report(case)
        elif failure in ("missing-log", "missing-refusal"):
            with pytest.raises(NativeError, match="refusal boundary"):
                coordinator.validate_report(case)
    finally:
        artifacts.close()


def observe_x11_backend(probe: dict[str, object]) -> None:
    """Supply independently modeled original window/listener observations."""
    consumption = record(probe["native_device_consumption"])
    consumption["display_protocol"] = "x11"
    transition = record(probe["transition"])
    probe["native_device_consumption"] = consumption
    transition["stock_launch_display"] = {
        "rendered_content": True,
        "live": True,
        "protocol": "x11",
        "observed_gl_context": "gl_sdl",
        "width": 1,
        "height": 1,
        "title": "RetroArch",
        "window": {
            "pid": 91,
            "start": 931,
            "window": 4194314,
            "active": True,
            "listener": {
                "pid": 33,
                "start": 900,
                "executable": "/usr/bin/labwc",
                "authentication": "SO_PEERCRED-owned-compositor-listener",
            },
        },
    }
    probe["transition"] = transition


def test_actual_stock_x11_route_has_separate_reusable_identity() -> None:
    """A stock Xwayland observation cannot qualify native Wayland, or vice versa."""
    probe, receipt = mrboom_probe()
    wayland = case_identity(
        name="mrboom-mrboom",
        probe=probe,
        image="sha256:" + "d" * 64,
        selection=V44,
        build_id="f" * 32,
    )
    observe_x11_backend(probe)
    assert (
        len(
            validate_mrboom_evidence(
                probe,
                receipt,
                stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
                geometry=(1, 1),
                display="x11",
            )
        )
        == 4
    )
    x11 = case_identity(
        name="mrboom-mrboom",
        probe=probe,
        image="sha256:" + "d" * 64,
        selection=V44,
        build_id="f" * 32,
    )
    assert x11.variant != wayland.variant


@pytest.mark.parametrize("observer_failure", [False, True])
def test_collection_cannot_reuse_a_stale_independent_hook_pass(
    tmp_path: Path,
    *,
    observer_failure: bool,
) -> None:
    """A final report needs a fresh independent root read even after an earlier pass."""

    class ReceiptReadWorld(World):
        @override
        def request(
            self,
            value: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            assert value["action"] == "collect"
            assert timeout > 0
            return {
                "files": {
                    "emulator-probe.json": base64.b64encode(
                        b'{"status":"passed"}'
                    ).decode(),
                },
                "stock_game_stop_receipt_failure": observer_failure,
            }

    declaration = emulator_case("mrboom-mrboom")
    native_config = dataclasses.replace(
        config(),
        roots=None,
        selectors=("mrboom/wayland",),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=V44,
        ),
        inventory={path: {"path": path} for path in declaration.inventory_paths(V44)},
    )
    artifacts = Artifacts(tmp_path / "evidence", "2" * 32)
    try:
        clock = FakeClock()
        coordinator = Coordinator(
            config=native_config,
            transport=ReceiptReadWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id="2" * 32,
        )
        coordinator.active_definition = get_case("mrboom/wayland")
        case = coordinator.make_case("mrboom-mrboom")
        _, case.stock_game_stop_receipt = mrboom_probe()
        with pytest.raises(
            NativeError, match="Independent stock gameStop receipt unavailable"
        ):
            coordinator.collect(case, deadline=clock.now() + 10)
        assert (artifacts.path / "mrboom-mrboom-emulator-probe.json").is_file()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "shortcut-api",
        "duplicate",
        "not-neutral",
        "different-device",
        "missing-modifier",
    ],
)
def test_ordinary_forwarding_cannot_be_replaced_by_shortcut_api_claims(
    failure: str,
) -> None:
    """Observed pad-produced final edges, not key-command submission, gate the case."""
    probe, receipt = mrboom_probe()
    menus = [record(value) for value in sequence(probe["menu_chords"])]
    probe["menu_chords"] = menus
    if failure == "missing":
        probe["menu_chords"] = menus[:1]
    elif failure == "shortcut-api":
        menus[0]["shortcut_api_used"] = True
    elif failure == "duplicate":
        menus[0]["events"] = [
            [1, 42, 1],
            [1, 59, 1],
            [1, 59, 1],
            [1, 42, 0],
            [1, 59, 0],
        ]
    elif failure == "not-neutral":
        menus[0]["neutral"] = False
    elif failure == "missing-modifier":
        menus[0]["expected_keys"] = [59]
        menus[0]["events"] = [[1, 59, 1], [1, 59, 0]]
        menus[0]["context"] = ["retroarch", {"menu": [59], "exit": [42, 1]}]
    else:
        menus[0]["device"] = {"devt": os.makedev(13, 78)}
    with pytest.raises(NativeError, match="ordinary"):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
        )


def test_default_context_name_with_changed_numeric_map_cannot_pass() -> None:
    """A name-only reset cannot conceal changed stock action codes."""
    probe, receipt = mrboom_probe()
    receipt["reset_context"] = [
        "emulationstation",
        {"menu": [42, 60], "exit": [56, 62]},
    ]
    transition = record(probe["transition"])
    interaction = record(transition["interaction"])
    interaction["hook_receipt"] = copy.deepcopy(receipt)
    transition["interaction"] = interaction
    probe["transition"] = transition
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
        )


def test_failed_mrboom_without_hook_or_forwarding_receipts_is_still_retained() -> None:
    """Failed post-ready observations stay visible without manufacturing proof."""
    failed: dict[str, object] = {
        "system": "mrboom",
        "backend": "libretro",
        "status": "failed",
        "environment": {"PRIVATE_VALUE": "not-retained"},
        "transition": {"interaction": {"observer_error": "toplevel observer lost"}},
    }
    retained = selected_probe_evidence(failed)
    assert retained["status"] == "failed"
    assert "environment" not in retained
    interaction = record(record(retained["transition"])["interaction"])
    assert interaction["observer_error"] == "toplevel observer lost"
    assert "hook_receipt" not in interaction
    assert "menu_chords" not in retained


@pytest.mark.parametrize(
    "damage",
    [
        "missing-surface",
        "sdl-only",
        "missing-window",
        "wrong-process",
        "missing-listener",
        "empty-title",
        "invalid-window",
    ],
)
def test_requested_backend_or_gl_driver_cannot_replace_actual_window_evidence(
    damage: str,
) -> None:
    """An otherwise passed interaction still needs its observed consumer backend."""
    probe, receipt = mrboom_probe()
    selected = "wayland"
    if damage not in ("missing-surface", "sdl-only"):
        observe_x11_backend(probe)
        selected = "x11"
    transition = record(probe["transition"])
    display = record(transition["stock_launch_display"])
    if damage == "missing-surface":
        display.pop("active_toplevel")
    elif damage == "sdl-only":
        display["observed_gl_context"] = "gl_sdl"
    elif damage == "missing-window":
        display.pop("window")
    elif damage == "wrong-process":
        window = record(display["window"])
        window["pid"] = 99
        display["window"] = window
    elif damage == "empty-title":
        display["title"] = ""
    elif damage == "invalid-window":
        window = record(display["window"])
        window["window"] = 0
        display["window"] = window
    else:
        window = record(display["window"])
        window.pop("listener")
        display["window"] = window
    transition["stock_launch_display"] = display
    probe["transition"] = transition
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
            display=selected,
        )


def test_full_request_pending_review_can_only_change_visual_acceptance(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    tmp_path: Path,
) -> None:
    """Specialized component review cannot promote missing current native proof."""
    raw_path, _, _, _ = reviewed_mrboom_files
    report = record(json.loads(raw_path.read_bytes()))
    mrboom = record(sequence(report["cases"])[0])
    rows: list[dict[str, object]] = [
        {
            "name": name,
            "status": "passed",
            **(
                {"visual_acceptance": "accepted"}
                if name in ("xbox360-xenia-canary", "xbox-xemu")
                else {}
            ),
        }
        for name in (
            "frontend",
            "receivers",
            *(
                case.identifier
                for case in emulator_cases(V44)
                if case.identifier != "mrboom-mrboom"
            ),
        )
    ]
    rows.append(mrboom)
    settings = dataclasses.replace(
        config(),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=V44,
        ),
        requested_mode=dataclasses.replace(
            config().requested_mode,
            width=1,
            height=1,
            refresh=120,
        ),
    )
    _, transport_report = execute(
        tmp_path,
        NativeTransportWorld("none"),
        native_config=settings,
    )
    assert transport_report["status"] == "failed"
    assert transport_report["acceptance_complete"] is False
    assert transport_report["full_regression_gate"] is False
    rows[:2] = [record(value) for value in sequence(transport_report["cases"])]
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    parent, _ = completed_parent_gate(
        tmp_path / "parent-suite",
        image=str(report["image"]),
        build_id=str(report["build_id"]),
    )
    report.update(
        selectors=["all"],
        cases=rows,
        receiver_checks=receivers,
        parent_input=parent,
        **aggregate_regression(
            cases=rows,
            receivers=receivers,
            evidence_complete=True,
            cleanup_complete=True,
            selection=V44,
            parent_input=parent,
            image=str(report["image"]),
            build_id=str(report["build_id"]),
        ),
    )
    assert report["status"] == "failed"
    captures = {name: str(path) for name, path in record(mrboom["captures"]).items()}
    with pytest.raises(NativeError):
        review_mrboom_report(
            report=report,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES,
            artifacts=captures,
        )
    assert report["status"] == "failed"
    rows[0]["status"] = "failed"
    with pytest.raises(NativeError):
        review_mrboom_report(
            report=report,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES,
            artifacts=captures,
        )


def test_review_cli_publishes_consumable_proof_without_native_authorization(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The local command publishes a distinct review that the real consumer accepts."""
    raw, stock, previous, original = reviewed_mrboom_files
    arguments = [
        "review",
        "--review-case",
        "mrboom-mrboom",
        "--review-report",
        str(raw),
        "--stock-manifest",
        str(stock),
        "--reviewer",
        "cli-operator",
    ]
    for name in MRBOOM_CAPTURES:
        arguments.extend(["--accept-capture", name])
    assert main(arguments) == 0
    published = Path(capsys.readouterr().out.strip())
    assert published != previous
    assert raw.read_bytes() == original
    consumed = consume_native_review(raw, published, stock)
    assert consumed["acceptance_complete"] is True
    assert record(consumed["visual_acceptance"])["reviewer"] == "cli-operator"


def test_review_cli_requires_original_stock_and_reviewer_before_io() -> None:
    """A bare review request cannot invent evidence or start native effects."""
    with pytest.raises(SystemExit) as error:
        main(["review"])
    assert error.value.code == 2


@pytest.mark.parametrize("fault", ["none", "receipt-argv", "missing-receipt", "window"])
def test_duckstation_completion_compares_original_independent_receipts(
    tmp_path: Path, fault: str
) -> None:
    """Private actor argv must match before publication sanitizes either receipt."""
    clock = FakeClock()
    world = DuckstationWorld(clock)
    probe = world.passing_report(
        [{"path": "emulator-before-exit.png", "mechanism": "stock grim/wlr-screencopy"}]
    )
    world.configure_duckstation(probe)
    fixture, receipt = mrboom_probe()
    receipt["arguments"] = [
        "gameStop",
        "psx",
        "duckstation",
        "duckstation",
        "/userdata/roms/psx/private-title.cue",
    ]
    transition = record(probe["transition"])
    receipt["emulator"] = dict(record(transition["emulator"]), argv=["duckstation-qt"])
    receipt["launcher"] = {"pid": 30, "start": 3000, "argv": ["batocera-launch"]}
    probe["stock_completion"] = {
        "window_absent": fault != "window",
        "default_context_reset": True,
        "hook_receipt": copy.deepcopy(receipt),
    }
    probe.update(
        case=world.case_name,
        system="psx",
        backend="duckstation",
        core="duckstation",
        image_selection=V44.record(),
    )
    probe["prerequisites"] = {
        "bios": dict(record(record(probe["prerequisites"])["bios"]), fast_boot=True)
    }
    probe["backend_identity"] = dict(
        record(probe["backend_identity"]), package_source=None
    )
    probe["renderer"] = dict(
        record(probe["renderer"]),
        visual_argument=None,
        discovery="not-run",
        qt_platform="wayland",
        qt_platform_plugin="/usr/lib/qt6/plugins/platforms/libqwayland.so",
    )
    transition["stock_launch_display"] = dict(
        record(transition["stock_launch_display"]),
        protocol="wayland",
        active_toplevel_count=1,
    )
    probe["transition"] = transition
    probe["pad_discovery"] = dict(
        record(probe["pad_discovery"]),
        sdl_object={
            "status": "mapped",
            "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.10",
        },
    )
    probe["media"] = dict(record(probe["media"]), catalog_id="44:v3:stock-catalog")
    probe["termination_observation"] = dict(
        record(probe["termination_observation"]),
        launcher_source="/usr/lib/python3.14/site-packages/batocera_launch/launch.py",
    )
    probe["native_device_consumption"] = {
        **record(fixture["native_device_consumption"]),
        **record(probe["native_device_consumption"]),
    }
    probe["chord"] = dict(
        record(probe["chord"]),
        route="session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
        ordinary_forwarding={
            "context": ["duckstation", {"exit": [56, 62]}],
            "expected_keys": [56, 62],
            "events": [[1, key, value] for value in (1, 0) for key in (56, 62)],
            "neutral": True,
            "shortcut_api_used": False,
        },
    )
    selected_case = next(
        item for item in emulator_cases(V44) if item.identifier == world.case_name
    )
    configuration = dataclasses.replace(
        duckstation_config(),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory=fixture_inventory(*selected_case.inventory_paths(V44)),
    )
    identifier = "a3" * 16
    artifacts = Artifacts(tmp_path, identifier)
    try:
        coordinator = Coordinator(
            config=configuration,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id=identifier,
        )
        coordinator.active_definition = get_case("duckstation/opengl")
        case = coordinator.make_case(world.case_name)
        case.report = probe
        case.stock_game_stop_receipt = None if fault == "missing-receipt" else receipt
        if fault == "receipt-argv":
            receipt["emulator"] = dict(
                record(receipt["emulator"]), argv=["foreign-actor"]
            )
        key = case.name + "-selection.json"
        artifacts.put(key, json.dumps({"entry": "psx/private-title.cue"}).encode())
        case.captures[key] = key
        for name in ("selected.log", "emulator-before-exit.png"):
            case.captures[case.name + "-" + name] = case.name + "-" + name
        if fault == "none":
            with pytest.raises(NativeError, match="Required DuckStation provider"):
                coordinator.validate_report(case)
            assert case.behavior_passed is True
        else:
            with pytest.raises(NativeError, match="independent stock completion"):
                coordinator.validate_report(case)
    finally:
        artifacts.close()


def native_xemu_fixture(
    fault: str = "none",
) -> tuple[FakeClock, XemuWorld, dict[str, object], dict[str, object], NativeConfig]:
    """Build independent stock44 native xemu observations for consumer tests."""
    clock = FakeClock()
    world = XemuWorld(clock)
    probe = world.passing_report(
        [{"path": "emulator-before-exit.png", "mechanism": "stock grim/wlr-screencopy"}]
    )
    world.configure_xemu(probe)
    fixture, receipt = mrboom_probe()
    probe.update(
        case="xbox-xemu",
        system="xbox",
        backend="xemu",
        core="xemu",
        image_selection=V44.record(),
    )
    backend = record(probe["backend_identity"])
    backend.update(
        package_source=None,
        reported_version={
            "argument": "-version",
            "exit_code": 0,
            "disposable_config": True,
            "version": "0.8.136",
            # Public immutable upstream revision, not a credential.
            "revision": (
                "fc24584ce88f0915ad7f04775bb7712c2e3f49ee"  # pragma: allowlist secret
            ),
            "date": "Fri Nov 13 09:35:19 AM UTC 2026",
        },
    )
    probe["backend_identity"] = backend
    transition = record(probe["transition"])
    actor = record(transition["emulator"])
    display = record(transition["stock_launch_display"])
    display.pop("non_dialog")
    display.update(
        protocol="wayland",
        app_id="app.xemu.xemu",
        title="xemu | v0.8.136",
        toplevel_count=1,
        active_toplevel_count=1,
        fullscreen_toplevel_count=1,
        unique_active_fullscreen=True,
        actor=actor,
        actor_unchanged=True,
        compositor={"pid": 23, "start": 2300},
        listener_authentication="SO_PEERCRED-owned-compositor-listener",
        pid_window_join="not provided by foreign-toplevel protocol",
        modal_transient_ancestry="not provided by foreign-toplevel protocol",
    )
    damages: dict[str, dict[str, object]] = {
        "ambiguous": {"toplevel_count": 2},
        "inactive": {"active_toplevel_count": 0},
        "wrong-app": {"app_id": "other"},
        "wrong-title": {"title": "Error"},
        "wrong-version": {"title": "xemu | v0.8.134"},
        "not-fullscreen": {"fullscreen_toplevel_count": 0},
        "changed-actor": {"actor": {"pid": 91, "start": 9101}},
        "invented-nonmodal": {"non_dialog": True},
    }
    display.update(damages.get(fault, {}))
    transition["stock_launch_display"] = display
    probe["transition"] = transition
    probe["pad_discovery"] = dict(
        record(probe["pad_discovery"]),
        sdl_object={
            "status": "mapped",
            "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.10",
        },
    )
    probe["media"] = dict(record(probe["media"]), catalog_id="44:v3:stock-catalog")
    termination = record(probe["termination_observation"])
    termination["launcher_source"] = (
        "/usr/lib/python3.14/site-packages/batocera_launch/launch.py"
    )
    probe["termination_observation"] = termination
    consumption = {
        **record(fixture["native_device_consumption"]),
        **record(probe["native_device_consumption"]),
    }
    consumption["sdl_object"] = {
        "status": "mapped",
        "inventory_path": "/usr/lib/libSDL3.so.0.4.14",
    }
    consumption["production_discovery"] = {
        "status": "passed",
        "diagnostic_registration": False,
        "emulator": actor,
    }
    if fault != "missing-fastboot":
        consumption["boot_fixture"] = {
            "setting": "xbox.xemu_bootanim",
            "generated_skip_boot_anim": fault != "false-fastboot",
            "scope": "private disposable userdata only",
        }
    probe["native_device_consumption"] = consumption
    probe["chord"] = dict(
        record(probe["chord"]),
        route="session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
    )
    receipt.update(
        arguments=[
            "gameStop",
            "xbox",
            "xemu",
            "xemu",
            "/userdata/roms/" + world.selection_entry,
        ],
        emulator=dict(
            actor,
            argv=[
                "/usr/bin/xemu",
                "-config_path",
                "/userdata/system/configs/xemu/xemu.toml",
            ],
        ),
        launcher=dict(record(termination["launcher"]), argv=["batocera-launch"]),
    )
    if fault == "invalid-receipt":
        receipt["stock_dispatched"] = False
    probe["stock_completion"] = {
        "window_absent": fault != "surviving-surface",
        "default_context_reset": fault != "missing-reset",
        "hook_receipt": copy.deepcopy(receipt),
        "autonomous_launcher_exit": False,
    }
    selected = emulator_case("xbox-xemu")
    configuration = dataclasses.replace(
        xemu_config(),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory=fixture_inventory(*selected.inventory_paths(V44)),
    )
    return clock, world, probe, receipt, configuration


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "ambiguous",
        "inactive",
        "wrong-app",
        "wrong-title",
        "wrong-version",
        "not-fullscreen",
        "changed-actor",
        "invented-nonmodal",
        "surviving-surface",
        "missing-receipt",
        "invalid-receipt",
        "receipt-argv",
        "missing-reset",
        "missing-fastboot",
        "false-fastboot",
    ],
)
def test_native_xemu_requires_honest_surface_actor_and_independent_completion(
    tmp_path: Path, fault: str
) -> None:
    """Consumer acceptance requires native proof without weakening stock exit."""
    clock, world, probe, receipt, configuration = native_xemu_fixture(fault)
    artifacts = Artifacts(tmp_path, "a4" * 16)
    try:
        coordinator = Coordinator(
            config=configuration,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id="a4" * 16,
        )
        coordinator.active_definition = get_case("xemu/stock")
        case = coordinator.make_case("xbox-xemu")
        case.report = probe
        case.stock_game_stop_receipt = None if fault == "missing-receipt" else receipt
        if fault == "receipt-argv":
            receipt["emulator"] = dict(record(receipt["emulator"]), argv=["-version"])
        key = case.name + "-selection.json"
        artifacts.put(key, json.dumps({"entry": world.selection_entry}).encode())
        case.captures[key] = key
        for name in ("selected.log", "emulator-before-exit.png"):
            case.captures[case.name + "-" + name] = case.name + "-" + name
        if fault == "none":
            coordinator.validate_report(case)
        else:
            with pytest.raises(NativeError):
                coordinator.validate_report(case)
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    ("changed_field", "replacement"),
    [
        (None, None),
        ("config", "/userdata/system/configs/xemu/operator-private.toml"),
        ("config_path", "/userdata/system/configs/xemu/operator-private.toml"),
        ("config", {"fixture": "unretained xemu TOML contents"}),
        ("config_path", 42),
    ],
)
def test_collected_xemu_config_paths_survive_private_reduction(
    tmp_path: Path, changed_field: str | None, replacement: object
) -> None:
    """Reopen required paths from private collection without leaking other values."""
    clock, world, probe, receipt, configuration = native_xemu_fixture()
    definition = get_case("xemu/stock")
    expected = "/userdata/system/configs/xemu/xemu.toml"
    fields = (
        ("disposable_state", "config"),
        ("native_device_consumption", "config_path"),
    )
    for section, field in fields:
        if changed_field == field:
            mutable_receipt(probe[section])[field] = replacement
    backend = mutable_receipt(probe["backend_identity"])
    backend["config"] = expected
    backend["config_contents"] = {"fixture": "unretained xemu TOML contents"}

    class XemuEvidenceWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            assert request["canonical_id"] == definition.id
            return {
                "files": {
                    "emulator-probe.json": base64.b64encode(
                        json.dumps(probe).encode()
                    ).decode(),
                    "selection.json": base64.b64encode(
                        json.dumps({"entry": world.selection_entry}).encode()
                    ).decode(),
                    "selected.log": base64.b64encode(b"Modeled xemu output").decode(),
                    "emulator-before-exit.png": base64.b64encode(
                        fixture_png(width=definition.width, height=definition.height)
                    ).decode(),
                },
                "stock_game_stop_receipt": receipt,
            }

    run_id = "a4" * 16
    with Artifacts(tmp_path, run_id) as artifacts:
        coordinator = Coordinator(
            config=configuration,
            transport=XemuEvidenceWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id=run_id,
        )
        coordinator.active_definition = definition
        case = coordinator.make_case(definition.legacy_name)
        assert not coordinator.collect(case, 10)
        retained_bytes = (artifacts.path / "xbox-xemu-emulator-probe.json").read_bytes()
        assert b"operator-private.toml" not in retained_bytes
        assert b"unretained xemu TOML contents" not in retained_bytes
        retained = record(json.loads(retained_bytes))
        backend = record(retained["backend_identity"])
        assert not {"config", "config_contents"} & backend.keys()
        for section, field in fields:
            observed = record(retained[section])
            if changed_field == field:
                assert field not in observed
            else:
                assert observed[field] == expected
        reopened = dataclasses.replace(case, report=retained)
        if changed_field is None:
            coordinator.validate_report(reopened)
            assert reopened.behavior_passed
        else:
            message = (
                "Qualified stock HDD/disposable Xbox state missing"
                if changed_field == "config"
                else "xemu stock TOML/disc/SDL3 consumer evidence incomplete"
            )
            with pytest.raises(NativeError, match=message):
                coordinator.validate_report(reopened)


def test_native_xemu_machine_pass_cannot_qualify_bios_only_pixels(
    tmp_path: Path,
) -> None:
    """Native output/exit success remains unreviewed selected-guest evidence."""

    class ReportCoordinator(Coordinator):
        """Reduce the already supplied machine observations without a live run."""

        def completed_report(self, case: NativeCase) -> tuple[dict[str, object], bool]:
            """Assemble the completed report and report whether any case qualifies."""
            self.cases = [case]
            report = self._assemble_report(
                names=[case.name], errors=[], selected_case=emulator_case(case.name)
            )
            return report, bool(self._qualifications(report))

    clock, world, probe, receipt, configuration = native_xemu_fixture()
    artifacts = Artifacts(tmp_path, "a5" * 16)
    try:
        coordinator = ReportCoordinator(
            config=configuration,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id="a5" * 16,
        )
        coordinator.active_definition = get_case("xemu/stock")
        case = coordinator.make_case("xbox-xemu")
        case.report = probe
        case.stock_game_stop_receipt = receipt
        case.cleanup = {
            "status": "passed",
            "lobby_absent": True,
            "container_absent": True,
            "state_removed": True,
        }
        report, eligible = coordinator.completed_report(case)
        assert report["status"] == "passed"
        assert report["acceptance_complete"] is False
        assert record(sequence(report["cases"])[0])["visual_acceptance"] == "unreviewed"
        assert not eligible
    finally:
        artifacts.close()


def _validate_legacy_mrboom(
    probe: dict[str, object], selection: ImageSelection
) -> list[dict[str, object]]:
    """Reduce the modeled X11 run against its selected stock inventory."""
    return validate_mrboom_evidence(
        probe=probe,
        receipt={},
        stock_inventory={STOCK_CONTENT: {}},
        geometry=(1, 1),
        display="x11",
        selection=selection,
    )


@pytest.mark.parametrize("damage", ["none", "release"])
def test_selected43_mrboom_requires_truthful_forwarding_and_post_return_reset(
    damage: str,
) -> None:
    """Selected43 accepts synchronous stock truth, never copied44 proof."""
    probe = legacy_mrboom_probe()
    selection = (
        V44
        if damage == "release"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    if damage == "none":
        assert len(_validate_legacy_mrboom(probe, selection)) == 4
        completion = mutable_receipt(probe["legacy_stock_completion"])
        probe["legacy_reset_helper"] = copy.deepcopy(completion["helper"])
        retained = selected_probe_evidence(probe)
        assert retained["legacy_stock_completion"] == completion
        assert retained["legacy_default_context"] == probe["legacy_default_context"]
        assert retained["legacy_reset_helper"] == completion["helper"]
    else:
        with pytest.raises(NativeError):
            _validate_legacy_mrboom(probe, selection)


def test_failed43_live_default_observation_survives_private_retention() -> None:
    """Retain incomplete causal operands without exporting arbitrary environment."""
    probe = legacy_mrboom_probe()
    partial = {
        "status": "incomplete",
        "events": [[1, 57, 1]],
        "expected_events": [[1, 57, 1], [1, 57, 0]],
        "helper_returncode": 0,
        "helper_source": {"source_pid": 99, "role": "shortcut"},
        "final_removed": False,
        "started_monotonic": 1.0,
        "last_observed_monotonic": 3.0,
    }
    probe["status"] = "failed"
    probe["legacy_live_default_observation"] = partial
    probe["environment"] = {"PRIVATE_FIXTURE_VALUE": "never-public"}
    retained = selected_probe_evidence(probe)
    assert retained["status"] == "failed"
    assert retained["legacy_live_default_observation"] == partial
    assert "environment" not in retained


@pytest.mark.parametrize(
    "damage", ["hook", "backend", "capture-mechanism", "catalog-release"]
)
def test_selected43_mrboom_refuses_changed_display_and_stock_evidence(
    damage: str,
) -> None:
    """Native44 hooks, display observations and catalogs cannot qualify43."""
    probe = legacy_mrboom_probe()
    transition = mutable_receipt(probe["transition"])
    if damage == "hook":
        mutable_receipt(transition["interaction"])["hook_receipt"] = {
            "status": "passed"
        }
    elif damage == "backend":
        mutable_receipt(transition["stock_launch_display"])["observed_gl_context"] = (
            "wayland"
        )
    elif damage == "capture-mechanism":
        captures = sequence(transition["captures"])
        mutable_receipt(captures[0])["mechanism"] = "stock grim/wlr-screencopy"
    elif damage == "catalog-release":
        mutable_receipt(probe["media"])["catalog_id"] = "44:v3:stock-catalog"
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


@pytest.mark.parametrize(
    "damage",
    ["missing-chord", "duplicate", "held", "final", "reader", "non-input-reader"],
)
def test_selected43_mrboom_refuses_changed_forwarding_evidence(damage: str) -> None:
    """Chords need exact neutral events from the original Linux input device."""
    probe = legacy_mrboom_probe()
    completion = mutable_receipt(probe["legacy_stock_completion"])
    chord = mutable_receipt(mutable_receipt(probe["chord"])["ordinary_forwarding"])
    if damage == "missing-chord":
        probe["menu_chords"] = sequence(probe["menu_chords"])[:1]
    elif damage == "duplicate":
        chord["events"] = sequence(chord["events"]) * 2
    elif damage == "held":
        chord["neutral"] = False
    elif damage == "final":
        chord["device"] = [81, 912, "input78", "/dev/input/event78", os.makedev(13, 78)]
    elif damage == "reader":
        mutable_receipt(chord["event_reader"])["node_identity"] = [4, 51, 0]
    elif damage == "non-input-reader":
        devt = os.makedev(1, 3)
        for value in [chord, *sequence(probe["menu_chords"])]:
            forwarding = mutable_receipt(value)
            sequence_device = sequence(forwarding["device"])
            sequence_device[-1] = devt
            forwarding["device"] = sequence_device
            mutable_receipt(forwarding["event_reader"])["node_identity"] = [4, 50, devt]
        completion["device_before"] = [81, 912, "input77", "/dev/input/event77", devt]
        completion["device_after"] = copy.deepcopy(completion["device_before"])
        mutable_receipt(completion["event_reader"])["node_identity"] = [4, 50, devt]
        mutable_receipt(probe["native_device_consumption"])["final_device"] = [1, 3]
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


@pytest.mark.parametrize(
    "damage",
    [
        "helper",
        "helper-argv",
        "env-python3",
        "defaults",
        "early-check",
        "original-window",
    ],
)
def test_selected43_mrboom_refuses_changed_live_default_check(damage: str) -> None:
    """A real helper must check full defaults after the original window exits."""
    probe = legacy_mrboom_probe()
    completion = mutable_receipt(probe["legacy_stock_completion"])
    if damage == "helper":
        mutable_receipt(completion["helper_source"])["source_pid"] = 98
    elif damage == "helper-argv":
        mutable_receipt(completion["helper"])["observed_argv"] = ["/usr/bin/other"]
    elif damage == "env-python3":
        mutable_receipt(completion["helper"])["observed_argv"] = [
            "python3",
            "/usr/bin/hotkeygen",
            "--send",
            "menu",
        ]
    elif damage == "defaults":
        completion["reset_context"] = {"name": "default", "keys": {"menu": 57}}
    elif damage == "early-check":
        completion["started_monotonic"] = 10.15
    elif damage == "original-window":
        completion["window"] = 88
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


@pytest.mark.parametrize(
    "damage", ["actor", "helper-executable", "helper-parent", "launcher-source"]
)
def test_selected43_mrboom_refuses_changed_completion_actors(damage: str) -> None:
    """Completion pins the original process, helper executable and parent."""
    probe = legacy_mrboom_probe()
    completion = mutable_receipt(probe["legacy_stock_completion"])
    if damage == "actor":
        mutable_receipt(completion["emulator"])["start"] = 932
    elif damage == "helper-executable":
        mutable_receipt(completion["helper"])["executable_inode"] = 0
    elif damage == "helper-parent":
        mutable_receipt(completion["helper"])["parent"] = 88
    elif damage == "launcher-source":
        mutable_receipt(probe["termination_observation"])["launcher_source"] = (
            "/usr/bin/other"
        )
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


def published_legacy_mrboom_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Publish selected43 evidence through the actual retained review boundary."""
    record = mutable_receipt

    raw, stock, _previous, _original = published_mrboom_files(tmp_path)
    report = record(json.loads(raw.read_bytes()))
    probe = legacy_mrboom_probe()
    report.update(
        **ImageSelection("43.1", "generic", "xwayland-openbox").record(),
        mrboom_display="x11",
    )
    row = record(sequence(report["cases"])[0])
    captures = record(row["captures"])
    captures.pop("mrboom-mrboom-stock-game-stop-receipt.json")
    row["report"] = probe
    raw.write_bytes(json.dumps(report).encode())
    private_probe = raw.parent / "mrboom-mrboom-emulator-probe.json"
    private_probe.write_bytes(json.dumps(selected_probe_evidence(probe)).encode())
    reviewed = (
        review_mrboom_artifacts(
            raw,
            stock,
            reviewer="legacy-operator",
            accepted=MRBOOM_CAPTURES,
        )
        / "report.json"
    )
    return raw, stock, reviewed


def test_selected43_mrboom_private_review_and_replay_without_native_callback(
    tmp_path: Path,
) -> None:
    """Retained live defaults survive private publication and independent replay."""
    raw, stock, reviewed = published_legacy_mrboom_files(tmp_path)
    consumed = consume_native_review(raw, reviewed, stock)
    assert consumed["acceptance_complete"] is True
    assert record(consumed["visual_acceptance"])["reviewer"] == "legacy-operator"


@pytest.mark.parametrize(
    ("profile", "display", "expected"),
    [
        ("batocera-v43.1-generic", None, "x11"),
        ("batocera-v43.1-generic", "x11", "x11"),
        ("batocera-v44-v3", None, "wayland"),
        ("batocera-v44-v3", "wayland", "wayland"),
        ("batocera-v44-v3", "x11", "x11"),
    ],
)
def test_mrboom_cli_display_defaults_follow_selected_image(
    capsys: pytest.CaptureFixture[str],
    profile: str,
    display: str | None,
    expected: str,
) -> None:
    """List explicit routes or the whole applicable group without hidden defaults."""
    selector = "mrboom/" + display if display is not None else "mrboom"
    assert main(["list", selector, "--image-profile", profile]) == 0
    declarations = sequence(record(json.loads(capsys.readouterr().out))["cases"])
    routes = {
        record(row)["display"]
        for row in declarations
        if record(row)["applicable"] is True
    }
    assert routes == (
        {"wayland", "x11"}
        if display is None and profile == "batocera-v44-v3"
        else {expected}
    )


def test_legacy_mrboom_explicit_wayland_refuses_before_effects(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """List an inapplicable route, but refuse execution before permissions/effects."""
    with pytest.raises(NativeError, match="Legacy MrBoom"):
        dataclasses.replace(config(), mrboom_display="wayland")
    arguments = ["mrboom/wayland", "--image-profile", "batocera-v43.1-generic"]
    assert main(["list", *arguments]) == 0
    declaration = record(
        sequence(record(json.loads(capsys.readouterr().out))["cases"])[0]
    )
    assert declaration["applicable"] is False
    assert main(["run", *arguments]) == 2


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "missing-top",
        "wrong-top",
        "wrong-launch",
        "unauthenticated",
    ],
)
def test_legacy_mrboom_uses_actual_protocol_and_authenticated_window(
    damage: str,
) -> None:
    """Native-only fields cannot replace the actual legacy display proof."""
    probe = legacy_mrboom_probe()
    display = mutable_receipt(
        mutable_receipt(probe["transition"])["stock_launch_display"]
    )
    if damage == "missing-top":
        probe.pop("display_protocol")
    elif damage == "wrong-top":
        probe["display_protocol"] = "wayland"
    elif damage == "wrong-launch":
        display["protocol"] = "wayland"
    elif damage == "unauthenticated":
        mutable_receipt(display["window"])["listener"] = {}
    selection = ImageSelection("43.1", "generic", "xwayland-openbox")
    if damage == "none":
        assert len(_validate_legacy_mrboom(probe, selection)) == 4
    else:
        with pytest.raises(NativeError):
            _validate_legacy_mrboom(probe, selection)


def test_native_mrboom_does_not_fall_back_to_legacy_top_level_protocol() -> None:
    """A native report still needs the native consumption protocol observation."""
    probe, receipt = mrboom_probe()
    probe["display_protocol"] = "wayland"
    mutable_receipt(probe["native_device_consumption"]).pop("display_protocol")
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe=probe,
            receipt=receipt,
            stock_inventory={STOCK_CONTENT: {}},
            geometry=(1, 1),
            selection=V44,
        )
