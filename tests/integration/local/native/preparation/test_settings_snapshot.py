"""Use one selected settings snapshot at both native assembly boundaries."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.preparation.opening import open_native_session
from batocera_gow.host.settings import HostSettings


@pytest.mark.parametrize("consumer", ["session", "cli"])
@pytest.mark.parametrize("debug", [None, "0", "1", "PRIVATE-POLICY"])
def test_native_consumers_use_selected_file_docker_snapshot(
    built_checkout: tuple[Path, Path, Path],
    tmp_path: Path,
    consumer: str,
    debug: str | None,
) -> None:
    """Selected-file Docker reaches freshness without ambient settings rereads."""
    root, manifest, stage = built_checkout
    marker = tmp_path / "docker-request.json"
    docker = Path(__file__).parent / "executable_fixtures/inspect_docker.py"
    dotenv = tmp_path / "selected.env"
    values = {
        "DOCKER": shlex.join([sys.executable, str(docker), str(marker)]),
        "BATOCERA_GOW_SSH_TARGET": "fixture",
        "BATOCERA_GOW_HOST_ROOT": "/owned",
        "BATOCERA_GOW_BUILD_MANIFEST": str(manifest),
        "BATOCERA_GOW_STOCK_MANIFEST": str(tmp_path / "stock.json"),
        "BATOCERA_GOW_RUNTIME_ROOT": str(stage),
        "BATOCERA_GOW_RENDER_NODE": "/dev/dri/renderD128",
        "BATOCERA_GOW_VIDEO_CAPS": "caps",
        "BATOCERA_GOW_ROMS_ROOT": "/srv/roms",
        "BATOCERA_GOW_BIOS_ROOT": "/srv/bios",
        "BATOCERA_GOW_OUTPUT": str(tmp_path / "private-evidence"),
    }
    if debug is not None:
        values["GOW_DEBUG"] = debug
    dotenv.write_text(
        "".join(f"{name}='{value}'\n" for name, value in values.items()),
        encoding="utf-8",
    )
    if consumer == "session":
        settings = HostSettings.resolve(env_file=dotenv, environ={})
        dotenv.write_text("DOCKER=must-not-reread\n", encoding="utf-8")
        if debug == "PRIVATE-POLICY":
            with (
                pytest.raises(ValueError, match="GOW_DEBUG must be exactly 0 or 1"),
                open_native_session(
                    settings,
                    project_root=root,
                    enabled=True,
                    authorized_target="fixture",
                    authorized_root="/owned",
                    worker_environment={},
                ),
            ):
                pytest.fail("Malformed policy cannot authorize native activity")
            assert not marker.exists()
            return
        with (
            pytest.raises(NativeError, match="explicit batocera-gow-build"),
            open_native_session(
                settings,
                project_root=root,
                enabled=True,
                authorized_target="fixture",
                authorized_root="/owned",
                worker_environment={},
            ),
        ):
            pytest.fail("Invalid local image cannot authorize remote activity")
    else:
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("BATOCERA_GOW_")
            and key not in ("DOCKER", "GOW_DEBUG")
        }
        result = subprocess.run(  # noqa: S603 - installed command with synthetic explicit settings only.
            [
                sys.executable,
                "-I",
                "-m",
                "batocera_gow.host.native.cli",
                "--env-file",
                str(dotenv),
                "--project-root",
                str(root),
                "run",
                "system",
                "--authorize-native",
                "--native-authorized-target",
                "fixture",
                "--native-authorized-root",
                "/owned",
            ],
            env=environment,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        assert result.returncode == 2
        assert result.stdout == ""
        assert "PRIVATE-POLICY" not in result.stderr
        public = json.loads(result.stderr)
        assert public["status"] == "failed"
        assert public["failure"]["operation"] == "verify-selected-build"
        assert public["failure"]["class"] == "NativeError"
        assert public["failure"]["errno"] is None
        context_path = Path(public["private_failure_context"])
        private = json.loads(context_path.read_bytes())
        assert private["original_failure"]["operation"] == "verify-selected-build"
        assert private["original_failure"]["class"] == "NativeError"
        assert "explicit batocera-gow-build" in private["original_failure"]["message"]
        assert private["original_failure"]["errno"] is None
        assert private["stage"] == "preparation"
        assert private["status"] == "failed"
        assert private["actions_began"] is False
        assert private["effective_debug"] == "1"
        assert private["image"] is None
        assert private["build_id"] is None
        assert private["selection"] is None
        assert private["target"] is None
        assert "xenia_sessions" not in private
        assert context_path.parent.stat().st_mode & 0o777 == 0o700
        assert context_path.stat().st_mode & 0o777 == 0o600
        assert "PRIVATE-POLICY" not in json.dumps(private)
    assert json.loads(marker.read_bytes()) == [
        "image",
        "inspect",
        "sha256:" + "a" * 64,
    ]
