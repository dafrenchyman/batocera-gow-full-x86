"""Exercise Winebus readiness through real bounded Wine-like child processes."""

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from batocera_gow.runtime.xenia_wrapper import ReadinessError, WinebusReadiness
from tests.integration.local.xenia_executable_fixtures.wine64 import initialize

FIXTURES = Path(__file__).with_name("xenia_executable_fixtures")


@pytest.mark.parametrize(
    ("profile", "wine", "launcher"),
    [
        (
            "batocera-v43.1-generic",
            "/usr/wine/wine-proton/bin/wine64",
            "/usr/bin/emulatorlauncher",
        ),
        (
            "batocera-v44-v3",
            "/usr/wine/wine-proton/bin/wine",
            "/usr/bin/batocera-launch",
        ),
    ],
)
def test_selected_stock_wine_and_launcher_contract(
    profile: str, wine: str, launcher: str
) -> None:
    """Keep the inspected Wine layout tied to release, not executable guessing."""
    stock = StockContract(profile_selection(profile))
    assert stock.wine == wine
    assert stock.launcher == launcher


@pytest.fixture
def wine(tmp_path: Path) -> Path:
    """Provide an executable process fixture, never generated Python source."""
    executable = tmp_path / "wine/bin/wine64"
    executable.parent.mkdir(parents=True)
    reference = tmp_path / "wine/share/wine/wine.inf"
    reference.parent.mkdir(parents=True)
    reference.write_text("Wine INF fixture\n", encoding="utf-8")
    os.utime(reference, (1700000000, 1700000000))
    shutil.copyfile(FIXTURES / "wine64.py", executable)
    executable.chmod(0o755)
    shutil.copyfile(executable, executable.with_name("wineserver"))
    executable.with_name("wineserver").chmod(0o755)
    return executable


@pytest.fixture
def environment(tmp_path: Path) -> dict[str, str]:
    """Keep inherited graphics configuration and Wine diagnostics private."""
    return {
        **os.environ,
        "XENIA_FIXTURE_HISTORY": str(tmp_path / "history.jsonl"),
        "LD_LIBRARY_PATH": "/fixture/graphics:/fixture/wine",
        "WINEDLLOVERRIDES": "dxgi=n,b",
    }


def history(environment: dict[str, str]) -> list[dict[str, object]]:
    """Read externally observed commands, not an internal collaborator mock."""
    path = Path(environment["XENIA_FIXTURE_HISTORY"])
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_healthy_prefix_queries_live_state_without_update(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
) -> None:
    """Preserve initialized state without relying on a project receipt or controller."""
    prefix = tmp_path / "xbox360"
    initialize(prefix, "")
    before = (prefix / "system.reg").stat()
    assert WinebusReadiness(prefix, wine, environment).ensure_ready() == "ready"
    assert ["wineboot.exe", "--update"] not in [
        row["argv"] for row in history(environment)
    ]
    assert (prefix / "system.reg").stat().st_mtime_ns == before.st_mtime_ns
    assert not (prefix / ".gow-winebus-initializing").exists()


@pytest.mark.parametrize("fault", ["missing-service", "missing-root", "missing-driver"])
def test_incomplete_existing_prefix_is_refused_without_update(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    fault: str,
) -> None:
    """A current Wine update marker cannot authorize an incomplete prefix."""
    prefix = tmp_path / "xbox360"
    initialize(prefix, fault)
    with pytest.raises(ReadinessError):
        WinebusReadiness(prefix, wine, environment).ensure_ready()
    assert ["wineboot.exe", "--update"] not in [
        row["argv"] for row in history(environment)
    ]
    assert (prefix / ".update-timestamp").read_text(encoding="utf-8") == "1700000000\n"


