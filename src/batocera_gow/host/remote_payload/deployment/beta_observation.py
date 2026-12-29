"""Complete current-beta activity, image and catalogue observations."""

import copy
import re
import time

from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.remote_payload.deployment.activity import (
    ActivityError,
    list_payload,
    require_idle,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import (
    ManagedServiceError,
    capture_fixed,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)

_API_SECONDS = 30
_POLL_SECONDS = 0.25


class BetaActivationError(RuntimeError):
    """A checked copy, original observation or managed activation failed closed."""


class _CataloguePendingError(BetaActivationError):
    """The restarted catalogue has not yet exposed the new app."""


def beta_failure(error: BaseException) -> dict[str, Json]:
    """Keep original private typed/process/storage facts, never a public summary."""
    return {
        "class": type(error).__name__,
        "message": str(error),
        "errno": error.errno if isinstance(error, OSError) else None,
        "facts": record(error.facts)
        if isinstance(error, (ManagedServiceError, StorageAdmissionError))
        else None,
    }


def beta_image_identity(value: dict[str, Json]) -> dict[str, Json]:
    """Keep the complete loaded configuration and ordered RootFS identity."""
    image = text(value.get("Id"))
    config, rootfs = record(value.get("Config")), record(value.get("RootFS"))
    if (
        re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        or value.get("Architecture") != "amd64"
        or value.get("Os") != "linux"
        or rootfs.get("Type") != "layers"
        or not sequence(rootfs.get("Layers"))
        or config.get("Entrypoint")
        != [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ]
        or config.get("Cmd") != ["/opt/gow-full-x86/frontend.sh"]
    ):
        message = "Beta exposure requires the exact ordinary image startup contract"
        raise BetaActivationError(message)
    return {key: value[key] for key in ("Id", "Config", "RootFS", "Architecture", "Os")}


def _beta_activity_list(endpoint: str) -> list[Json]:
    observed = decode(
        capture_fixed(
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
            ],
            timeout=12,
        )
    )
    rows = list_payload(observed, endpoint)
    if (
        isinstance(observed, dict) and observed.get("success", True) is not True
    ) or any(not isinstance(row, dict) for row in rows):
        message = "Unrecognized or failed Wolf activity response"
        raise ActivityError(message)
    return rows


def _beta_runners() -> list[dict[str, Json]]:
    message = "Complete runner activity observation is unavailable"
    identifiers = capture_fixed(
        ["docker", "ps", "-aq", "--no-trunc"], timeout=10
    ).split()
    remaining = set(identifiers)
    if len(remaining) != len(identifiers) or any(
        re.fullmatch(r"[a-f0-9]{64}", value) is None for value in identifiers
    ):
        raise BetaActivationError(message)
    if not identifiers:
        return []
    containers = [
        record(value)
        for value in sequence(
            decode(capture_fixed(["docker", "inspect", *identifiers], timeout=10))
        )
    ]
    for container in containers:
        identifier, name, state = (
            container.get("Id"),
            container.get("Name"),
            container.get("State"),
        )
        if (
            not isinstance(identifier, str)
            or identifier not in remaining
            or not isinstance(name, str)
            or not name.lstrip("/")
            or not isinstance(state, dict)
            or not isinstance(state.get("Running"), bool)
            or not isinstance(state.get("Paused"), bool)
        ):
            raise BetaActivationError(message)
        remaining.remove(identifier)
    if remaining:
        raise BetaActivationError(message)
    return containers


def check_beta_activity(*, allow_session_interruption: bool) -> None:
    """Require complete observations even when busy state is permitted."""
    sessions = _beta_activity_list("sessions")
    lobbies = _beta_activity_list("lobbies")
    containers = _beta_runners()
    if not allow_session_interruption:
        require_idle(sessions, lobbies, containers)


def beta_profiles() -> Json:
    """Query only the selected installation's fixed catalogue socket."""
    return decode(
        capture_fixed(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--max-time",
                "10",
                "--unix-socket",
                "/var/run/wolf/wolf.sock",
                "http://localhost/api/v1/profiles",
            ],
            timeout=12,
        )
    )


