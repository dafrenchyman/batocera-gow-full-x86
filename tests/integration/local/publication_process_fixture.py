"""Serve owned registry/auth process models for installed publication CLI smokes."""

import base64
import json
import stat
import sys
from pathlib import Path

from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)


def inspect_image(state: dict[str, Json], args: list[str]) -> tuple[int, str, str]:
    """Return the requested synthetic config field."""
    image = text(record(state["images"])[args[-1]])
    replies = {
        "{{.Id}}": image,
        "{{json .Config.Labels}}": json.dumps(record(state["labels"])[image]),
        "{{.Size}}": "123",
    }
    return 0, replies[args[3]], ""


def operate(state: dict[str, Json], args: list[str]) -> tuple[int, str, str]:
    """Model manifest/config/tag state without opening sockets or invoking tools."""
    reference = args[-1]
    registry = record(state["registry"])
    images = record(state["images"])
    if args[:2] == ["manifest", "inspect"]:
        if reference not in registry:
            return 1, "", "manifest unknown"
        return 0, json.dumps({"Descriptor": {"digest": registry[reference]}}), ""
    if args[:2] == ["image", "inspect"]:
        return inspect_image(state, args)
    if args[0] == "pull":
        code, stdout, stderr = 0, "", ""
    elif args[0] == "tag":
        images[reference] = images.get(args[-2], args[-2])
        state["images"] = images
        code, stdout, stderr = 0, "", ""
    elif args[0] == "push":
        if state.get("fail_push") == reference:
            code, stdout, stderr = 1, "", "synthetic push failure"
        else:
            digest = text(state["digest"])
            registry[reference] = digest
            repository = reference.split(":", 1)[0]
            images[repository + "@" + digest] = images[reference]
            state.update(registry=registry, images=images)
            code, stdout, stderr = 0, "", ""
    else:
        message = "Unexpected synthetic Docker operation"
        raise ValueError(message)
    return code, stdout, stderr


def checked_credentials(state: dict[str, Json], arguments: list[str]) -> list[str]:
    """Inspect actual temporary credential files without contacting an auth service."""
    if arguments[0] != "--config":
        return arguments
    path = Path(arguments[1]) / "config.json"
    document = record(decode(path.read_text(encoding="utf-8")))
    authorization = record(record(document["auths"])["ghcr.io"])
    valid = (
        base64.b64decode(text(authorization["auth"]), validate=True)
        == b"example-user:example-credential"
        and stat.S_IMODE(path.stat().st_mode) == 0o600
        and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    )
    if not valid:
        message = "Invalid owned fixture credential file"
        raise ValueError(message)
    paths = sequence(state.get("credential_paths", []))
    paths.append(str(path))
    state["credential_paths"] = paths
    return arguments[2:]


def github(arguments: list[str]) -> str:
    """Return only synthetic identity/token data for the two expected owned calls."""
    replies: dict[tuple[str, ...], str] = {
        ("auth", "token"): "example-credential",
        ("api", "user", "--jq", ".login"): "example-user",
    }
    if tuple(arguments) not in replies:
        message = "Unexpected synthetic GitHub operation"
        raise ValueError(message)
    return replies[tuple(arguments)]


def main() -> int:
    """Read one owned model, record the actual argv, and return simulated output."""
    path = Path(sys.argv[1])
    state = record(decode(path.read_text(encoding="utf-8")))
    arguments = sys.argv[2:]
    argv = sequence(state.get("argv", []))
    argv.append(sequence(arguments))
    state["argv"] = argv
    arguments = checked_credentials(state, arguments)
    calls = sequence(state.get("calls", []))
    calls.append(sequence(arguments))
    state["calls"] = calls
    code, stdout, stderr = (
        (0, github(arguments[1:]), "")
        if arguments[0] == "gh"
        else operate(state, arguments)
    )
    path.write_text(json.dumps(state), encoding="utf-8")
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
