"""Query and select only the immutable real fixed-session output."""

import json

import pytest

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter, main

from .backend import Backend


def test_queries_add_only_current_unspecified_rate_and_stay_stable(
    backend: Backend,
) -> None:
    """Queries retain real fields, alternate rates and stable six-decimal text."""
    adapter = backend.adapter(120)
    first = adapter.query()
    assert first.returncode == 0
    assert first.stdout == (
        'WL-1 "Wayland output 1"\n'
        "  Enabled: yes\n"
        "  Modes:\n"
        "    1280x720 px, 120.000000 Hz (current)\n"
        "    640x480 px, 59.940000 Hz\n"
        "  Position: 0,0\n"
        "  Transform: normal\n"
        "  Scale: 1.000000\n"
        "  Adaptive Sync: enabled\n"
    )
    assert adapter.query().stdout == first.stdout
    actual = json.loads(adapter.query(json_output=True).stdout)
    expected = json.loads((backend.root / "state.json").read_text(encoding="utf-8"))
    expected[0]["modes"][0]["refresh"] = 120
    assert actual == expected
    assert len(backend.receipts()) == 3
    assert not (backend.root / "applied").exists()


@pytest.mark.parametrize(
    "selection", ["1280x720", "1280x720@60Hz", "1280x720@60.000000Hz"]
)
def test_current_mode_is_real_size_only_operation_with_fresh_verification(
    backend: Backend, selection: str
) -> None:
    """A virtual current-mode acknowledgement requires a real successful apply."""
    before = (backend.root / "state.json").read_bytes()
    result = backend.adapter().apply(["--output", "WL-1", "--on", "--mode", selection])
    assert result.returncode == 0
    assert result.stdout == "backend applied\n"
    assert backend.commands() == [
        ["--json"],
        ["--output", "WL-1", "--on", "--mode", "1280x720"],
        ["--json"],
    ]
    assert (backend.root / "state.json").read_bytes() == before
    receipt = backend.receipts()[0]
    assert receipt["verified"] is True
    assert receipt["before"] == receipt["after"]
    assert receipt["returncode"] == 0


@pytest.mark.parametrize(
    "args",
    [
        ["--output", "WL-1", "--mode", "640x480"],
        ["--output", "WL-1", "--mode", "1280x720@59.999999Hz"],
        ["--output", "WL-1", "--mode", "1280x720@60.000001Hz"],
        ["--output", "WL-1", "--mode", "1280x720@60..0Hz"],
        ["--output", "WL-1", "--custom-mode", "1280x720@60Hz"],
        ["--output", "WL-1", "--off"],
        ["--output", "WL-1", "--transform", "90"],
        ["--output", "WL-1", "--pos", "10,0"],
        ["--output", "WL-1", "--scale", "2"],
        ["--output", "WL-2", "--on"],
        ["--mode", "1280x720"],
        ["--output", "WL-1"],
        ["--output", "WL-1", "--mode"],
        ["--output", "WL-1", "--mode", "1280x720", "--mode", "640x480"],
        ["--unsupported"],
    ],
)
def test_unsupported_requests_fail_before_any_backend_operation(
    backend: Backend, args: list[str]
) -> None:
    """Refusal preserves real output and never substitutes a lower or clamped mode."""
    before = (backend.root / "state.json").read_bytes()
    result = backend.adapter().execute(args)
    assert result.returncode == 2
    assert result.stderr
    assert backend.commands() == [["--json"]]
    assert (backend.root / "state.json").read_bytes() == before
    assert not (backend.root / "applied").exists()
    assert backend.receipts()[0]["verified"] is False


def test_same_state_unrelated_operations_are_forwarded_not_swallowed(
    backend: Backend,
) -> None:
    """Supported no-change settings still reach the backend and readback check."""
    args = [
        "--dryrun",
        "--output",
        "WL-1",
        "--on",
        "--pos",
        "0,0",
        "--transform",
        "normal",
        "--scale",
        "1.000000",
    ]
    result = backend.adapter().execute(args)
    assert result.returncode == 0
    assert backend.commands() == [["--json"], args, ["--json"]]


def test_existing_positive_native_refresh_and_text_are_preserved(
    backend: Backend,
) -> None:
    """Real native rates are not overwritten to impersonate the producer rate."""
    state_path = backend.root / "state.json"
    state_path.write_text(
        state_path.read_text(encoding="utf-8").replace(
            '"refresh": 0.0', '"refresh": 59.94'
        ),
        encoding="utf-8",
    )
    text_path = backend.root / "state.txt"
    text_path.write_text(
        text_path.read_text(encoding="utf-8").replace(
            "1280x720 px (current)", "1280x720 px, 59.940000 Hz (current)"
        ),
        encoding="utf-8",
    )
    adapter = backend.adapter(120)
    assert adapter.query().stdout == text_path.read_text(encoding="utf-8")
    assert json.loads(adapter.query(json_output=True).stdout) == json.loads(
        state_path.read_text(encoding="utf-8")
    )
    assert (
        adapter.apply(["--output", "WL-1", "--mode", "1280x720@59.940000Hz"]).returncode
        == 0
    )
    assert backend.commands()[-2] == ["--output", "WL-1", "--mode", "1280x720@59.94Hz"]
    assert (
        adapter.apply(["--output", "WL-1", "--mode", "1280x720@120Hz"]).returncode == 2
    )


