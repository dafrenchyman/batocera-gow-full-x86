"""Trusted ordinary deployment commands and private process refusals."""

import re
import subprocess
from typing import NoReturn

from batocera_gow.host.remote_payload.deployment.activity import require_idle
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)


class RemoteError(RuntimeError):
    """A controlled nonsecret operation refusal."""


def fail(message: str) -> NoReturn:
    """Raise a controlled error containing no external process output."""
    raise RemoteError(message)


def capture(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Capture trusted executable argv, never invoking a shell or logging stdin."""
    # Callers select fixed commands and validate image, identity and path arguments.
    return subprocess.run(  # noqa: S603
        args, text=True, capture_output=True, check=False
    )


def command(args: list[str]) -> str:
    """Execute trusted argv without exposing command output on failure."""
    result = capture(args)
    if result.returncode:
        fail("remote process operation failed")
    return result.stdout


def docker(*args: str) -> str:
    """Use existing noninteractive privilege authorization, never install helpers."""
    return command(["sudo", "-n", "docker", *args])


def api(endpoint: str) -> Json:
    """Keep raw Wolf API responses in process memory, never diagnostic records."""
    return decode(
        command(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--max-time",
                "10",
                "--unix-socket",
                "/var/run/wolf/wolf.sock",
                "http://localhost/api/v1/" + endpoint,
            ]
        )
    )


def containers() -> list[dict[str, Json]]:
    """Inspect all containers for activity and owned runner collisions."""
    identifiers = docker("ps", "-aq").split()
    return (
        [record(item) for item in sequence(decode(docker("inspect", *identifiers)))]
        if identifiers
        else []
    )


def idle() -> None:
    """Require no sessions, lobbies, running or paused numeric/UUID app runners."""
    require_idle(api("sessions"), api("lobbies"), containers())


def ui_revision() -> str:
    """Require one identifiable installed Wolf UI revision."""
    identifiers = sorted(set(docker("image", "ls", "--format", "{{.ID}}").split()))
    found: set[str] = set()
    values = (
        sequence(decode(docker("image", "inspect", *identifiers)))
        if identifiers
        else []
    )
    for item in values:
        value = record(item)
        labels = record(record(value.get("Config", {})).get("Labels") or {})
        tags = " ".join(text(tag) for tag in sequence(value.get("RepoTags") or []))
        if (
            "wolf-ui" in tags.lower()
            or "wolf-ui"
            in text(labels.get("org.opencontainers.image.source", "")).lower()
        ):
            revision = text(labels.get("org.opencontainers.image.revision", ""))
            if re.fullmatch("[0-9a-f]{40}", revision):
                found.add(revision)
    if len(found) != 1:
        fail("cannot identify one installed Wolf UI revision")
    return found.pop()
