"""Stock-base fixture and behavior contracts."""

import subprocess
import sys
from pathlib import Path

import pytest

from tests.integration.builder.stock import fixtures as stock_base_fixtures


@pytest.mark.parametrize("missing", ["builder", "output"])
@pytest.mark.parametrize("inside", [False, True])
def test_stock_fixture_cli_requires_builder_and_output_before_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    missing: str,
    *,
    inside: bool,
) -> None:
    """Even the inside route rejects omitted required inputs without allocation."""
    arguments = ["stock-base-fixture"]
    if missing != "builder":
        arguments.extend(("--builder", "fixture:builder"))
    if missing != "output":
        arguments.extend(("--output", str(tmp_path / "fixture")))
    if inside:
        arguments.append("--inside")
    monkeypatch.setattr(sys, "argv", arguments)
    with pytest.raises(SystemExit) as error:
        stock_base_fixtures.main()
    assert error.value.code == 2
    assert "--" + missing in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("explicit", [False, True])
def test_stock_fixture_cli_resolves_current_root_and_docker_at_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, explicit: bool
) -> None:
    """Fixture setup uses the selected root and actual default or explicit argv."""

    def refuse_docker(arguments: list[str]) -> None:
        raise subprocess.CalledProcessError(returncode=7, cmd=arguments)

    monkeypatch.setattr(stock_base_fixtures, "run", refuse_docker)
    for name in ("first", "second"):
        root = tmp_path / name
        (root / ".git").mkdir(parents=True)
        for directory in ("src", "build-assets", "tests/assets"):
            (root / directory).mkdir(parents=True)
        for filename in (
            "pyproject.toml",
            "uv.lock",
            ".python-version",
            ".dockerignore",
            "LICENSE",
        ):
            (root / filename).write_text("fixture\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path if explicit else root)
        arguments = [
            "stock-base-fixture",
            "--builder",
            "fixture:builder",
            "--output",
            "fixture",
        ]
        if explicit:
            arguments.extend(
                (
                    "--project-root",
                    str(root),
                    "--docker",
                    "custom-docker --context test",
                )
            )
        monkeypatch.setattr(sys, "argv", arguments)
        with pytest.raises(subprocess.CalledProcessError) as error:
            stock_base_fixtures.main()
        command = error.value.cmd
        assert command[:3] == (
            ["custom-docker", "--context", "test"]
            if explicit
            else ["sudo", "-n", "docker"]
        )
        assert command[-6:] == [
            "/fixture.py",
            "--inside",
            "--builder",
            "fixture:builder",
            "--output",
            "/work",
        ]
        assert f"type=bind,src={root / 'fixture'},dst=/work" in command
        assert (root / "fixture").is_dir()


def test_stock_fixture_inside_route_prepares_only_its_explicit_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inside preparation needs neither a checkout nor Docker host setup."""
    output = tmp_path / "inside"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "stock-base-fixture",
            "--inside",
            "--builder",
            "fixture",
            "--output",
            str(output),
        ],
    )
    monkeypatch.setattr(stock_base_fixtures, "prepare", Path.mkdir)
    stock_base_fixtures.main()
    assert output.is_dir()
    assert list(tmp_path.iterdir()) == [output]