@pytest.mark.parametrize(
    "state",
    [
        "not-json",
        "{}",
        "[]",
        '[{"name":"WL-1","enabled":false,"modes":[]}]',
        '[{"name":"WL-1","enabled":true,"modes":[]}]',
        (
            '[{"name":"WL-1","enabled":true,"modes":[{"current":true,'
            '"width":1278,"height":692,"refresh":0}]}]'
        ),
        (
            '[{"name":"WL-1","enabled":true,"modes":[{"current":true,'
            '"width":1280,"height":720,"refresh":-1}]}]'
        ),
        (
            '[{"name":"WL-1","enabled":true,"modes":[{"current":true,'
            '"width":1280,"height":720,"refresh":true}]}]'
        ),
        (
            '[{"name":"WL-1","enabled":true,"modes":[{"current":true,'
            '"width":1280,"height":720,"refresh":NaN}]}]'
        ),
    ],
)
def test_invalid_or_mismatched_actual_state_is_never_advertised(
    backend: Backend, state: str
) -> None:
    """Readiness must describe the actual nested mode, not hopeful dimensions."""
    (backend.root / "state.json").write_text(state, encoding="utf-8")
    result = backend.adapter().query()
    assert result.returncode == 2
    assert result.stdout == ""
    assert backend.commands() == [["--json"]]
    assert not (backend.root / "applied").exists()


def test_multiple_enabled_outputs_are_refused_without_fabricating_selection(
    backend: Backend,
) -> None:
    """Fixed-session support must not guess between connected active outputs."""
    state_path = backend.root / "state.json"
    output = json.loads(state_path.read_text(encoding="utf-8"))[0]
    second = dict(output, name="WL-2")
    state_path.write_text(json.dumps([output, second]), encoding="utf-8")
    assert backend.adapter().query().returncode == 2
    assert backend.commands() == [["--json"]]


def test_disabled_output_and_noncurrent_zero_modes_remain_genuine(
    backend: Backend,
) -> None:
    """Only the one enabled current refresh0 receives nominal metadata."""
    state_path = backend.root / "state.json"
    outputs = json.loads(state_path.read_text(encoding="utf-8"))
    outputs[0]["modes"][1]["refresh"] = 0
    outputs.append({"name": "DP-1", "enabled": False, "modes": []})
    state_path.write_text(json.dumps(outputs), encoding="utf-8")
    actual = json.loads(backend.adapter(120).query(json_output=True).stdout)
    outputs[0]["modes"][0]["refresh"] = 120
    assert actual == outputs


def test_missing_current_text_line_refuses_instead_of_printing_fake_output(
    backend: Backend,
) -> None:
    """A JSON/text disagreement must not silently rewrite some other mode."""
    (backend.root / "state.txt").write_text(
        'WL-1 "Wayland output 1"\n    1278x692 px (current)\n', encoding="utf-8"
    )
    result = backend.adapter().query()
    assert result.returncode == 2
    assert result.stdout == ""


def test_adapter_snapshots_environment_for_its_lifetime(backend: Backend) -> None:
    """Later caller changes cannot redirect a constructed adapter's backend env."""
    adapter = backend.adapter(120)
    backend.environment["TEST_QUERY_EXIT"] = "73"
    assert adapter.query().returncode == 0


def test_cli_never_falls_back_to_mutable_gamescope_metadata(
    backend: Backend,
) -> None:
    """Without the immutable startup file, even complete inherited values refuse."""
    environment = dict(backend.environment)
    environment.pop("GOW_SESSION_MODE_FILE", None)
    environment.update(
        GAMESCOPE_WIDTH="1280", GAMESCOPE_HEIGHT="720", GAMESCOPE_REFRESH="60"
    )
    assert main([], environment=environment) == 2
    assert backend.commands() == []
    receipt = backend.receipts()[0]
    assert receipt["stage"] == "configuration"
    assert receipt["producer"] is None


def test_fresh_120_session_selection_maps_to_existing_zero_refresh_mode(
    backend: Backend,
) -> None:
    """Nominal120 is actual session metadata, not an alternate advertised rate."""
    result = backend.adapter(120).apply(
        ["--output", "WL-1", "--on", "--mode", "1280x720@120.000000Hz"]
    )
    assert result.returncode == 0
    assert backend.commands() == [
        ["--json"],
        ["--output", "WL-1", "--on", "--mode", "1280x720"],
        ["--json"],
    ]
    receipt = backend.receipts()[0]
    assert receipt["producer"] == {"width": 1280, "height": 720, "refresh": 120}
    assert receipt["verified"] is True


def test_above_stock_pixel_cap_session_is_not_silently_clamped(
    backend: Backend,
) -> None:
    """A lower stock cap request cannot shrink or fake success for a fixed producer."""
    path = backend.root / "state.json"
    path.write_text(
        path.read_text(encoding="utf-8")
        .replace('"width": 1280', '"width": 3840')
        .replace('"height": 720', '"height": 2160'),
        encoding="utf-8",
    )
    before = path.read_bytes()
    adapter = ResolutionAdapter(
        mode=ProducerMode(width=3840, height=2160, refresh=60),
        backend=backend.command,
        environment=backend.environment,
    )
    result = adapter.apply(["--output", "WL-1", "--mode", "1920x1080@60.000000Hz"])
    assert result.returncode == 2
    assert backend.commands() == [["--json"]]
    assert path.read_bytes() == before
    assert not (backend.root / "applied").exists()


@pytest.mark.parametrize("args", [[], ["--json"]])
def test_apply_requires_explicit_operation_and_records_its_refusal(
    backend: Backend, args: list[str]
) -> None:
    """The apply API cannot accidentally report a query as successful mutation."""
    result = backend.adapter().apply(args)
    assert result.returncode == 2
    assert backend.commands() == []
    assert backend.receipts()[0]["returncode"] == 2
