"""Preserve selected application publication cli behavior."""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.publication import cli, operation, records
from batocera_gow.host.publication.policy import validate_receipt
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import sequence
from tests.integration.local.publication.cli_fixtures import (
    owned_github_command,
    registry_process_state,
    smoke_selection,
)
from tests.integration.local.publication.registry_fixtures import (
    DIGEST,
    LATEST,
    RegistryFixture,
)


@pytest.mark.parametrize("retained", [False, True])
@pytest.mark.parametrize(
    ("mode", "github_auth"),
    [
        ("success", False),
        ("alias-failure", False),
        ("dry-run", True),
        ("success", True),
        ("alias-failure", True),
    ],
)
def test_installed_publisher_cli_runs_through_owned_registry_processes(
    worktree_publication: tuple[operation.Publisher, RegistryFixture, Path],
    mode: str,
    *,
    retained: bool,
    github_auth: bool,
) -> None:
    """Exercise actual CLI, process argv and receipts without Docker or registry I/O."""
    publisher, registry, output = worktree_publication
    manifest, selected, index = smoke_selection(
        publisher=publisher, registry=registry, output=output, retained=retained
    )
    previous = (output / "publication-manifest.json").read_bytes() if retained else None
    state_path = registry_process_state(
        registry=registry, manifest=manifest, output=output, mode=mode
    )
    fixture = Path(__file__).with_name("process_fixture.py")
    tools = output / "owned-tools"
    if github_auth and mode != "dry-run":
        owned_github_command(directory=tools, fixture=fixture, state=state_path)
    environment = {
        **os.environ,
        "DOCKER": shlex.join([sys.executable, str(fixture), str(state_path)]),
        "PATH": str(tools),
    }
    command = [
        sys.executable,
        "-m",
        "batocera_gow.host.publication.cli",
        "--project-root",
        str(publisher.paths.root),
        "--working-tree",
    ]
    command.append("--no-chunked")
    command.append("--github-auth" if github_auth else "--no-github-auth")
    if index is not None:
        command.extend(["--build-manifest", str(index)])
    if mode == "dry-run":
        (publisher.paths.root / "src/adapter.py").write_text(
            '"""Edited after the selected build."""\n', encoding="utf-8"
        )
        command.append("--dry-run")
    # Only the installed CLI and maintained owned fixture receive these arguments.
    completed = subprocess.run(  # noqa: S603
        command,
        cwd=publisher.paths.root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == (1 if mode == "alias-failure" else 0), (
        completed.stderr
    )
    final_state = records.read_json(state_path)
    calls = [sequence(call) for call in sequence(final_state["calls"])]
    pushes = [call[-1] for call in calls if call[0] == "push"]
    immutable = REPOSITORY + ":" + str(manifest["local_image"]).split(":", 1)[1]
    credential_paths = sequence(final_state.get("credential_paths", []))
    if github_auth and mode != "dry-run":
        assert credential_paths
        assert all(not Path(str(path)).parent.exists() for path in credential_paths)
    else:
        assert credential_paths == []
        assert not any(call[0] == "gh" for call in calls)
    assert "example-credential" not in completed.stdout + completed.stderr
    if mode == "dry-run":
        assert pushes == []
        assert not (selected / "publication-manifest.json").exists()
        assert all(call[:2] == ["image", "inspect"] for call in calls)
    else:
        receipt = records.read_json(selected / "publication-manifest.json")
        assert receipt["digest"] == DIGEST
        assert receipt["immutable_reference"] == immutable
        assert pushes[:3] == [
            immutable,
            REPOSITORY + ":batocera-v44-v3",
            REPOSITORY + ":batocera-v44",
        ]
        if mode == "success":
            assert pushes[-1] == LATEST
            assert validate_receipt(receipt)["latest_disposition"] == "updated"
        else:
            assert LATEST not in pushes
            assert receipt["status"] == "failed"
            assert receipt["failed_stage"] == REPOSITORY + ":batocera-v44"
    if retained:
        assert (output / "publication-manifest.json").read_bytes() == previous


def test_default_application_cli_requires_retained_layer_archives(
    worktree_publication: tuple[operation.Publisher, RegistryFixture, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Default dry-run refuses a build that can only use the Docker route."""
    publisher, registry, _ = worktree_publication
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "batocera-gow-publish",
            "--dry-run",
            "--working-tree",
            "--project-root",
            str(publisher.paths.root),
        ],
    )
    monkeypatch.setattr(cli, "SystemRunner", lambda _paths, _environment: registry)
    assert cli.main() == 1
    assert "requires a composed build with retained archives" in capsys.readouterr().err
    assert not registry.pushed()