@pytest.mark.parametrize(
    "change",
    [
        (
            r"HKLM\System\CurrentControlSet\Services\winebus",
            "Type",
            ["REG_DWORD", "0x10"],
        ),
        (
            r"HKLM\System\CurrentControlSet\Services\winebus",
            "Start",
            ["REG_DWORD", "0x4"],
        ),
        (
            r"HKLM\System\CurrentControlSet\Services\winebus",
            "ImagePath",
            ["REG_EXPAND_SZ", r"C:\windows\system32\unrelated.sys"],
        ),
        (
            r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS",
            "Service",
            ["REG_SZ", "unrelated"],
        ),
        (
            r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS",
            "ClassGUID",
            ["REG_SZ", "{00000000-0000-0000-0000-000000000000}"],
        ),
        (
            r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS",
            "Driver",
            ["REG_SZ", r"{4D36E97D-E325-11CE-BFC1-08002BE10318}\9999"],
        ),
        (
            (
                r"HKLM\System\CurrentControlSet\Control\Class"
                r"\{4D36E97D-E325-11CE-BFC1-08002BE10318}\0042"
            ),
            "InfPath",
            ["REG_SZ", "unrelated.inf"],
        ),
    ],
)
def test_broken_live_associations_cannot_pass_structural_readiness(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    change: tuple[str, str, list[str]],
) -> None:
    """Reject service/device keys associated with a different or absent driver."""
    prefix = tmp_path / "xbox360"
    initialize(prefix, "")
    registry = prefix / "fixture-registry.json"
    key, name, value = change
    state = json.loads(registry.read_text(encoding="utf-8"))
    state[key][name] = value
    registry.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(ReadinessError):
        WinebusReadiness(prefix, wine, environment).ensure_ready()


def test_absent_prefix_initializes_once_then_checks_under_normal_policy(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
) -> None:
    """Skip Mono only for setup; live queries must pass normal launch policy."""
    prefix = tmp_path / "xbox360"
    borrowed = dict(environment)
    checker = WinebusReadiness(prefix, wine, environment)
    assert checker.ensure_ready() == "initialized"
    assert checker.ensure_ready() == "ready"
    assert environment == borrowed
    operations = history(environment)
    assert operations[0]["argv"] == ["wineboot.exe", "--update"]
    assert sum(row["argv"] == ["wineboot.exe", "--update"] for row in operations) == 1


@pytest.mark.parametrize(
    "fault",
    [
        "failed-setup",
        "failed-after-setup",
        "slow-setup",
        "missing-service",
        "normal-policy-failure",
    ],
)
def test_failed_first_use_is_preserved_and_never_retried_as_ready(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    fault: str,
) -> None:
    """Preserve failed setup even when it already wrote complete registry state."""
    prefix = tmp_path / "xbox360"
    environment["XENIA_FIXTURE_FAULT"] = fault
    with pytest.raises(ReadinessError) as failure:
        WinebusReadiness(
            prefix,
            wine,
            environment,
            command_timeout=0.5 if fault == "slow-setup" else 5,
        ).ensure_ready()
    assert "PRIVATE" not in str(failure.value)
    assert prefix.is_dir()
    operations = history(environment)
    environment.pop("XENIA_FIXTURE_FAULT")
    with pytest.raises(ReadinessError, match="unfinished first-use"):
        WinebusReadiness(prefix, wine, environment).ensure_ready()
    assert history(environment) == operations


@pytest.mark.parametrize("fault", ["slow-query", "noisy-query", "held-output"])
def test_live_query_duration_and_output_are_bounded(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    fault: str,
) -> None:
    """Bound unresponsive/noisy children without retaining private diagnostics."""
    prefix = tmp_path / "xbox360"
    initialize(prefix, "")
    environment["XENIA_FIXTURE_FAULT"] = fault
    with pytest.raises(ReadinessError) as failure:
        WinebusReadiness(
            prefix,
            wine,
            environment,
            command_timeout=0.5,
        ).ensure_ready()
    assert "PRIVATE" not in str(failure.value)
    assert len(str(failure.value)) < 150


