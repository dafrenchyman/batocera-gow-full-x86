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


@contextmanager
def github_credentials(
    paths: ProjectPaths,
    values: Mapping[str, str],
    run: Callable[[Sequence[str]], subprocess.CompletedProcess[str]],
    *,
    enabled: bool,
) -> Iterator[dict[str, str]]:
    """Yield a private Docker configuration, then delete its credentials.

    Args:
        paths: Validated independent checkout owning temporary credential storage.
        values: Borrowed invocation environment, never modified in place.
        run: Captured, nonsecret-error command boundary for the GitHub CLI.
        enabled: False for dry runs or existing Docker authentication. No GitHub
            commands or credential files are used in that mode.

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
    token = run(["gh", "auth", "token"]).stdout.strip()
    username = run(["gh", "api", "user", "--jq", ".login"]).stdout.strip()
    if (
        not token
        or not username
        or any("\n" in value or "\r" in value for value in (token, username))
    ):
        message = "GitHub CLI returned unusable credentials; check gh auth login."
        raise RegistryAuthenticationError(message)
    encoded = base64.b64encode(f"{username}:{token}".encode()).decode("ascii")
    with tempfile.TemporaryDirectory(prefix="ghcr-auth-", dir=parent) as directory:
        config = Path(directory) / "config.json"
        with open(
            config,
            "x",
            encoding="utf-8",
            opener=lambda path, flags: os.open(path, flags, 0o600),
        ) as stream:
            json.dump({"auths": {"ghcr.io": {"auth": encoded}}}, stream)
        environment["DOCKER"] = shlex.join(
            [*docker_command(values), "--config", directory]
        )
        yield environment
