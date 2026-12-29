"""Exercise private credential-file lifetime without contacting GitHub or Docker."""

import base64
import json
import shlex
import stat
import subprocess
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.authentication import (
    RegistryAuthenticationError,
    github_credentials,
)


@pytest.fixture
def paths(tmp_path: Path) -> ProjectPaths:
    """Own an independent local credential-storage root."""
    (tmp_path / ".git").mkdir()
    return ProjectPaths(tmp_path)


def credentials(
    token: str, username: str
) -> Callable[[Sequence[str]], subprocess.CompletedProcess[str]]:
    """Replace only the external GitHub response, retaining real credential files."""
    responses: dict[tuple[str, ...], str] = {
        ("gh", "auth", "token"): token,
        ("gh", "api", "user", "--jq", ".login"): username,
    }

    def run(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, responses[tuple(args)], "")

    return run


@pytest.mark.parametrize("interrupted", [False, True])
def test_credentials_are_private_and_removed_after_success_or_failure(
    paths: ProjectPaths, *, interrupted: bool
) -> None:
    """A publication failure cannot leave a usable token in shared Docker state."""
    environment = {"DOCKER": "sudo -n docker", "HOME": str(paths.root)}
    original = dict(environment)
    config: Path | None = None
    expectation = (
        pytest.raises(ValueError, match="stop publication")
        if interrupted
        else nullcontext()
    )
    with (
        expectation,
        github_credentials(
            paths,
            environment,
            credentials("example-credential", "example-user"),
            enabled=True,
        ) as scoped,
    ):
        command = shlex.split(scoped["DOCKER"])
        config = Path(command[command.index("--config") + 1]) / "config.json"
        document = json.loads(config.read_text(encoding="utf-8"))
        assert base64.b64decode(document["auths"]["ghcr.io"]["auth"]) == (
            b"example-user:example-credential"
        )
        assert stat.S_IMODE(config.stat().st_mode) == 0o600
        assert stat.S_IMODE(config.parent.stat().st_mode) == 0o700
        assert "example-credential" not in scoped["DOCKER"]
        assert environment == original
        if interrupted:
            message = "stop publication"
            raise ValueError(message)
    assert config is not None
    assert not config.parent.exists()
    assert not (paths.root / "config.json").exists()
    assert environment == original


def test_disabled_authentication_never_requests_or_stores_credentials(
    paths: ProjectPaths,
) -> None:
    """Dry-run authentication must work without a GitHub login or temp directory."""

    def unavailable(_args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        message = "Credential access is forbidden"
        raise AssertionError(message)

    environment = {"DOCKER": "docker", "HOME": str(paths.root)}
    with github_credentials(paths, environment, unavailable, enabled=False) as scoped:
        assert scoped == environment
    assert not (paths.root / "output").exists()


@pytest.mark.parametrize(
    ("token", "username"),
    [
        ("", "example-user"),
        ("example-credential", ""),
        ("example\ncredential", "example-user"),
    ],
)
def test_unusable_github_output_is_refused_without_credential_residue(
    paths: ProjectPaths, token: str, username: str
) -> None:
    """Invalid CLI output is never persisted or echoed into a failure message."""
    with (
        pytest.raises(RegistryAuthenticationError, match="unusable credentials"),
        github_credentials(paths, {}, credentials(token, username), enabled=True),
    ):
        pytest.fail("Unusable credentials were admitted")
    assert not list((paths.root / "output/tmp").iterdir())


def test_credential_storage_cannot_escape_through_a_symlink(
    paths: ProjectPaths, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Refuse an outside credential destination before accessing GitHub."""
    outside = tmp_path_factory.mktemp("outside-credentials")
    (paths.root / "output").mkdir()
    (paths.root / "output/tmp").symlink_to(outside, target_is_directory=True)

    def unavailable(_args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        message = "Credential access preceded destination validation"
        raise AssertionError(message)

    with (
        pytest.raises(ValueError, match="escapes"),
        github_credentials(paths, {}, unavailable, enabled=True),
    ):
        pytest.fail("An outside credential destination was admitted")
    assert not list(outside.iterdir())
