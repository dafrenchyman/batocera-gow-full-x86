#!/usr/bin/env python3
"""Real adversarial pipes and owned Docker identities for parent remote tests."""

import json
import os
import shlex
import sys
import time
from pathlib import Path

from batocera_gow.host.qualification.parent import native
from batocera_gow.host.qualification.parent import remote as parent_remote


def pipes(action: str) -> int:
    """Emit unmatched binary bytes before a real exit, timeout or pipe overflow."""
    sys.stdout.buffer.write(b'{"payload":"received"}\n')
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(b"private-unmatched\x00\xff\n")
    sys.stderr.buffer.flush()
    if action == "fail":
        return 23
    if action == "closed-pipes":
        os.close(1)
        os.close(2)
        time.sleep(10)
    elif action == "open-pipes":
        time.sleep(10)
    elif action == "overflow":
        for _index in range(256):
            sys.stdout.buffer.write(b"x" * 65536)
        sys.stdout.buffer.flush()
    elif action == "adopted-child":
        if os.fork() == 0:
            os.setsid()
            Path(sys.argv[2]).write_text(str(os.getpid()), encoding="utf-8")
            time.sleep(10)
            os._exit(0)
        while not Path(sys.argv[2]).is_file():
            time.sleep(0.001)
    return 0


def _run_driver(*, arguments: list[str], state: Path, mode: str) -> int:
    """Persist the owned driver proof before producing its adversarial streams."""
    name = arguments[arguments.index("--name") + 1]
    image = arguments[arguments.index("--image") + 1]
    proof = Path(arguments[arguments.index("--proof") + 1])
    owner = name.removeprefix("gow-parent-pytest-")
    limits = {
        "Memory": 4294967296,
        "MemorySwap": 4294967296,
        "NanoCpus": 2000000000,
        "PidsLimit": 512,
    }
    owned_root = arguments[arguments.index("--workdir") + 1]
    proof.write_text(
        json.dumps(
            {
                "name": name,
                "image": image,
                "owner": owner,
                "role": "driver",
                "container": "c" * 64,
                "pid": os.getpid(),
                "docker": limits,
                "kernel": {
                    "cgroup": "0::/",
                    "memory.max": "4294967296",
                    "memory.swap.max": "0",
                    "cpu.max": "200000 100000",
                    "pids.max": "512",
                },
            }
        ),
        encoding="utf-8",
    )
    state.write_text(
        json.dumps(
            {
                "Id": "c" * 64,
                "Name": "/" + name,
                "Image": image,
                "Config": {"Labels": {"io.gow.parent-input.owner": owner}},
                "HostConfig": limits,
                "State": {"Running": True, "Pid": os.getpid()},
                "Mounts": [{"Type": "bind", "Source": owned_root}],
            }
        ),
        encoding="utf-8",
    )
    (proof.parent / "parent-input.xml").write_bytes(b'<testsuites tests="1"/>')
    case = proof.parent / "cases" / "case"
    case.mkdir(parents=True)
    (case / "candidate.json").write_text("{}", encoding="utf-8")
    for role in ("producer", "consumer"):
        (case / (role + "-cleanup.json")).write_text(
            json.dumps(
                {
                    "name": "gow-parent-" + role + "-" + owner,
                    "absent": True,
                    "returncode": 0,
                }
            ),
            encoding="utf-8",
        )
    if mode == "collision":
        (proof.parent / "pytest.stdout").write_bytes(b"existing-private-proof")
    if mode == "overflow":
        return pipes("overflow")
    return pipes("normal")


def _inspect_driver(*, state: Path, mode: str, identifier: str) -> None:
    """Return the independently persisted identity with the requested damage."""
    value = json.loads(state.read_bytes())
    if mode == "wrong-image":
        value["Image"] = "sha256:" + "b" * 64
    elif mode == "wrong-label":
        value["Config"]["Labels"]["io.gow.parent-input.owner"] = "e" * 32
    elif mode == "wrong-name":
        value["Name"] = "/foreign-driver"
    elif mode == "replaced" and identifier == "c" * 64:
        value["Id"] = "d" * 64
    sys.stdout.write(json.dumps([value]) + "\n")


