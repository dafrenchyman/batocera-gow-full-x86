"""Stdlib admission for copying one current beta application without side effects."""

import json
import re
import tomllib

from batocera_gow.host.remote_payload.json_data import Json, record, sequence, text

_MAX_IDENTITY_LENGTH = 128
_OVERRIDE_FIELDS = frozenset({"command", "cmd", "entrypoint"})


def _normal_startup(runner: dict[str, Json]) -> None:
    """Require a Docker template that uses the image's default startup."""
    if runner.get("type") != "docker" or runner.get("env") != []:
        message = "beta template requires a Docker runner with empty environment"
        raise ValueError(message)
    base = runner.get("base_create_json", "{}")
    create = record(json.loads(text(base)))
    if any(key.casefold() in _OVERRIDE_FIELDS for key in (*runner, *create)):
        message = "beta template must not override the image startup command"
        raise ValueError(message)
    if any(key.casefold() in {"env", "environment"} for key in create):
        message = "beta template must not override the image environment"
        raise ValueError(message)


def _copy_identities(
    *,
    image: str,
    template_runner: str,
    runner_name: str,
    title: str,
) -> None:
    if re.fullmatch(r"sha256:[0-9a-f]{64}", image) is None:
        message = "beta copy requires an exact local image ID"
        raise ValueError(message)
    if (
        len(runner_name) > _MAX_IDENTITY_LENGTH
        or re.fullmatch(r"WolfBatocera[A-Za-z0-9_]*", runner_name) is None
        or runner_name == template_runner
    ):
        message = (
            "beta copy requires a distinct project runner of at most 128 characters"
        )
        raise ValueError(message)
    if not title.strip() or len(title) > _MAX_IDENTITY_LENGTH:
        message = "beta copy requires a nonblank title of at most 128 characters"
        raise ValueError(message)


def beta_copy_plan(  # One source and four explicit copy identities.
    config: dict[str, Json],
    *,
    image: str,
    template_runner: str,
    runner_name: str,
    title: str,
) -> tuple[int, dict[str, Json]]:
    """Select the sole beta template and return its independently copied app.

    Args:
        config: Parsed Wolf configuration, never modified by this operation.
        image: Exact lowercase local sha256 image ID, not a tag or registry ref.
        template_runner: Runner occurring exactly once globally, in beta.
        runner_name: New distinct WolfBatocera-prefixed ASCII alphanumeric or
            underscore identity, at most 128 characters.
        title: New nonblank application title, at most 128 characters.

    Returns:
        The beta profile index and an app changing only title, runner name and
        runner image. No API ID, home creation or media copying is introduced.

    Raises:
        ValueError: If an identity, template or startup setting is unsafe.
        TypeError: If configuration values have invalid data shapes.
    """
    _copy_identities(
        image=image,
        template_runner=template_runner,
        runner_name=runner_name,
        title=title,
    )
    profiles = [record(item) for item in sequence(config.get("profiles", []))]
    beta = [
        index for index, profile in enumerate(profiles) if profile.get("id") == "beta"
    ]
    if len(beta) != 1:
        message = "expected exactly one beta profile"
        raise ValueError(message)
    templates: list[tuple[int, dict[str, Json]]] = []
    for index, profile in enumerate(profiles):
        for item in sequence(profile.get("apps", [])):
            app = record(item)
            runner = record(app.get("runner", {}))
            if app.get("title") == title or runner.get("name") == runner_name:
                message = "beta copy title or runner is already occupied"
                raise ValueError(message)
            if runner.get("name") == template_runner:
                templates.append((index, app))
    if len(templates) != 1 or templates[0][0] != beta[0]:
        message = "expected one globally unique template runner in beta"
        raise ValueError(message)
    index, copied = templates[0]
    if "id" in copied:
        message = "beta TOML template must not contain an API application ID"
        raise ValueError(message)
    runner = record(copied.get("runner", {}))
    _normal_startup(runner)
    copied["title"] = title
    runner["name"] = runner_name
    runner["image"] = image
    copied["runner"] = runner
    return index, copied


def _same_value(before: Json, after: Json) -> bool:
    """Compare TOML values without treating booleans, integers and floats alike."""
    if type(before) is not type(after):
        return False
    if isinstance(before, dict) and isinstance(after, dict):
        return before.keys() == after.keys() and all(
            _same_value(value, after[key]) for key, value in before.items()
        )
    if isinstance(before, list) and isinstance(after, list):
        return len(before) == len(after) and all(
            _same_value(left, right) for left, right in zip(before, after, strict=True)
        )
    return before == after


def validate_beta_copy(  # noqa: PLR0913  # Both documents and four explicit copy identities.
    before: str,
    after: str,
    *,
    image: str,
    template_runner: str,
    runner_name: str,
    title: str,
) -> dict[str, Json]:
    """Admit only the expected one-app append and return that copied application.

    Args:
        before: Original TOML source used to select the current beta template.
        after: Candidate TOML, permitted to append exactly one app in beta.
        image: Exact local image ID for the new application.
        template_runner: Globally unique current beta template runner.
        runner_name: New project runner identity, bounded to 128 characters.
        title: New nonblank title, bounded to 128 characters.

    Returns:
        The admitted appended application, independently copied from the source.

    Raises:
        ValueError: If TOML, copy admission or any other semantic change is unsafe.
        TypeError: If the documents contain unsupported data shapes.
    """
    expected = record(tomllib.loads(before))
    index, copied = beta_copy_plan(
        config=expected,
        image=image,
        template_runner=template_runner,
        runner_name=runner_name,
        title=title,
    )
    profiles = sequence(expected["profiles"])
    profile = record(profiles[index])
    apps = sequence(profile.get("apps", []))
    apps.append(copied)
    profile["apps"] = apps
    profiles[index] = profile
    expected["profiles"] = profiles
    if not _same_value(expected, record(tomllib.loads(after))):
        message = (
            "beta copy changed configuration beyond the expected application append"
        )
        raise ValueError(message)
    return copied
