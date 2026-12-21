"""Fixed-session query and apply behavior at real command/filesystem boundaries."""

import base64
import errno
import json
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from batocera_gow.runtime.resolution_adapter import (
    ProducerMode,
    ResolutionAdapter,
    load_producer_mode,
    main,
)
from batocera_gow.runtime.resolution_contract import validate_resolution_operation


@pytest.mark.parametrize("refresh", [60, 120])
def test_producer_requires_actual_positive_integer_metadata(refresh: int) -> None:
    """A fresh producer supplies every value; no query-time defaults exist."""
    mode = ProducerMode.from_environment(
        {
            "GAMESCOPE_WIDTH": "1280",
            "GAMESCOPE_HEIGHT": "720",
            "GAMESCOPE_REFRESH": str(refresh),
        }
    )
    assert (mode.width, mode.height, mode.refresh) == (1280, 720, refresh)


@pytest.mark.parametrize("bad", ["", "0", "-1", "59.94", "nan", "True"])
def test_invalid_producer_rate_is_not_replaced_with_sixty(bad: str) -> None:
    """Malformed or absent producer data cannot become a nominal fallback."""
    with pytest.raises(ValueError):  # noqa: PT011 - Invalid producer data must refuse, regardless of wording.
        ProducerMode.from_environment(
            {
                "GAMESCOPE_WIDTH": "1280",
                "GAMESCOPE_HEIGHT": "720",
                "GAMESCOPE_REFRESH": bad,
            }
        )


def test_missing_producer_metadata_is_an_error() -> None:
    """A missing dimension refuses startup even when the other values exist."""
    with pytest.raises(ValueError):  # noqa: PT011 - Missing producer metadata must refuse, regardless of wording.
        ProducerMode.from_environment(
            {"GAMESCOPE_HEIGHT": "720", "GAMESCOPE_REFRESH": "60"}
        )


@dataclass
class Backend:
    """Own independent command state, environment and evidence for one test."""

    root: Path
    command: Path
    environment: dict[str, str]

    def adapter(self, refresh: int = 60) -> ResolutionAdapter:
        """Assemble the public adapter against the real fixture executable."""
        return ResolutionAdapter(
            mode=ProducerMode(width=1280, height=720, refresh=refresh),
            backend=self.command,
            environment=self.environment,
        )

    def commands(self) -> list[object]:
        """Read actual subprocess requests rather than mock call wiring."""
        path = self.root / "commands.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        ]

    def receipts(self) -> list[dict[str, object]]:
        """Read independent outcomes that survive a stock caller masking errors."""
        return [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((self.root / "receipts").glob("*.json"))
        ]


@pytest.fixture
def backend(tmp_path: Path) -> Backend:
    """Use real process and filesystem boundaries, without a compositor."""
    output = {
        "name": "WL-1",
        "description": "Wayland output 1",
        "make": None,
        "model": None,
        "serial": None,
        "physical_size": {"width": 0, "height": 0},
        "enabled": True,
        "modes": [
            {
                "width": 1280,
                "height": 720,
                "refresh": 0.0,
                "preferred": False,
                "current": True,
            },
            {
                "width": 640,
                "height": 480,
                "refresh": 59.94,
                "preferred": False,
                "current": False,
            },
        ],
        "position": {"x": 0, "y": 0},
        "transform": "normal",
        "scale": 1.0,
        "adaptive_sync": True,
    }
    (tmp_path / "state.json").write_text(json.dumps([output]), encoding="utf-8")
    (tmp_path / "state.txt").write_text(
        'WL-1 "Wayland output 1"\n'
        "  Enabled: yes\n"
        "  Modes:\n"
        "    1280x720 px (current)\n"
        "    640x480 px, 59.940000 Hz\n"
        "  Position: 0,0\n"
        "  Transform: normal\n"
        "  Scale: 1.000000\n"
        "  Adaptive Sync: enabled\n",
        encoding="utf-8",
    )
    executable = tmp_path / "wlr-randr"
    fixture = Path(__file__).with_name("resolution_backend_fixture.py")
    executable.write_text(
        f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
        f'{shlex.quote(str(fixture))} "$@"\n',
        encoding="utf-8",
    )
    executable.chmod(0o700)
    environment = dict(os.environ)
    environment.update(
        TEST_RESOLUTION_BACKEND=str(tmp_path),
        GOW_RESOLUTION_RECEIPT_DIR=str(tmp_path / "receipts"),
        PRIVATE_TEST_SECRET="must-not-appear-in-evidence",  # noqa: S106 - synthetic privacy marker, not a credential.
    )
    return Backend(root=tmp_path, command=executable, environment=environment)


