"""Retain original preflight failure causes through independent publication."""

import errno
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.cli import main


@pytest.mark.parametrize("debug", [None, "on", "off"])
def test_cli_preflight_retains_original_os_cause_with_effective_debug(
    tmp_path: Path, debug: str | None
) -> None:
    """A real unreadable selected manifest retains errno without exposing its path."""
    missing = tmp_path / "PRIVATE-MANIFEST.json"
    output = tmp_path / "evidence"
    arguments = [
        "run",
        "system",
        "--authorize-native",
        "--ssh-target",
        "fixture",
        "--host-root",
        "/owned",
        "--native-authorized-target",
        "fixture",
        "--native-authorized-root",
        "/owned",
        "--build-manifest",
        str(missing),
        "--output",
        str(output),
    ]
    if debug is not None:
        arguments.extend(["--debug", debug])
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("BATOCERA_GOW_") and key not in ("DOCKER", "GOW_DEBUG")
    }
    environment["GOW_DEBUG"] = "PRIVATE-POLICY"
    result = subprocess.run(  # noqa: S603 - installed command with private synthetic inputs, no target launch.
        [
            sys.executable,
            "-I",
            "-m",
            "batocera_gow.host.native.cli",
            *arguments,
        ],
        env=environment,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "PRIVATE-MANIFEST" not in result.stderr
    assert "PRIVATE-POLICY" not in result.stderr
    public = json.loads(result.stderr)
    assert public["failure"] == {
        "operation": "resolve-native-settings",
        "class": "FileNotFoundError",
        "errno": errno.ENOENT,
    }
    private = json.loads(Path(public["private_failure_context"]).read_bytes())
    failure = private["original_failure"]
    assert failure["class"] == "FileNotFoundError"
    assert failure["errno"] == errno.ENOENT
    assert str(missing) in failure["message"]
    assert failure["operands"]["filename"] == str(missing)
    assert private["effective_debug"] == ("0" if debug == "off" else "1")
    assert private["stage"] == "preparation"
    assert private["last_entered"] == "resolve-native-settings"
    assert private["actions_began"] is False


@pytest.mark.parametrize("independent_available", [True, False])
def test_cli_retains_primary_when_final_context_publication_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    independent_available: bool,
) -> None:
    """Failed final publication retains both causes or truthfully reports no record."""
    original_replace = Artifacts.replace

    def full_destination(self: Artifacts, name: str, data: bytes) -> None:
        if name == "run-context.json" and json.loads(data).get("status") == "failed":
            raise OSError(errno.ENOSPC, "PRIVATE-PUBLICATION")
        original_replace(self, name, data)

    original_mkdtemp = tempfile.mkdtemp

    def independent_root(*, prefix: str, dir: str) -> str:  # noqa: A002 - matches tempfile.mkdtemp's explicit dir keyword.
        assert dir == "/tmp"  # noqa: S108 - verifies the established private emergency-root boundary.
        if not independent_available:
            raise PermissionError(errno.EACCES, "PRIVATE-INDEPENDENT")
        return original_mkdtemp(prefix=prefix, dir=tmp_path)

    monkeypatch.setattr(Artifacts, "replace", full_destination)
    monkeypatch.setattr(tempfile, "mkdtemp", independent_root)
    for key in tuple(os.environ):
        if key.startswith("BATOCERA_GOW_"):
            monkeypatch.delenv(key)
    missing = tmp_path / "PRIVATE-MANIFEST.json"
    result = main(
        [
            "run",
            "system",
            "--authorize-native",
            "--ssh-target",
            "fixture",
            "--host-root",
            "/owned",
            "--native-authorized-target",
            "fixture",
            "--native-authorized-root",
            "/owned",
            "--build-manifest",
            str(missing),
            "--output",
            str(tmp_path / "evidence"),
        ]
    )
    assert result == 2
    console = capsys.readouterr()
    assert console.out == ""
    assert "PRIVATE-" not in console.err
    public = json.loads(console.err)
    assert public["failure"] == {
        "operation": "resolve-native-settings",
        "class": "FileNotFoundError",
        "errno": errno.ENOENT,
    }
    assert public["publication_failures"][0] == {
        "operation": "publish-preparation",
        "class": "OSError",
        "errno": errno.ENOSPC,
    }
    if independent_available:
        path = Path(public["private_failure_context"])
        private = json.loads(path.read_bytes())
        assert private["primary_failure"]["class"] == "FileNotFoundError"
        assert private["primary_failure"]["errno"] == errno.ENOENT
        assert str(missing) in private["primary_failure"]["message"]
        assert private["publication_failure"]["class"] == "OSError"
        assert private["publication_failure"]["errno"] == errno.ENOSPC
        assert (
            private["publication_failure"]["message"]
            == "[Errno 28] PRIVATE-PUBLICATION"
        )
        assert private["last_context"]["status"] == "failed"
        assert private["last_context"]["actions_began"] is False
        assert path.parent.stat().st_mode & 0o777 == 0o700
        assert path.stat().st_mode & 0o777 == 0o600
    else:
        assert "private_failure_context" not in public
        assert public["private_failure_context_unavailable"] is True
        assert public["publication_failures"][1] == {
            "operation": "publish-independent-preparation",
            "class": "PermissionError",
            "errno": errno.EACCES,
        }
