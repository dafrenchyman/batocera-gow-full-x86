"""Shipped MrBoom matrix selection and media-independent execution planning."""

import copy
import dataclasses
import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.regression import aggregate_regression
from batocera_gow.host.qualification.signatures import load_cases
from batocera_gow.runtime.emulators.media.catalog import (
    emulator_case,
    emulator_cases,
    load_catalog,
)
from batocera_gow.runtime.integration_cases import RECEIVER_CASES, get_case
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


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
        case = make_case(coordinator=coordinator, name="mrboom-mrboom")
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