@pytest.mark.parametrize("refresh", [60, 120])
def test_startup_establishes_real_producer_pixels_before_queries(
    backend: Backend, refresh: int
) -> None:
    """Resize the discovered raw0 output, not the nominal producer rate."""
    path = backend.root / "state.json"
    expected = json.loads(path.read_text(encoding="utf-8"))
    expected[0]["name"] = "nested-discovered"
    path.write_text(json.dumps(expected), encoding="utf-8")
    expected[0]["modes"][0].update(width=1920, height=1080)
    (backend.root / "next-state.json").write_text(
        json.dumps(expected), encoding="utf-8"
    )
    adapter = ResolutionAdapter(
        mode=ProducerMode(width=1920, height=1080, refresh=refresh),
        backend=backend.command,
        environment=backend.environment,
    )
    result = adapter.synchronize_startup()
    assert result.returncode == 0
    assert json.loads(path.read_text(encoding="utf-8")) == expected
    assert backend.commands() == [
        ["--json"],
        ["--output", "nested-discovered", "--custom-mode", "1920x1080"],
        ["--json"],
    ]
    assert backend.receipts()[0]["verified"] is True
    actual = json.loads(adapter.query(json_output=True).stdout)
    assert actual[0]["modes"][0]["refresh"] == refresh
    assert json.loads(path.read_text(encoding="utf-8"))[0]["modes"][0]["refresh"] == 0


def test_startup_matching_output_is_independently_verified_without_apply(
    backend: Backend,
) -> None:
    """Already matching real pixels need two reads, not a no-op mutation."""
    path = backend.root / "state.json"
    before = path.read_bytes()
    result = backend.adapter(120).synchronize_startup()
    assert result.returncode == 0
    assert backend.commands() == [["--json"], ["--json"]]
    assert path.read_bytes() == before
    assert not (backend.root / "applied").exists()
    receipt = backend.receipts()[0]
    assert receipt["before"] == receipt["after"]
    assert receipt["verified"] is True
    assert receipt["forwarded"] == []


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


def test_backend_failure_survives_stock_style_success_masking(backend: Backend) -> None:
    """Independent receipt status exposes the backend failure AUTO can hide."""
    backend.environment["TEST_APPLY_EXIT"] = "73"
    before = (backend.root / "state.json").read_bytes()
    result = backend.adapter().execute(
        ["--output", "WL-1", "--on", "--mode", "1280x720@60.000000Hz"]
    )
    assert result.returncode == 73
    assert result.stderr == "real apply failed\n"
    assert (backend.root / "state.json").read_bytes() == before
    assert backend.commands()[-1] == ["--output", "WL-1", "--on", "--mode", "1280x720"]
    receipt = backend.receipts()[0]
    assert receipt["stage"] == "apply"
    assert receipt["returncode"] == 73
    assert receipt["verified"] is False
    assert receipt["backend_calls"] == [
        {"args": ["--json"], "returncode": 0, "stderr": ""},
        {
            "args": ["--output", "WL-1", "--on", "--mode", "1280x720"],
            "returncode": 73,
            "stderr": "real apply failed\n",
        },
    ]


def test_successful_backend_with_changed_state_is_failure(backend: Backend) -> None:
    """A zero backend status cannot conceal a changed position or geometry."""
    before = (backend.root / "state.json").read_text(encoding="utf-8")
    (backend.root / "next-state.json").write_text(
        before.replace('"x": 0', '"x": 10'), encoding="utf-8"
    )
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720"])
    assert result.returncode == 2
    receipt = backend.receipts()[0]
    assert receipt["before"] != receipt["after"]
    assert receipt["verified"] is False
    assert receipt["stage"] == "verify"


@pytest.mark.parametrize("after", [False, True])
def test_query_failure_retains_status_before_or_after_apply(
    backend: Backend, *, after: bool
) -> None:
    """Neither initial nor independent readback failure becomes successful apply."""
    backend.environment["TEST_AFTER_QUERY_EXIT" if after else "TEST_QUERY_EXIT"] = "71"
    result = backend.adapter().execute(["--output", "WL-1", "--on"])
    assert result.returncode == 71
    assert result.stderr == "real query failed\n"
    assert (backend.root / "applied").exists() is after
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


def test_receipts_are_private_unique_and_do_not_capture_environment(
    backend: Backend,
) -> None:
    """Every invocation leaves separate evidence without copying private settings."""
    adapter = backend.adapter()
    assert adapter.query().returncode == 0
    assert adapter.query().returncode == 0
    receipts = list((backend.root / "receipts").glob("*.json"))
    assert len(receipts) == 2
    assert (backend.root / "receipts").stat().st_mode & 0o777 == 0o700
    for path in receipts:
        assert path.stat().st_mode & 0o777 == 0o600
        assert "must-not-appear-in-evidence" not in path.read_text(encoding="utf-8")


