"""Serve owned registry/auth process models for installed publication CLI smokes."""

import base64
import json
import os
import signal
import stat
import sys
import time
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
    if "--format" not in args:
        return (
            0,
            json.dumps(
                [
                    {
                        "Id": image,
                        "Config": {
                            **record(record(state["base_configuration"])["config"]),
                            "ArgsEscaped": False,
                        },
                        "RootFS": {
                            "Layers": record(
                                record(state["base_configuration"])["rootfs"]
                            )["diff_ids"]
                        },
                    }
                ]
            ),
            "",
        )
    replies = {
        "{{.Id}}": image,
        "{{json .Config.Labels}}": json.dumps(
            record(state.get("labels", {})).get(image, {})
        ),
        "{{.Size}}": "123",
    }
    return 0, replies[args[3]], ""


def _manifest_reply(state: dict[str, Json], reference: str) -> tuple[int, str, str]:
    """Resolve modeled tags and exact digests through the same registry state."""
    registry = record(state["registry"])
    digest = registry.get(reference)
    if (
        digest is None
        and "@" in reference
        and reference.split("@", 1)[1] in registry.values()
    ):
        digest = reference.split("@", 1)[1]
    if digest is None:
        return 1, "", "manifest unknown"
    manifest: dict[str, Json] = {"Descriptor": {"digest": digest}}
    if "base_registry_manifest" in state:
        manifest["SchemaV2Manifest"] = state["base_registry_manifest"]
    return 0, json.dumps(manifest), ""


def operate(state: dict[str, Json], args: list[str]) -> tuple[int, str, str]:
    """Model manifest/config/tag state without opening sockets or invoking tools."""
    reference = args[-1]
    registry = record(state["registry"])
    images = record(state["images"])
    if args[:2] == ["manifest", "inspect"]:
        return _manifest_reply(state, reference)
    if args[:2] == ["image", "inspect"]:
        return inspect_image(state, args)
    if args[0] == "pull":
        code, stdout, stderr = 0, "", ""
    elif args[0] == "tag":
        images[reference] = images.get(args[-2], args[-2])
        state["images"] = images
        code, stdout, stderr = 0, "", ""
    elif args[0] == "push":
        if state.get("fail_push") == reference and not state.get("mutate_failed_push"):
            code, stdout, stderr = 1, "", "synthetic push failure"
        else:
            digest = text(state["digest"])
            registry[reference] = digest
            repository = reference.split(":", 1)[0]
            images[repository + "@" + digest] = images[reference]
            state.update(registry=registry, images=images)
            code, stdout, stderr = 0, "", ""
            if state.get("fail_push") == reference:
                code, stdout, stderr = 1, "", "synthetic reply lost after mutation"
    else:
        message = "Unexpected synthetic Docker operation"
        raise ValueError(message)
    return code, stdout, stderr


def checked_credentials(state: dict[str, Json], arguments: list[str]) -> list[str]:
    """Inspect actual temporary credential files without contacting an auth service."""
    if arguments[0] != "--config":
        return arguments
    path = Path(arguments[1]) / "config.json"
    if not path.exists() and state.get("allow_anonymous") is True:
        anonymous = sequence(state.get("anonymous_paths", []))
        anonymous.append(str(path.parent))
        state["anonymous_paths"] = anonymous
        return arguments[2:]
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


def stall_push(path: Path, state: dict[str, Json]) -> int:
    """Model a lost push reply with a detached, TERM-resistant client child."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    read_fd, write_fd = os.pipe()
    descendant = os.fork()
    if descendant == 0:
        os.close(read_fd)
        os.setsid()
        os.write(write_fd, b"1")
        os.close(write_fd)
        time.sleep(8)
        os._exit(0)
    os.close(write_fd)
    os.read(read_fd, 1)
    os.close(read_fd)
    state["stalled_push"] = {
        "uid": os.geteuid(),
        "client": os.getpid(),
        "descendant": descendant,
    }
    path.write_text(json.dumps(state), encoding="utf-8")
    time.sleep(8)
    os.waitpid(descendant, 0)
    return 1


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
    package_request = [
        "gh",
        "api",
        "--method",
        "GET",
        "users/dafrenchyman/packages/container/batocera-gow-stock-base",
    ]
    if state.get("stall_push") is True and arguments[0] == "push":
        operate(state, arguments)
        return stall_push(path, state)
    if arguments == package_request:
        code, stdout, stderr = 0, json.dumps(state["package_metadata"]), ""
    elif arguments[0] == "gh":
        code, stdout, stderr = 0, github(arguments[1:]), ""
    else:
        code, stdout, stderr = operate(state, arguments)
    path.write_text(json.dumps(state), encoding="utf-8")
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