def test_existing_empty_directory_and_prefix_symlink_are_not_initialized(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
) -> None:
    """Refuse final prefix links and preserve existing empty directories."""
    target = tmp_path / "operator"
    target.mkdir()
    prefix = tmp_path / "xbox360"
    prefix.symlink_to(target, target_is_directory=True)
    with pytest.raises(ReadinessError, match="not a link"):
        WinebusReadiness(prefix, wine, environment).ensure_ready()
    prefix.unlink()
    prefix.mkdir()
    with pytest.raises(ReadinessError):
        WinebusReadiness(prefix, wine, environment).ensure_ready()
    assert history(environment) == []
    assert list(target.iterdir()) == []
    assert list(prefix.iterdir()) == []


def invoke_launcher(
    prefix: Path,
    wine: Path,
    environment: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    """Run the maintained main-entrypoint fixture with a real stock-like exec target."""
    return subprocess.run(  # noqa: S603 - Checked executable fixtures and owned prefix.
        [
            sys.executable,
            str(FIXTURES / "launch.py"),
            str(prefix),
            str(wine),
            str(FIXTURES / "stock_launcher.py"),
            "-system",
            "xbox360",
            "-rom",
            "private game with spaces.iso",
            "-p1index",
            "0",
        ],
        env={**environment, "XENIA_FIXTURE_LAUNCHED": str(prefix.parent / "launched")},
        text=True,
        capture_output=True,
        check=False,
        timeout=10,
    )


@pytest.mark.parametrize("fault", ["missing-service", "missing-root", "missing-driver"])
@pytest.mark.parametrize("debug", ["0", "1"])
def test_main_blocks_stock_launcher_when_existing_prefix_is_not_ready(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    fault: str,
    debug: str,
) -> None:
    """Refuse stock configgen when Winebus setup is incomplete."""
    environment["GOW_DEBUG"] = debug
    prefix = tmp_path / "xbox360"
    initialize(prefix, fault)
    result = invoke_launcher(prefix, wine, environment)
    assert result.returncode == 1
    assert not (prefix.parent / "launched").exists()
    assert "Xenia Winebus readiness:" in result.stderr
    assert "private game" not in result.stderr
    assert str(prefix) not in result.stderr
    events = [
        json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")
    ]
    assert bool(events) is (debug == "1")
    if events:
        assert events[-1]["outcome"] == "refused"
        assert (
            events[-1]["operation"]
            == {
                "missing-driver": "files",
                "missing-service": "service",
                "missing-root": "root",
            }[fault]
        )


@pytest.mark.parametrize("debug", ["0", "1"])
def test_ready_main_execs_stock_with_original_arguments_and_environment(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    debug: str,
) -> None:
    """The private Wine-query policy must not escape into stock generation."""
    environment["GOW_DEBUG"] = debug
    prefix = tmp_path / "xbox360"
    initialize(prefix, "")
    result = invoke_launcher(prefix, wine, environment)
    assert result.returncode == 0
    observed = json.loads((prefix.parent / "launched").read_text(encoding="utf-8"))
    assert observed == {
        "arguments": [
            "-system",
            "xbox360",
            "-rom",
            "private game with spaces.iso",
            "-p1index",
            "0",
        ],
        "preload": environment.get("LD_PRELOAD"),
        "libraries": "/fixture/graphics:/fixture/wine",
        "dll_policy": "dxgi=n,b",
        "debug": debug,
    }
    events = [json.loads(line) for line in result.stderr.splitlines()]
    assert bool(events) is (debug == "1")
    if events:
        assert any(
            row["operation"] == "ready" and row["outcome"] == "ready" for row in events
        )
    assert all(row["debug"] == debug for row in history(environment))
    assert "private game" not in result.stderr
    assert str(prefix) not in result.stderr


@pytest.mark.parametrize("debug", [None, "PRIVATE-POLICY"])
def test_main_default_and_malformed_policy_before_wine(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    debug: str | None,
) -> None:
    """Malformed policy neither initializes nor queries; absence reaches off exec."""
    if debug is None:
        environment.pop("GOW_DEBUG", None)
    else:
        environment["GOW_DEBUG"] = debug
    prefix = tmp_path / "xbox360"
    if debug is None:
        initialize(prefix, "")
    result = invoke_launcher(prefix, wine, environment)
    if debug is None:
        assert result.returncode == 0, result.stderr
        observed = json.loads((prefix.parent / "launched").read_text(encoding="utf-8"))
        assert observed["debug"] == "0"
        assert all(row["debug"] == "0" for row in history(environment))
        assert result.stderr == ""
    else:
        assert result.returncode == 1
        assert "GOW_DEBUG must be exactly 0 or 1" in result.stderr
        assert "PRIVATE" not in result.stderr
        assert not prefix.exists()
        assert not (prefix.parent / "launched").exists()
        assert history(environment) == []


def test_concurrent_first_launches_initialize_one_prefix_only_once(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
) -> None:
    """Two callers serialize first-use setup and both see validated live readiness."""
    prefix = tmp_path / "xbox360"
    environment["XENIA_FIXTURE_FAULT"] = "delayed-setup"
    first = WinebusReadiness(prefix, wine, environment, command_timeout=5)
    second = WinebusReadiness(prefix, wine, environment, command_timeout=5)
    with ThreadPoolExecutor(max_workers=2) as callers:
        results = [
            callers.submit(first.ensure_ready),
            callers.submit(second.ensure_ready),
        ]
        assert sorted(result.result(timeout=10) for result in results) == [
            "initialized",
            "ready",
        ]
    assert (
        sum(row["argv"] == ["wineboot.exe", "--update"] for row in history(environment))
        == 1
    )


def test_parent_userdata_link_is_supported_without_accepting_a_prefix_link(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
) -> None:
    """The installed userdata link is valid; only the final prefix must be unlinked."""
    userdata = tmp_path / "home/userdata"
    userdata.mkdir(parents=True)
    link = tmp_path / "userdata"
    link.symlink_to(userdata, target_is_directory=True)
    prefix = link / "system/wine-bottles/xbox360"
    assert WinebusReadiness(prefix, wine, environment).ensure_ready() == "initialized"
    assert not prefix.is_symlink()
    assert (userdata / "system/wine-bottles/xbox360").is_dir()


def test_unreadable_expected_driver_refuses_launch_without_running_wine(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
) -> None:
    """Require the registered driver's bytes to be readable before running Wine."""
    prefix = tmp_path / "xbox360"
    initialize(prefix, "")
    driver = prefix / "drive_c/windows/system32/drivers/winebus.sys"
    driver.chmod(0o000)
    try:
        with pytest.raises(ReadinessError, match="unreadable"):
            WinebusReadiness(prefix, wine, environment).ensure_ready()
    finally:
        driver.chmod(0o600)
    assert history(environment) == []


@pytest.mark.parametrize(
    "marker",
    [None, "1699999999\n", "disable\n", "1700000000junk", "9" * 101],
)
def test_existing_incompatible_update_state_refuses_before_wine_can_initialize(
    tmp_path: Path,
    wine: Path,
    environment: dict[str, str],
    marker: str | None,
) -> None:
    """Refuse stale update state without querying or silently initializing Wine."""
    prefix = tmp_path / "xbox360"
    initialize(prefix, "")
    stamp = prefix / ".update-timestamp"
    if marker is None:
        stamp.unlink()
    else:
        stamp.write_text(marker, encoding="utf-8")
    before = (prefix / "system.reg").read_bytes()
    with pytest.raises(ReadinessError, match="update"):
        WinebusReadiness(prefix, wine, environment).ensure_ready()
    assert history(environment) == []
    assert (prefix / "system.reg").read_bytes() == before
    if marker is None:
        assert not stamp.exists()
    else:
        assert stamp.read_text(encoding="utf-8") == marker