def test_nonprivate_receipt_directory_refuses_before_backend(backend: Backend) -> None:
    """A writable shared evidence directory must not weaken outcome attribution."""
    receipt_directory = backend.root / "receipts"
    receipt_directory.mkdir(mode=0o755)
    receipt_directory.chmod(0o755)
    result = backend.adapter().query()
    assert result.returncode == 2
    assert backend.commands() == []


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


def test_missing_executable_is_recorded_without_fake_backend_success(
    backend: Backend,
) -> None:
    """OS-level backend startup failure is a durable command failure."""
    backend.command.unlink()
    result = backend.adapter().query()
    assert result.returncode == 2
    receipt = backend.receipts()[0]
    assert receipt["returncode"] == 2
    assert receipt["stage"] == "query-state"
    assert receipt["verified"] is False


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


def test_mode_file_refuses_symlinks_and_writable_files(tmp_path: Path) -> None:
    """Producer identity cannot come from redirected or writable application state."""
    path = tmp_path / "producer.json"
    path.write_text('{"width":1280,"height":720,"refresh":120}', encoding="utf-8")
    path.chmod(0o666)
    with pytest.raises(ValueError):  # noqa: PT011 - Writable metadata cannot supply producer authority.
        load_producer_mode(path)
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(OSError) as error:  # noqa: PT011 - errno, not platform wording, is the contract.
        load_producer_mode(link)
    assert error.value.errno == errno.ELOOP


def test_application_owned_mode_file_is_not_producer_authority(tmp_path: Path) -> None:
    """Application uid ownership never passes as root startup metadata."""
    path = tmp_path / "producer.json"
    path.write_text('{"width":1280,"height":720,"refresh":120}', encoding="utf-8")
    path.chmod(0o644)
    if os.geteuid() == 0:
        os.chown(path, 1000, -1)
    with pytest.raises(ValueError):  # noqa: PT011 - Application ownership cannot supply producer authority.
        load_producer_mode(path)


@pytest.mark.parametrize("bad", [0, -1, True])
def test_direct_producer_construction_also_requires_positive_integer_hz(
    bad: int,
) -> None:
    """Frozen public configuration has the same invariant at both entry points."""
    with pytest.raises(ValueError):  # noqa: PT011 - Invalid producer data must refuse, regardless of wording.
        ProducerMode(width=1280, height=720, refresh=bad)


@pytest.fixture
def root_owned_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    """Model only unavailable root ownership, keeping real file bytes and modes."""
    original = os.fstat

    def root_stat(descriptor: int) -> os.stat_result:
        info = original(descriptor)
        return os.stat_result(
            (
                info.st_mode,
                info.st_ino,
                info.st_dev,
                info.st_nlink,
                0,
                info.st_gid,
                info.st_size,
                info.st_atime,
                info.st_mtime,
                info.st_ctime,
            )
        )

    monkeypatch.setattr(target=os, name="fstat", value=root_stat)


@pytest.mark.usefixtures("root_owned_metadata")
def test_root_owned_mode_file_is_authority_despite_changed_inherited_metadata(
    backend: Backend,
) -> None:
    """A consumer cannot renegotiate the producer by changing its environment."""
    path = backend.root / "producer.json"
    path.write_text('{"width":1280,"height":720,"refresh":120}', encoding="utf-8")
    path.chmod(0o644)
    backend.environment.update(
        GAMESCOPE_WIDTH="640", GAMESCOPE_HEIGHT="480", GAMESCOPE_REFRESH="30"
    )
    adapter = ResolutionAdapter(
        mode=load_producer_mode(path),
        backend=backend.command,
        environment=backend.environment,
    )
    assert "1280x720 px, 120.000000 Hz (current)" in adapter.query().stdout
    assert backend.receipts()[0]["producer"] == {
        "width": 1280,
        "height": 720,
        "refresh": 120,
    }


