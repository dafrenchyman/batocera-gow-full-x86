"""Pin the configured local Docker endpoint without replacing its authority."""

import json
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from batocera_gow.common.records import NativeError
from batocera_gow.host.native_request import exchange
from batocera_gow.host.output.retention import OutputRetention


def _docker_option(argument: str, arguments: Iterator[str]) -> tuple[str, str] | None:
    kinds = {"--host": "host", "-H": "host", "--context": "context", "-c": "context"}
    if argument in kinds:
        value = next(arguments, None)
        if not value:
            msg = "Docker routing option has no value"
            raise NativeError(msg)
        return kinds[argument], value
    for prefix, kind in (
        ("--host=", "host"),
        ("-H", "host"),
        ("--context=", "context"),
        ("-c", "context"),
    ):
        if argument.startswith(prefix):
            value = argument[len(prefix) :]
            if not value:
                msg = "Docker routing option has no value"
                raise NativeError(msg)
            return kind, value
    return None


def _docker_route(command: Sequence[str]) -> tuple[list[str], str | None, bool]:
    """Separate only Docker's routing options from the existing command prefix."""
    prefix: list[str] = []
    host: str | None = None
    context = False
    arguments = iter(command)
    for argument in arguments:
        option = _docker_option(argument, arguments)
        if option is None:
            prefix.append(argument)
            continue
        kind, value = option
        if kind == "host":
            if host is not None:
                msg = "Multiple Docker hosts are not cleanup authority"
                raise NativeError(msg)
            host = value
        else:
            context = True
    if host is not None and context:
        msg = "Conflicting Docker routing options are not cleanup authority"
        raise NativeError(msg)
    return prefix, host, context


def local_docker_endpoint(
    command: Sequence[str], environment: Mapping[str, str]
) -> str:
    """Resolve the actual configured local endpoint before any cleanup scan.

    Explicit CLI host/context options and Docker's environment precedence are
    honored. A remote context is refused, never replaced by root's default.
    """
    _prefix, explicit_host, explicit_context = _docker_route(command)
    endpoint = (
        explicit_host
        if explicit_host is not None
        else (
            environment.get("DOCKER_HOST")
            if not explicit_context and not environment.get("DOCKER_CONTEXT")
            else None
        )
    )
    if endpoint is None:
        result = exchange(
            command=[
                *command,
                "context",
                "inspect",
                "--format",
                "{{json .Endpoints.docker.Host}}",
            ],
            payload=b"",
            timeout=15.0,
            environment=environment,
            max_response_bytes=1024 * 1024,
        )
        if result.facts.get("returncode") != 0:
            msg = "Configured Docker endpoint visibility is unavailable"
            raise NativeError(msg)
        value: object = json.loads(result.stdout)
        if not isinstance(value, str):
            msg = "Configured Docker endpoint is unresolved"
            raise NativeError(msg)
        endpoint = value
    if not endpoint.startswith("unix:///"):
        msg = "Local cleanup refuses remote Docker endpoints"
        raise NativeError(msg)
    socket = Path(endpoint.removeprefix("unix://")).resolve(strict=True)
    if not socket.is_socket():
        msg = "Local Docker endpoint is not an observed Unix socket"
        raise NativeError(msg)
    return "unix://" + str(socket)


def pinned_output(
    root: Path, command: list[str], environment: Mapping[str, str]
) -> tuple[OutputRetention, str]:
    """Use the same verified Unix endpoint for all local cleanup owners."""
    endpoint = local_docker_endpoint(command, environment)
    prefix, _host, _context = _docker_route(command)
    effective = dict(environment)
    effective.pop("DOCKER_CONTEXT", None)
    effective["DOCKER_HOST"] = endpoint
    output = OutputRetention(
        root=root, docker=[*prefix, "--host", endpoint], environment=effective
    )
    return output, endpoint