def beta_image_references() -> list[Json]:
    """Retain the complete daemon reference catalogue without hashing image bodies."""
    output = capture_fixed(
        [
            "docker",
            "image",
            "ls",
            "--all",
            "--no-trunc",
            "--digests",
            "--format",
            "{{json .}}",
        ],
        timeout=10,
    )
    references: set[tuple[str, str, str, str]] = set()
    for line in output.splitlines():
        value = record(decode(line))
        identifier = text(value.get("ID"))
        if re.fullmatch(r"sha256:[a-f0-9]{64}", identifier) is None:
            message = "Complete protected image references are unavailable"
            raise BetaActivationError(message)
        references.add(
            (
                identifier,
                text(value.get("Repository")),
                text(value.get("Tag")),
                text(value.get("Digest")),
            )
        )
    if not references:
        message = "Complete protected image references are unavailable"
        raise BetaActivationError(message)
    return [list(value) for value in sorted(references)]


def _profile_rows(value: Json) -> list[Json]:
    if isinstance(value, dict) and value.get("success", True) is not True:
        message = "Wolf catalogue observation is not successful"
        raise BetaActivationError(message)
    rows = record(value).get("profiles") if isinstance(value, dict) else value
    return sequence(rows)


def _admit_catalogue(before: Json, after: Json, app: dict[str, Json]) -> str:
    baseline = _profile_rows(before)
    profiles = copy.deepcopy(_profile_rows(after))
    found: list[dict[str, Json]] = []
    wanted = record(app["runner"])
    for index, value in enumerate(profiles):
        profile = record(value)
        retained: list[Json] = []
        for item in sequence(profile.get("apps", [])):
            candidate = record(item)
            runner = record(candidate.get("runner", {}))
            if (
                candidate.get("title") == app["title"]
                or runner.get("name") == wanted["name"]
            ):
                if (
                    profile.get("id") != "beta"
                    or {key: candidate.get(key) for key in app} != app
                ):
                    message = (
                        "Reloaded beta catalogue differs from the exact copied runner"
                    )
                    raise BetaActivationError(message)
                found.append(candidate)
            else:
                retained.append(item)
        if "apps" in profile:
            profile["apps"] = retained
        profiles[index] = profile
    if profiles != baseline or len(found) > 1:
        message = (
            "Reload changed protected profiles or duplicated the new beta identity"
        )
        raise BetaActivationError(message)
    if not found:
        message = "Restarted catalogue has not exposed the new beta entry"
        raise _CataloguePendingError(message)
    identifier = text(found[0].get("id"))
    if not identifier or not identifier.isdecimal():
        message = "Wolf did not derive an observable beta API app identity"
        raise BetaActivationError(message)
    return identifier


def read_beta_catalogue(
    *, app: dict[str, Json], expected_profiles: Json, journal: dict[str, Json]
) -> tuple[Json, str]:
    """Poll the copied app while retaining the first private failure in its journal.

    Args:
        app: Exact admitted beta application to find after the managed restart.
        expected_profiles: Original catalogue whose protected entries must survive.
        journal: Borrowed transaction journal receiving the first observation failure.

    Returns:
        Complete reloaded profiles and the observed decimal application identity.

    Raises:
        BetaActivationError: The catalogue changed beyond the copied application.
        OSError: Catalogue observation remains unavailable at the original deadline.
        ManagedServiceError: The fixed query fails through the deadline.
    """
    deadline = time.monotonic() + _API_SECONDS
    while True:
        try:
            profiles = beta_profiles()
            identifier = _admit_catalogue(expected_profiles, profiles, app)
        except (OSError, ManagedServiceError, _CataloguePendingError) as error:
            journal.setdefault("first_catalogue_failure", beta_failure(error))
            if time.monotonic() >= deadline:
                raise
            time.sleep(min(_POLL_SECONDS, deadline - time.monotonic()))
        else:
            return profiles, identifier