@pytest.mark.usefixtures("root_owned_metadata")
@pytest.mark.parametrize(
    "content",
    [
        "{}",
        "[]",
        "not-json",
        '{"width":1280,"height":720,"refresh":0}',
        '{"width":1280,"height":720,"refresh":59.94}',
        '{"width":1280,"height":720,"refresh":true}',
        '{"width":1280,"height":720,"refresh":"120"}',
        '{"width":true,"height":720,"refresh":120}',
        '{"width":1280,"height":-1,"refresh":120}',
    ],
)
def test_root_owned_but_invalid_mode_json_cannot_supply_defaults(
    tmp_path: Path, content: str
) -> None:
    """Root ownership alone does not validate the producer metadata contract."""
    path = tmp_path / "producer.json"
    path.write_text(content, encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(ValueError):  # noqa: PT011 - Invalid metadata cannot supply defaults, regardless of wording.
        load_producer_mode(path)


@pytest.mark.usefixtures("root_owned_metadata")
def test_oversized_mode_file_is_refused_before_reading_payload(tmp_path: Path) -> None:
    """Startup metadata is bounded rather than accepting an arbitrary state dump."""
    path = tmp_path / "producer.json"
    path.write_text(" " * 4097, encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(ValueError):  # noqa: PT011 - Oversized metadata must refuse before payload parsing.
        load_producer_mode(path)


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


def test_symlinked_receipt_directory_is_not_used(backend: Backend) -> None:
    """Independent outcomes cannot be redirected through an application symlink."""
    target = backend.root / "other"
    target.mkdir(mode=0o700)
    (backend.root / "receipts").symlink_to(target, target_is_directory=True)
    result = backend.adapter().query()
    assert result.returncode == 2
    assert list(target.iterdir()) == []
    assert backend.commands() == []


@pytest.mark.parametrize("args", [[], ["--json"]])
def test_apply_requires_explicit_operation_and_records_its_refusal(
    backend: Backend, args: list[str]
) -> None:
    """The apply API cannot accidentally report a query as successful mutation."""
    result = backend.adapter().apply(args)
    assert result.returncode == 2
    assert backend.commands() == []
    assert backend.receipts()[0]["returncode"] == 2


def retained_operation(
    backend: Backend, result: subprocess.CompletedProcess[str]
) -> dict[str, object]:
    """Assemble a saved operation from real adapter child output and receipts."""
    state = json.loads((backend.root / "state.json").read_bytes())
    streams = {
        channel: {
            "bytes_base64": base64.b64encode(
                getattr(result, channel).encode()
            ).decode(),
            "eof": True,
            "overflow": False,
            "read_failed": False,
        }
        for channel in ("stdout", "stderr")
    }
    return {
        "before": state,
        "after": state,
        "receipts": backend.receipts(),
        "commands": [
            {"status": "completed", "returncode": result.returncode, **streams}
        ],
    }


def test_retained_current_selection_requires_independent_real_readback(
    backend: Backend,
) -> None:
    """A genuine same-mode command passes; dropping its readback cannot pass."""
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720@60Hz"])
    observed = retained_operation(backend, result)
    producer = ProducerMode(width=1280, height=720, refresh=60)
    validate_resolution_operation(name="current", observed=observed, producer=producer)
    receipts = observed["receipts"]
    assert isinstance(receipts, list)
    receipts[0]["after"] = None
    with pytest.raises(ValueError, match="readback"):
        validate_resolution_operation(
            name="current", observed=observed, producer=producer
        )


def test_retained_stock_zero_cannot_mask_real_backend_failure(backend: Backend) -> None:
    """Stock-style masking cannot repair the actual backend's exit73 receipt."""
    backend.environment["TEST_APPLY_EXIT"] = "73"
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720@60Hz"])
    observed = retained_operation(backend, result)
    commands = observed["commands"]
    assert isinstance(commands, list)
    commands[0]["returncode"] = 0
    with pytest.raises(ValueError, match="masked"):
        validate_resolution_operation(
            name="current",
            observed=observed,
            producer=ProducerMode(width=1280, height=720, refresh=60),
        )


def test_retained_wrong_rate_needs_prevalidation_not_arbitrary_failure(
    backend: Backend,
) -> None:
    """The real typed refresh refusal passes without a mutation or repair."""
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720@61Hz"])
    observed = retained_operation(backend, result)
    producer = ProducerMode(width=1280, height=720, refresh=60)
    validate_resolution_operation(
        name="wrong-rate", observed=observed, producer=producer
    )
    receipts = observed["receipts"]
    assert isinstance(receipts, list)
    receipts[0]["error"] = "unrelated launcher failure"
    with pytest.raises(ValueError, match="validation refusal"):
        validate_resolution_operation(
            name="wrong-rate", observed=observed, producer=producer
        )


def test_real_query_failure_cannot_pass_as_unfittable_cap(backend: Backend) -> None:
    """A real backend exit73 leaves no mutation but is not the no-fit boundary."""
    backend.environment["TEST_QUERY_EXIT"] = "73"
    result = backend.adapter().query()
    assert result.returncode == 73
    observed = retained_operation(backend, result)
    with pytest.raises(ValueError, match="cap"):
        validate_resolution_operation(
            name="unfittable-cap",
            observed=observed,
            producer=ProducerMode(width=1280, height=720, refresh=60),
        )
    assert backend.commands() == [["--json"]]
    assert not (backend.root / "applied").exists()
