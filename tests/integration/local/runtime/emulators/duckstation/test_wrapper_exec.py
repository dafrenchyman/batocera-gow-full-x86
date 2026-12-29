"""Preserve post-configgen exec, renderer routing, refusal and private diagnostics."""

import json
import os
import shutil
from pathlib import Path

import pytest

from .wrapper_fixtures import EXECUTABLE_FIXTURES, invoke


@pytest.mark.parametrize("renderer", ["OpenGL", "Vulkan", "Software", "Automatic"])
@pytest.mark.parametrize("debug", ["0", "1"])
def test_wrapper_exec_preserves_pid_environment_and_non_qt_arguments(
    tmp_path: Path,
    renderer: str,
    debug: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exec the stock consumer without changing its parent, loader or media argv."""
    monkeypatch.setenv("GOW_DEBUG", debug)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=" + renderer + "\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "success",
    )
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["parent"] == os.getpid(), "wrapper must exec rather than spawn"
    suffix = ["-batch", "-nogui", "--", "private disc.chd"]
    assert observed["argv"] == (
        ["-visual", "0x125", *suffix] if renderer == "OpenGL" else suffix
    )
    assert observed["path"] == os.environ["PATH"]
    assert observed["loader"] == os.environ.get("LD_LIBRARY_PATH")
    assert witness.exists() is (renderer == "OpenGL")
    assert observed["debug"] == debug
    events = [json.loads(line) for line in result.stderr.splitlines()]
    assert bool(events) is (debug == "1")
    if events:
        assert events[0]["facts"] == {"renderer": renderer, "platform": "unset"}
        assert events[1]["operation"] == "correction"
        assert events[1]["outcome"] == (
            "entered" if renderer == "OpenGL" else "skipped"
        )
        assert events[-1]["operation"] == "exec"
    assert "private disc" not in result.stderr


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_wayland_opengl_never_discovers_an_x11_visual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: str
) -> None:
    """Preserve the stock native Qt route and its generated OpenGL arguments."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "wayland")
    monkeypatch.setenv("GOW_DEBUG", debug)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=OpenGL\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "failure",
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["argv"] == [
        "-batch",
        "-nogui",
        "--",
        "private disc.chd",
    ]
    assert not witness.exists()
    assert bool(result.stderr) is (debug == "1")
    if debug == "1":
        events = [json.loads(line) for line in result.stderr.splitlines()]
        assert events[1]["facts"] == {"reason": "native-wayland"}


@pytest.mark.parametrize(
    "contents",
    [
        "[GPU]\nRenderer=OpenGL\n",
        "[GPU]\n",
        "[GPU]\nRenderer=OpenGL\nRenderer=Vulkan\n",
    ],
)
@pytest.mark.parametrize("debug", ["0", "1"])
def test_wrapper_failure_never_executes_uncorrected_or_falls_back(
    tmp_path: Path,
    contents: str,
    debug: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid settings or failed discovery never reach the stock executable."""
    monkeypatch.setenv("GOW_DEBUG", debug)
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text(contents, encoding="utf-8")
    child = tmp_path / "stock-consumer"
    marker = tmp_path / "launched"
    shutil.copyfile(EXECUTABLE_FIXTURES / "mark_launch.py", child)
    child.chmod(0o755)
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(tmp_path / "discovery"),
        "failure",
    )
    assert result.returncode != 0
    assert not marker.exists()
    assert (
        "No fallback was attempted" in result.stderr
        or "No uncorrected" in result.stderr
    )
    assert "private disc" not in result.stderr
    assert str(settings) not in result.stderr
    events = [
        json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")
    ]
    assert bool(events) is (debug == "1")
    if events:
        assert events[-1]["outcome"] == "refused"
        assert events[-1]["facts"]["reason"] in {"settings", "visual-discovery"}


@pytest.mark.parametrize("debug", [None, "PRIVATE-POLICY"])
def test_wrapper_default_and_malformed_policy_at_real_exec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: str | None
) -> None:
    """Missing policy reaches stock with off; malformed policy never launches."""
    if debug is None:
        monkeypatch.delenv("GOW_DEBUG", raising=False)
    else:
        monkeypatch.setenv("GOW_DEBUG", debug)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "failure",
    )
    if debug is None:
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["debug"] == "0"
        assert result.stderr == ""
    else:
        assert result.returncode == 1
        assert result.stdout == ""
        assert "GOW_DEBUG must be exactly 0 or 1" in result.stderr
        assert "PRIVATE" not in result.stderr
    assert not witness.exists()


def test_wrapper_events_never_echo_unknown_stock_settings_or_platform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unrecognized selections retain stock behavior but become safe categories."""
    monkeypatch.setenv("GOW_DEBUG", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "PRIVATE-PLATFORM")
    monkeypatch.setenv("PRIVATE-ENVIRONMENT", "PRIVATE-VALUE")
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=PRIVATE-RENDERER\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    witness = tmp_path / "discovery"
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(witness),
        "failure",
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["argv"] == [
        "-batch",
        "-nogui",
        "--",
        "private disc.chd",
    ]
    events = [json.loads(line) for line in result.stderr.splitlines()]
    assert events[0]["facts"] == {"renderer": "other", "platform": "other"}
    assert events[1]["facts"] == {"reason": "not-opengl"}
    assert not witness.exists()
    assert "PRIVATE" not in result.stderr
    assert "private disc" not in result.stderr


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("integration", [False, True])
def test_post_configgen_wrapper_refuses_uncontained_writer_before_real_exec(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    debug: str,
    *,
    integration: bool,
) -> None:
    """Only integration refuses an ordinary-disk writer before stock can start."""
    monkeypatch.setenv("GOW_DEBUG", debug)
    if integration:
        monkeypatch.setenv("GOW_NATIVE_RESULTS", "/home/retro/.native-evidence")
    else:
        monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
    (tmp_path / "source-root").mkdir(mode=0o700)
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    result = invoke(
        EXECUTABLE_FIXTURES / "duckstation_launch.py",
        str(settings),
        str(child),
        str(tmp_path / "discovery"),
        "source-quota",
    )
    if integration:
        assert result.returncode != 0
        assert result.stdout == ""
        assert "Source-log containment mount is absent" in result.stderr
        assert list((tmp_path / "source-root").iterdir()) == []
    else:
        assert result.returncode == 0, result.stderr
        observed = json.loads(result.stdout)
        assert observed["parent"] == os.getpid()
        assert observed["argv"] == ["-batch", "-nogui", "--", "private disc.chd"]
        assert observed["debug"] == debug
