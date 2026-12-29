"""Stock-base fixture and behavior contracts."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.cli import verify_base_command
from batocera_gow.host.build import cli as build_module
from batocera_gow.host.build import stock
from batocera_gow.host.build.operation import Build


def test_false_daemon_temporary_claim_is_rejected_by_installed_command(
    tmp_path: Path,
) -> None:
    """An unrelated writable filesystem is not an operator-selectable daemon tmp."""
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    marker = unrelated / "protected"
    marker.write_bytes(b"not daemon storage")
    # Only the installed build CLI and the disposable path reach this child.
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "batocera_gow.host.build.cli",
            "--stock-base",
            "--docker-tmp-directory",
            str(unrelated),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "unrecognized arguments: --docker-tmp-directory" in result.stderr
    assert marker.read_bytes() == b"not daemon storage"


def test_build_cli_defaults_use_each_invocations_current_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Importing the build CLI must not freeze its later default project root."""
    builds: list[Build] = []

    def execute(build: Build) -> str:
        builds.append(build)
        return "fixture:normal"

    monkeypatch.setattr(Build, "execute", execute)
    for name in ("first", "second"):
        root = tmp_path / name
        (root / ".git").mkdir(parents=True)
        monkeypatch.chdir(root)
        assert build_module.main([]) == 0
        built = builds[-1]
        assert built.root == root
        assert built.selection.profile == "batocera-v43.1-generic"
        assert built.working_tree is False
        assert built.input_image is None
        assert capsys.readouterr().out == (
            "Reused verified stock-base preservation proof. Built fixture:normal\n"
        )


def test_build_cli_explicit_base_settings_reach_real_build(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Explicit root, profile, input, environment and base builder win defaults."""
    root = tmp_path / "selected"
    (root / ".git").mkdir(parents=True)
    env_file = tmp_path / "build.env"
    env_file.write_text("DOCKER=fixture-docker --context isolated\n", encoding="utf-8")
    monkeypatch.delenv("DOCKER", raising=False)
    input_image = root / "cache/official.img.gz"
    builds: list[tuple[Build, str]] = []

    def stock_base(build: Build, *, builder: str, assembly: Path | None = None) -> str:
        assert assembly is None
        builds.append((build, builder))
        return "fixture:base"

    monkeypatch.setattr(stock, "stock_base", stock_base)
    assert (
        build_module.main(
            [
                "--project-root",
                str(root),
                "--env-file",
                str(env_file),
                "--profile",
                "batocera-v44-v3",
                "--input-image",
                str(input_image),
                "--stock-base",
                "--builder-image",
                "fixture:builder",
                "--working-tree",
            ]
        )
        == 0
    )
    built, builder = builds[0]
    assert built.root == root
    assert built.selection.profile == "batocera-v44-v3"
    assert built.input_image == input_image
    assert built.working_tree is True
    assert built.docker == ["fixture-docker", "--context", "isolated"]
    assert builder == "fixture:builder"
    assert (
        capsys.readouterr().out == "Verified stock base selected. Built fixture:base\n"
    )


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--stock-base"], "--stock-base requires --builder-image"),
        (
            ["--input-image", "cache/input.img.gz"],
            "--input-image requires --stock-base",
        ),
        (
            ["--stock-base-assembly", "retained"],
            "--stock-base-assembly requires --stock-base",
        ),
    ],
)
def test_build_cli_rejects_unpaired_base_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    message: str,
) -> None:
    """Namespace defaults cannot turn a missing companion flag into permission."""
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        build_module.main(arguments)
    assert error.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    "missing",
    [
        "archive",
        "stock-root",
        "stock-share",
        "reference",
        "share-reference",
        "output",
        "expected-image",
        "expected-layers",
    ],
)
def test_verify_base_cli_requires_every_path_and_identity(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    """None before parsing must not weaken argparse's required flag rejection."""
    values = {
        "archive": str(tmp_path / "saved.tar"),
        "stock-root": str(tmp_path / "stock.tar"),
        "stock-share": str(tmp_path / "share.tar"),
        "reference": str(tmp_path / "stock.json"),
        "share-reference": str(tmp_path / "share.json"),
        "output": str(tmp_path / "verification"),
        "expected-image": "sha256:" + "a" * 64,
        "expected-layers": json.dumps(["sha256:" + "b" * 64]),
    }
    arguments = [
        argument
        for name, value in values.items()
        if name != missing
        for argument in ("--" + name, value)
    ]
    with pytest.raises(SystemExit) as error:
        verify_base_command(arguments)
    assert error.value.code == 2
    assert "--" + missing in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
