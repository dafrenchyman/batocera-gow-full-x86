"""Preserve native frontend admission and original failure contracts."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.evidence_fixtures import fixture_png
from tests.integration.local.native.validation.frontend_fixtures import (
    NativeDisplayWorld,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    "damage",
    [
        None,
        ("pid", 99),
        ("observed_gl_context", "wrong"),
        ("log", "foreign.log"),
        ("missing_return_capture", True),
        ("missing_return_receipt", True),
        ("transport_changed", True),
        ("raw_node_authority", True),
        ("route", "foreign"),
        ("parent_keyboard_route", None),
        ("parent_pointer_route", None),
        ("compositor_pid", 99),
        ("unexpected_keyboard", True),
        ("unexpected_keyboard_root", True),
        ("capture_order", True),
    ],
)
def test_display_scope_retains_independent_render_and_integrity_gates(
    tmp_path: Path, damage: tuple[str, object] | None
) -> None:
    """Narrow rendering success still requires complete independent proof."""
    world = NativeDisplayWorld()
    if damage and damage[0] in (
        "route",
        "parent_keyboard_route",
        "parent_pointer_route",
        "compositor_pid",
    ):
        world.native_input[damage[0]] = damage[1]
    else:
        world.damage = damage
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/display",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
        frontend_scope="display",
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert report["status"] == ("visual review pending" if damage is None else "failed")
    assert report["frontend_scope"] == "display"
    assert report["frontend_keyboard"] == "not-run"
    assert report["full_frontend_receiver_gate"] is False
    assert "keyboard-arm" not in world.effects
    assert all(
        request.get("keyboard_diagnostic") is not True for request in world.requests
    )


@pytest.mark.parametrize("scope", ["unknown", "display"])
def test_frontend_scope_rejects_invalid_or_legacy_selection(scope: str) -> None:
    """Unsupported API selection fails before any native effect."""
    with pytest.raises(NativeError):
        dataclasses.replace(config(("frontend/full",)), frontend_scope=scope)


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize("fault", ["none", "withhold_report", "bad_isolation"])
def test_native_debug_preserves_case_predicates_and_deadlines(
    tmp_path: Path, release: str, fault: str
) -> None:
    """The current caller consumes each policy without relaxing failure or time."""
    observations: list[tuple[object, ...]] = []
    for debug in ("0", "1"):
        world = NativeDisplayWorld() if release == "44" else World(FakeClock())
        world.debug = debug
        if fault != "none":
            setattr(world, fault, True)
        configuration = config(("frontend/full",))
        if release == "44":
            selection = ImageSelection("44", "v3", "stock-labwc")
            configuration = dataclasses.replace(
                configuration,
                image_selection=selection,
                catalog=load_catalog(
                    Path("tests/assets/media/stock-es_systems-v44.cfg"),
                    selection=selection,
                ),
                requested_mode=ProducerMode(width=1280, height=720, refresh=60),
            )
        coordinator, report = execute(
            tmp_path / debug,
            world,
            native_config=dataclasses.replace(configuration, debug=debug),
        )
        assert report["status"] == (
            "visual review pending" if fault == "none" else "failed"
        )
        assert report["cleanup_complete"] is True
        assert coordinator.config.budgets == configuration.budgets
        created = next(row for row in world.requests if row["action"] == "create")
        runner = record(record(created["payload"])["runner"])
        assert [
            value
            for value in sequence(runner["env"])
            if text(value).startswith("GOW_DEBUG=")
        ] == ["GOW_DEBUG=" + debug]
        row = record(sequence(report["cases"])[0])
        observations.append(
            (
                report["status"],
                row["status"],
                row["cleanup"],
                world.effects,
                [request["action"] for request in world.requests],
                world.clock.now(),
            )
        )
        if fault == "bad_isolation":
            assert "input" not in world.effects
        elif fault == "withhold_report":
            assert world.clock.now() >= configuration.budgets.scenario
    assert observations[0] == observations[1]


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("effective", ["missing", "opposite", "duplicate"])
def test_native_debug_mismatch_refuses_input_and_retains_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: str, effective: str
) -> None:
    """Effective container policy must match the deliberately selected runner policy."""
    world = World(FakeClock())
    original = world.inspection

    def inspect(request: dict[str, object]) -> dict[str, object]:
        result = original(request)
        container = record(result["container"])
        configuration = record(container["Config"])
        environment = sequence(configuration["Env"])
        if effective == "duplicate":
            environment = [*environment, "GOW_DEBUG=" + debug]
        else:
            environment = [
                value
                for value in environment
                if not text(value).startswith("GOW_DEBUG=")
            ]
            if effective == "opposite":
                environment.append("GOW_DEBUG=" + ("1" if debug == "0" else "0"))
        configuration["Env"] = environment
        container["Config"] = configuration
        result["container"] = container
        return result

    monkeypatch.setattr(world, "inspection", inspect)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(config(("frontend/full",)), debug=debug),
    )
    assert report["status"] == "failed"
    assert report["cleanup_complete"] is True
    assert "input" not in world.effects
    assert "remove_state" in world.effects


@pytest.mark.parametrize(
    "damage",
    [
        None,
        ("raw_node_authority", True),
        ("pid", 99),
        ("active_app_id", "foreign"),
        ("producer_refresh", 120),
        ("mechanism", "authenticated-libX11-XGetImage-stock-Pillow"),
        ("observed_gl_context", "not-the-requested-context"),
        ("display_protocol", "wayland"),
        ("x11_fallback", True),
        ("x11_window", None),
        ("x11_window_pid", 99),
        ("x11_window_start", 3999),
        ("x11_window_window", 0),
        ("x11_window_active", False),
        ("x11_listener_pid", 99),
        ("x11_listener_start", 2399),
        ("x11_listener_executable", "/foreign/labwc"),
        ("x11_listener_authentication", "requested-environment"),
        ("executable", "/foreign/retroarch"),
        ("log", "foreign.log"),
        ("initialization_candidate", False),
        ("visual_review", "accepted"),
        ("old_initialization_only", True),
        ("returned_pid", 99),
        ("returned_ready_flag_identity", [1, 3, 1000]),
        ("returned_active_app_id", "foreign"),
        ("returned_ancestor", 99),
        ("returned_initialization_candidate", False),
        ("missing_return_capture", True),
        ("missing_return_receipt", True),
        ("return_width", 2),
        ("transport_changed", True),
        ("missing_return_frontend", True),
    ],
)
def test_native_frontend_uses_separate_identity_input_and_capture_contract(
    tmp_path: Path, damage: tuple[str, object] | None
) -> None:
    """Native success needs actual input confinement and its own capture mechanism."""
    world = NativeDisplayWorld()
    world.damage = damage
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert report["status"] == ("visual review pending" if damage is None else "failed")
    row = record(sequence(report["cases"])[0])
    assert record(row["cleanup"])["status"] == "passed"
    if damage is None:
        created = next(item for item in world.requests if item["action"] == "create")
        payload = record(created["payload"])
        video = record(payload["video_settings"])
        assert (video["width"], video["height"], video["refresh_rate"]) == (
            1280,
            720,
            60,
        )
        observed = record(row["report"])
        frontend = record(observed["frontend"])
        assert frontend["initialization_candidate"] is True
        assert frontend["visual_review"] == "pending"
        assert "completed_initialization" not in frontend
        assert observed["returned_frontend"] == frontend
        names = [record(item)["path"] for item in sequence(observed["captures"])]
        assert names[0] == "frontend-ready.png"
        assert set(names) == {
            "frontend-ready.png",
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
            "frontend-keyboard-before.png",
            "frontend-keyboard-after-1.png",
            "frontend-keyboard-after-2.png",
        }
        assert (
            names.index("frontend-keyboard-before.png")
            < names.index("frontend-keyboard-after-1.png")
            < names.index("frontend-keyboard-after-2.png")
            < min(
                names.index("retroarch-wayland.png"), names.index("retroarch-x11.png")
            )
        )
        assert "frontend-frontend-returned.png" in record(row["captures"])
        challenge = record(observed["keyboard_source"])
        assert challenge["visual_review"] == "pending"
        assert challenge["shortcut_transition"] == "pending-visual-review"
        assert world.effects.index("keyboard-arm") < world.effects.index("input")
    elif damage[0] == "raw_node_authority":
        assert "input" not in world.effects


@pytest.mark.parametrize(
    ("order", "passed"),
    [
        (["wayland", "x11", "returned"], True),
        (["x11", "wayland", "returned"], True),
        (["wayland", "returned", "x11"], False),
    ],
)
def test_native_capture_order_checks_frontend_return_after_each_overlay(
    tmp_path: Path, order: list[str], *, passed: bool
) -> None:
    """Overlay enumeration order is irrelevant; return must follow both consumers."""

    class ReorderedWorld(NativeDisplayWorld):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            result = super().evidence(request)
            files = record(result["files"])
            if "frontend-probe.json" not in files:
                return result
            observed = record(
                json.loads(base64.b64decode(text(files["frontend-probe.json"])))
            )
            captures = [record(value) for value in sequence(observed["captures"])]
            by_name = {text(value["path"]): value for value in captures}
            names = [
                "frontend-returned.png"
                if name == "returned"
                else f"retroarch-{name}.png"
                for name in order
            ]
            observed["captures"] = [
                value for value in captures if value["path"] not in names
            ] + [by_name[name] for name in names]
            files["frontend-probe.json"] = base64.b64encode(
                json.dumps(observed).encode()
            ).decode()
            result["files"] = files
            return result

    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, ReorderedWorld(), native_config=settings)
    assert report["status"] == ("visual review pending" if passed else "failed")
    row = record(sequence(report["cases"])[0])
    assert record(row["cleanup"])["status"] == "passed"


def test_native_keyboard_keeps_lease_while_collecting_live_evidence(
    tmp_path: Path,
) -> None:
    """Serial read-only calls cannot consume the whole live keyboard lease."""

    class DelayedKeyboardWorld(NativeDisplayWorld):
        expires: float | None = None
        observed_live: bool = False
        grant_lost: bool = False

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            action = value["action"]
            if self.running and action in ("snapshot", "collect", "lease"):
                self.clock.sleep(3.5)
                if self.expires is not None and self.clock.now() >= self.expires:
                    self.grant_lost = True
            response = super().request(value, timeout)
            if action == "lease":
                self.expires = self.clock.now() + float(str(value["lease_seconds"]))
            elif action == "revoke":
                self.expires = None
            return response

        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            if self.grant_lost:
                message = "Keyboard holder lost its renewable lease"
                raise NativeError(message)
            if self.leased and not self.observed_live:
                self.observed_live = True
                return {"files": {}}
            return super().evidence(request)

    world = DelayedKeyboardWorld()
    settings = config(("frontend/full",))
    settings = dataclasses.replace(
        settings,
        image_selection=world.image_selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=world.image_selection,
        ),
        budgets=dataclasses.replace(
            settings.budgets, call=5, startup=30, scenario=60, lease=10
        ),
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert world.observed_live
    assert not world.grant_lost
    assert report["status"] == "visual review pending"
    assert report["cleanup_complete"] is True


def test_normal_frontend_then_five_receiver_checks_wait_for_cleanup(
    tmp_path: Path,
) -> None:
    """A next case needs real observed absence, not just stop success."""
    world = World(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "visual review pending"
    assert world.effects.count("create") == 2
    assert world.effects.index("input") > world.effects.index("create")
    first_removed = world.effects.index("remove_state")
    second_create = world.effects.index("create", world.effects.index("create") + 1)
    assert first_removed < second_create
    rows = [record(v) for v in sequence(report["cases"])]
    receiver = record(rows[1]["report"])
    assert [record(r)["name"] for r in sequence(receiver["cases"])] == list(
        RECEIVER_CASES
    )
    output = tmp_path / "output" / ("1" * 32)
    assert len(list(output.rglob("*.png"))) == 6
    assert all(path.stat().st_mode & 0o077 == 0 for path in output.rglob("*"))
    for row in rows:
        for name, retained in record(row["captures"]).items():
            assert retained == name
            if name.endswith(".png"):
                assert (
                    output / str(row["artifact_directory"]) / name
                ).read_bytes() == fixture_png(width=1280, height=720)
            else:
                assert (output / str(row["artifact_directory"]) / name).is_file()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sysname", "event77"),
        ("node", "/dev/input/input103"),
        ("node", "/dev/input/event77/foreign"),
        ("role", "shortcut"),
        ("source_pid", 99),
    ],
)
def test_frontend_rejects_unpinned_or_malformed_final_source(
    tmp_path: Path, field: str, value: object
) -> None:
    """Independent kernel identifiers still require approved live final ancestry."""

    class DamagedFrontendWorld(World):
        """Return a changed final source only in the frontend report."""

        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            # Damage the frontend probe, not the independent resolution producer.
            result = super().evidence(request)
            files = record(result["files"])
            name = "frontend-probe.json"
            if name in files:
                probe = record(json.loads(base64.b64decode(text(files[name]))))
                transport = record(probe["transport"])
                transport["final"] = {**record(transport["final"]), field: value}
                probe["transport"] = transport
                files[name] = base64.b64encode(json.dumps(probe).encode()).decode()
                result["files"] = files
            return result

    world = DamagedFrontendWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    assert "Pinned frontend/final-source observation is incomplete" in sequence(
        row["errors"]
    )
    assert record(row["cleanup"])["state_removed"] is True