def _stop_driver(*, arguments: list[str], state: Path, mode: str) -> int:
    """Retain late consumer bytes before removing only the admitted driver."""
    if mode == "orphan":
        return 45
    if arguments[-1] != "c" * 64:
        return 97
    if mode in ("late-evidence", "late-overflow"):
        owned_root = Path(json.loads(state.read_bytes())["Mounts"][0]["Source"])
        case = owned_root / "evidence/cases/case"
        (case / "consumer.stdout").write_bytes(b"after-consumer-exit\x00\xff\n")
        (case / "consumer.stderr").write_bytes(
            b"x" * 8192 if mode == "late-overflow" else b"late-unmatched-error\xff\n"
        )
        (case / "consumer-cleanup.json").write_text(
            json.dumps({"absent": True, "returncode": 0, "finalizer": "settled"}),
            encoding="utf-8",
        )
    state.unlink()
    return 0


def docker(arguments: list[str]) -> int:
    """Model external Docker effects as independently readable filesystem state."""
    root = Path(os.environ["PARENT_REMOTE_FIXTURE_ROOT"])
    mode = os.environ.get("PARENT_REMOTE_FIXTURE_MODE", "normal")
    state = root / "driver.json"
    with (root / "operations.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(arguments) + "\n")
    if arguments[:2] == ["image", "inspect"]:
        if mode == "malformed-query":
            sys.stdout.buffer.write(b"unclassified-private-candidate\n")
            sys.stderr.buffer.write(b"private-query-error\x00\xff\n")
            return 0
        sys.stdout.write(
            json.dumps(
                [
                    {
                        "Id": arguments[2],
                        "Config": {
                            "Labels": {
                                "org.opencontainers.image.version": "44",
                                "io.gow.full-x86.cpu-variant": "v3",
                                "io.gow.full-x86.display-backend": "stock-labwc",
                                "io.gow.full-x86.build-id": "f" * 32,
                            }
                        },
                    }
                ]
            )
            + "\n"
        )
    elif arguments[0] == "run":
        return _run_driver(arguments=arguments, state=state, mode=mode)
    elif arguments[0] == "ps":
        if state.exists() and (
            "--filter" not in arguments
            or "gow-parent-pytest-" in arguments[-1]
            or arguments[-1].startswith("id=")
        ):
            sys.stdout.write(json.loads(state.read_bytes())["Id"] + "\n")
    elif arguments[0] == "inspect":
        if arguments[1:3] == [
            "--format",
            '{"Id":{{json .Id}},"Mounts":{{json .Mounts}}}',
        ]:
            value = json.loads(state.read_bytes())
            sys.stdout.write(
                json.dumps({"Id": value["Id"], "Mounts": value["Mounts"]}) + "\n"
            )
        else:
            _inspect_driver(state=state, mode=mode, identifier=arguments[1])
    elif arguments[0] == "stop":
        return _stop_driver(arguments=arguments, state=state, mode=mode)
    else:
        return 96
    return 0


def main() -> int:
    """Use explicit arguments for process behavior or the modeled Docker protocol."""
    if sys.argv[1] == "retained":
        native.driver_docker = lambda: sys.argv[2]
        # Deliberately empty fixture invocation; retain the real keyword names.
        native.native_arguments = lambda docker, request: []  # noqa: ARG005
        return parent_remote.main()
    if sys.argv[1] == "ssh":
        remote = shlex.split(sys.argv[-1])
        if remote[:3] != ["sudo", "-n", "python3"]:
            return 98
        # Fixed interpreter after validating the fixture SSH command prefix.
        os.execv(sys.executable, [sys.executable, *remote[3:]])  # noqa: S606
    if sys.argv[1] in (
        "fail",
        "closed-pipes",
        "open-pipes",
        "overflow",
        "adopted-child",
    ):
        return pipes(sys.argv[1])
    return docker(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
