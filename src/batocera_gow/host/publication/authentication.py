"""Scope GitHub CLI credentials to one Docker publication invocation."""

import base64
import json
import os
import shlex
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.common import ProjectPaths, docker_command


class RegistryAuthenticationError(RuntimeError):
    """Refuse unusable credentials without including command output or tokens."""


class GitHubLogin:
    """Owner-held credential shared by Docker and exact scoped token exchange."""

    def __init__(self, encoded: str) -> None:
        """Keep a validated Basic credential out of argv and object repr."""
        self._encoded = encoded

    @property
    def authorization(self) -> str:
        """Supply the credential only to the verified GHCR token endpoint."""
        return "Basic " + self._encoded

    def docker_record(self) -> dict[str, dict[str, dict[str, str]]]:
        """Supply the existing owner-only Docker auth document."""
        return {"auths": {"ghcr.io": {"auth": self._encoded}}}


def github_login(
    run: Callable[[Sequence[str]], subprocess.CompletedProcess[str]],
    *,
    host: str | None = None,
) -> GitHubLogin:
    """Read and validate the configured GitHub CLI identity and credential."""
    hostname = ["--hostname", host] if host is not None else []
    token = run(["gh", "auth", "token", *hostname]).stdout.strip()
    username = run(["gh", "api", "user", "--jq", ".login", *hostname]).stdout.strip()
    if (
        not token
        or not username
        or ":" in username
        or any("\n" in value or "\r" in value for value in (token, username))
    ):
        message = "GitHub CLI returned unusable credentials; check gh auth login."
        raise RegistryAuthenticationError(message)
    return GitHubLogin(base64.b64encode(f"{username}:{token}".encode()).decode("ascii"))


@contextmanager
def github_credentials(
    paths: ProjectPaths,
    values: Mapping[str, str],
    run: Callable[[Sequence[str]], subprocess.CompletedProcess[str]],
    *,
    enabled: bool,
    login: GitHubLogin | None = None,
) -> Iterator[dict[str, str]]:
    """Yield a private Docker configuration, then delete its credentials.

    Args:
        paths: Validated independent checkout owning temporary credential storage.
        values: Borrowed invocation environment, never modified in place.
        run: Captured, nonsecret-error command boundary for the GitHub CLI.
        enabled: False for dry runs or existing Docker authentication. No GitHub
            commands or credential files are used in that mode.
        login: Optional previously admitted identity from the same scoped invocation.

    Raises:
        RegistryAuthenticationError: GitHub returned empty or multiline identity
            or credential output. External command failures retain their caller's
            sanitized exception contract.
    """
    environment = dict(values)
    if not enabled:
        yield environment
        return
    parent = paths.assert_local("output/tmp")
    parent.mkdir(parents=True, exist_ok=True)
    selected = github_login(run) if login is None else login
    with tempfile.TemporaryDirectory(prefix="ghcr-auth-", dir=parent) as directory:
        config = Path(directory) / "config.json"
        with open(
            config,
            "x",
            encoding="utf-8",
            opener=lambda path, flags: os.open(path, flags, 0o600),
        ) as stream:
            json.dump(selected.docker_record(), stream)
        environment["DOCKER"] = shlex.join(
            [*docker_command(values), "--config", directory]
        )
        yield environment


@contextmanager
def anonymous_credentials(
    paths: ProjectPaths,
    values: Mapping[str, str],
) -> Iterator[dict[str, str]]:
    """Isolate anonymous pulls from saved credentials and credential helpers.

    This is effectful temporary storage, never part of read-only preflight.
    Existing Docker credentials and the borrowed environment remain unchanged.
    """
    parent = paths.assert_local("output/tmp")
    parent.mkdir(parents=True, exist_ok=True)
    environment = dict(values)
    with tempfile.TemporaryDirectory(prefix="ghcr-anonymous-", dir=parent) as directory:
        environment["DOCKER"] = shlex.join(
            [*docker_command(values), "--config", directory]
        )
        environment["DOCKER_CONFIG"] = directory
        environment.pop("DOCKER_AUTH_CONFIG", None)
        yield environment
