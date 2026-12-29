#!/usr/bin/env python3
"""External Docker protocol fixture; never emits a passing system-case report."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def refused_probe(home: Path, identifier: str) -> int:
    """Exercise the real maintained refusal before any privileged setup effect."""
    # Only this action imports the project. Ordinary Docker-protocol children
    # remain stdlib-only and never masquerade as a successful installed probe.
    from batocera_gow.runtime.diagnostics.system.probe import run_case  # noqa: PLC0415
    from batocera_gow.runtime.integration_cases import manifest_record  # noqa: PLC0415
    from batocera_gow.runtime.resources import publish_json  # noqa: PLC0415
    from batocera_gow.runtime.selection import LEGACY_SELECTION  # noqa: PLC0415

    evidence = home / ".native-evidence"
    publish_json(
        evidence / "integration-manifest.json", manifest_record(LEGACY_SELECTION)
    )
    return run_case(identifier, LEGACY_SELECTION, evidence)


def _create_container(args: list[str], path: Path) -> None:
    """Persist the exact lower-level create options for later independent reads."""
    mount = args[args.index("--mount") + 1]
    source = mount.split(",src=", 1)[1].split(",dst=", 1)[0]
    entry = args.index("--entrypoint")
    options = dict(zip(args[1:entry:2], args[2:entry:2], strict=True))
    name = args[args.index("--name") + 1]
    labels: dict[str, str] = {}
    for index, argument in enumerate(args[:-1]):
        if argument == "--label":
            label_key, label_value = args[index + 1].split("=", 1)
            labels[label_key] = label_value
    capabilities = [
        args[index + 1]
        for index, argument in enumerate(args[:-1])
        if argument == "--cap-add"
    ]
    user = options["--user"]
    policy = os.environ.get("GOW_SYSTEM_PROTOCOL_POLICY", "")
    if policy == "create:missing-kill":
        capabilities.remove("KILL")
    elif policy == "create:user":
        user = "1000"
    value = {
        "Id": "c" * 64,
        "Name": "/" + name,
        "Image": args[entry + 2],
        "RestartCount": 0,
        "Config": {
            "Labels": labels,
            "User": user,
            "Env": [
                args[index + 1]
                for index, argument in enumerate(args[:-1])
                if argument == "--env"
            ],
            "Entrypoint": ["/usr/bin/python3"],
            "Cmd": args[entry + 3 :],
            "WorkingDir": options["--workdir"],
        },
        "HostConfig": {
            "NetworkMode": "none",
            "Privileged": False,
            "PidMode": "",
            "IpcMode": "private",
            "Devices": [],
            "CapDrop": ["ALL"],
            "CapAdd": capabilities,
            "SecurityOpt": ["no-new-privileges"],
            "Memory": int(options["--memory"]),
            "MemorySwap": int(options["--memory-swap"]),
            "NanoCpus": 2000000000,
            "PidsLimit": int(options["--pids-limit"]),
            "RestartPolicy": {"Name": "no", "MaximumRetryCount": 0},
            "LogConfig": {
                "Type": "json-file",
                "Config": {"max-size": "64k", "max-file": "2"},
            },
            # Docker metadata, not a host temporary-directory allocation.
            "Tmpfs": {
                "/tmp": "rw,exec,nosuid,nodev,size=32m",  # noqa: S108
                "/run": "rw,exec,nosuid,nodev,size=32m",
            },
        },
        "Mounts": [
            {"Type": "bind", "Source": source, "Destination": "/home/retro", "RW": True}
        ],
        "State": {
            "Running": False,
            "Status": "created",
            "ExitCode": 0,
            "StartedAt": "0001-01-01T00:00:00Z",
        },
    }
    path.write_text(json.dumps(value), encoding="utf-8")
    sys.stdout.write("c" * 64 + "\n")


def _list_container(path: Path, args: list[str]) -> None:
    if path.exists():
        value = json.loads(path.read_bytes())
        selected = args[args.index("--filter") + 1] if "--filter" in args else ""
        if (
            not selected
            or selected == "id=" + value["Id"]
            or selected == "name=^" + value["Name"] + "$"
        ):
            sys.stdout.write(value["Id"] + "\n")


def _start_container(root: Path, path: Path) -> None:
    """Run the genuine refusing probe and retain its original separate streams."""
    value = json.loads(path.read_bytes())
    value["State"].update(
        Running=True, Status="running", StartedAt="2026-12-06T09:00:00Z"
    )
    if os.environ.get("GOW_SYSTEM_PROTOCOL_POLICY") == "start:missing-kill":
        value["HostConfig"]["CapAdd"].remove("KILL")
    if os.environ.get("GOW_SYSTEM_PROTOCOL_BODY") == "refusal":
        home = value["Mounts"][0]["Source"]
        environment = {**os.environ, "PUID": str(os.getuid()), "PGID": str(os.getgid())}
        # Qualified interpreter and maintained probe fixture; no shell.
        result = subprocess.run(  # noqa: S603
            [sys.executable, __file__, "probe", home, value["Config"]["Cmd"][2]],
            env=environment,
            capture_output=True,
            timeout=8,
            check=False,
        )
        value["State"].update(
            Running=False, Status="exited", ExitCode=result.returncode
        )
        (root / "console.stdout").write_bytes(result.stdout)
        (root / "console.stderr").write_bytes(result.stderr)
    path.write_text(json.dumps(value), encoding="utf-8")
    sys.stdout.write("c" * 64 + "\n")


def _container_logs(root: Path) -> None:
    if (root / "console.stdout").exists():
        os.write(1, (root / "console.stdout").read_bytes())
        os.write(2, (root / "console.stderr").read_bytes())
    else:
        os.write(1, b"original-system-output\x00\xff\n")
        os.write(2, b"unmatched-system-error\xff\n")


def _docker_action(*, root: Path, path: Path, args: list[str]) -> int:
    """Dispatch modeled Docker state changes without changing their order."""
    if args[0] == "create":
        _create_container(args, path)
    elif args[0] == "ps":
        _list_container(path, args)
    elif args[0] == "inspect":
        sys.stdout.write("[" + path.read_text(encoding="utf-8") + "]\n")
    elif args[0] == "start":
        _start_container(root, path)
    elif args[0] == "stop":
        value = json.loads(path.read_bytes())
        value["State"].update(Running=False, Status="exited", ExitCode=23)
        path.write_text(json.dumps(value), encoding="utf-8")
        sys.stdout.write("c" * 64 + "\n")
    elif args[0] == "logs":
        _container_logs(root)
    elif args[0] == "rm":
        path.unlink()
        sys.stdout.write("c" * 64 + "\n")
    else:
        return 91
    return 0


def main() -> int:
    """Record real query/stop processes and persist only modeled Docker metadata."""
    if sys.argv[1] == "probe":
        return refused_probe(Path(sys.argv[2]), sys.argv[3])
    root = Path(os.environ["GOW_SYSTEM_PROTOCOL_ROOT"])
    path = root / "container.json"
    args = sys.argv[1:]
    with (root / "commands.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(args) + "\n")
    fault = os.environ.get("GOW_SYSTEM_PROTOCOL_FAILURE", "")
    if fault.startswith(args[0] + ":"):
        os.write(1, b"private-system-stdout\x00\xff\n" * 1000)
        os.write(2, b"private-system-stderr\xff\n" * 1000)
        if fault.endswith(":timeout"):
            time.sleep(60)
        return 27
    if args[:2] == ["image", "inspect"]:
        sys.stdout.write((root / "image.json").read_text(encoding="utf-8") + "\n")
        return 0
    return _docker_action(root=root, path=path, args=args)


if __name__ == "__main__":
    raise SystemExit(main())
