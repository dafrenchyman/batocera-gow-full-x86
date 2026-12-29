"""Private attribution of actual packaged inspection refusals."""

import json
import os
import shutil
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.public_summary import public_summary
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.native.coordination.tools import install_fixture_tools
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    ("failure", "category"),
    [
        ("uinput", "app-uinput-access"),
        ("native:Native final source is not unique", "native-final-source-not-unique"),
        (
            "native:Native display/input roots are not established",
            "native-roots-not-established",
        ),
        ("native:Native process is outside owned app ancestry", "native-app-ancestry"),
        ("native:Native app retains supplementary root group", "native-root-group"),
        (
            "native:Native application has raw UInput node authority",
            "native-uinput-authority",
        ),
        ("native:Native final event node is absent", "native-final-node-missing"),
        (
            "native:Native compositor has no final input descriptor",
            "native-final-fd-missing",
        ),
        (
            "native:Native display/input root identity changed",
            "native-root-identity-changed",
        ),
        (
            "native:Native display/input roots are no longer live",
            "native-roots-not-live",
        ),
        ("native:Native application identity was not pinned", "native-app-unpinned"),
        (
            "native:Stock service lacks its sole retained creator",
            "native-creator-missing",
        ),
        (
            "native:Non-service native process retained UInput",
            "native-creator-inherited",
        ),
        (
            "native:Native app identity changed during inspection",
            "native-app-identity-changed",
        ),
        (
            "native:Native owned init identity is not established",
            "native-init-identity",
        ),
        (
            "native:Native owned init identity changed during inspection",
            "native-init-changed",
        ),
        ("native:Native owned init source is not established", "native-init-source"),
        (
            "native:Native shortcut creator observation refused",
            "native-shortcut-creator",
        ),
        ("diagnostic", "unknown-diagnostic"),
        ("runtime", "unexpected-exception; RuntimeError"),
        ("unknown-type", "unexpected-exception; Exception"),
        (
            "os",
            "os-error; FileNotFoundError; errno=2",
        ),
    ],
)
def test_packaged_inspection_failure_is_attributed_without_secrets_and_cleans(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    category: str,
) -> None:
    """Execute the delivered helper and wrapper, not an echoed error response."""
    # pragma: allowlist nextline secret
    secret = "synthetic-credential-do-not-persist"  # noqa: S105  # Privacy-test marker.
    package = tmp_path / "batocera_gow/runtime"
    package.mkdir(parents=True)
    (package.parent / "__init__.py").write_text("", encoding="utf-8")
    shutil.copytree(
        str(files("batocera_gow.runtime")),
        package,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    module = package / "diagnostics/input/inspection/package.py"
    monkeypatch.setenv("INSPECTION_PACKAGE_ROOT", str(package.parent))
    launcher = tmp_path / "native_checks.py"
    shutil.copyfile(
        Path(__file__).resolve().parents[5] / "build-assets/runtime/native_checks.py",
        launcher,
    )
    monkeypatch.setenv("INSPECTION_SECRET", secret)
    monkeypatch.setenv("INSPECTION_FAILURE", failure)
    shutil.copyfile(
        Path(__file__).parent / "executable_fixtures/inspection_diagnostics.py", module
    )
    module.chmod(0o400)
    # These executable adapters replace only SSH/Docker transport. Both execute
    # the real delivered programs with stdin intact and no native effects.
    install_fixture_tools(
        tmp_path,
        monkeypatch,
        {
            "ssh": Path(__file__).parents[1]
            / "transport/executable_fixtures/ssh_payload.py",
            "docker": Path(__file__).parent
            / "executable_fixtures/inspection_docker.py",
        },
    )
    container_record = tmp_path / "container.json"
    monkeypatch.setenv("INSPECTION_CONTAINER", str(container_record))
    monkeypatch.setenv("INSPECTION_LAUNCHER", str(launcher))
    helper = files("batocera_gow.host").joinpath("remote_payload/native/request.py")
    transport = SSHTransport(
        SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
    )
    uid, gid = os.getuid() or 1000, os.getgid() or 1000
    state = OwnedState(tmp_path, "e" * 32, "fixture-owner", uid, gid)
    pin = state.allocate()
    container_record.write_text(
        json.dumps(
            [
                {
                    "Id": "e" * 64,
                    "Image": "sha256:" + "a" * 64,
                    "Config": {"Labels": {"io.gow.integration.owner": "fixture-owner"}},
                    "Mounts": [
                        {"Destination": "/home/retro", "Source": str(state.path)}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )

    class InspectionWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return transport.request(
                    {
                        **value,
                        "host_root": str(tmp_path),
                        "case_id": "e" * 32,
                        "token": "fixture-owner",
                        "container_id": "e" * 64,
                        "pin": pin,
                        "uid": uid,
                        "gid": gid,
                    },
                    timeout,
                )
            result = super().request(value, timeout)
            if value.get("action") == "remove_state":
                state.remove(pin)
            return result

    world = InspectionWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert "Packaged inspection failed: " + category in sequence(row["errors"])
    assert row["isolation"] is None
    assert row["report"] is None
    assert "input" not in world.effects
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    assert not state.path.exists()
    assert not world.container
    assert not world.lobby
    output = tmp_path / "output" / ("1" * 32)
    assert secret not in json.dumps(public_summary(report))
    assert all(
        secret.encode() not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )
