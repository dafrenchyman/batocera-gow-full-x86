"""Finite external adapter fixture: actual pytest observations, no native emulation."""

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from batocera_gow.host.parent_input_remote import collect_files


def main() -> int:
    """Execute transferred tests, retaining independent image and cleanup inputs."""
    request = json.load(sys.stdin)
    fault = sys.argv[1]
    with tempfile.TemporaryDirectory(prefix="parent-gate-transport-") as temporary:
        root = Path(temporary)
        for name, encoded in request["files"].items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(encoded, validate=True))
        image = "sha256:" + ("b" if fault == "wrong-image" else "a") * 64
        build = ("e" if fault == "wrong-build" else "f") * 32
        inspection = root / "inspection.json"
        inspection.write_text(
            json.dumps(
                {
                    "Id": image,
                    "Config": {"Labels": {"io.gow.full-x86.build-id": build}},
                }
            ),
            encoding="utf-8",
        )
        evidence = root / "evidence"
        evidence.mkdir()
        driver_name = "gow-parent-pytest-" + request["owner"]
        (evidence / "driver-resources.json").write_text(
            json.dumps(
                {
                    "name": driver_name,
                    "image": image,
                    "container": "9" * 64,
                    "owner": request["owner"],
                    "role": "driver",
                    "pid": os.getpid(),
                    "docker": {
                        "Memory": 4294967296,
                        "MemorySwap": 4294967296,
                        "NanoCpus": 2000000000,
                        "PidsLimit": 512,
                    },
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
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("GOW_PARENT_INPUT_", "COVERAGE_", "COV_CORE_"))
            and key not in ("PYTEST_ADDOPTS", "PYTHONPATH")
        }
        environment.update(
            PYTHONPATH=str(root / "deps"),
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PARENT_GATE_INSPECTION=str(inspection),
            PARENT_GATE_FAULT=fault,
        )
        resource = root / "owned-driver"
        resource.mkdir()
        try:
            process = subprocess.run(  # noqa: S603 - finite maintained external pytest fixture.
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-c",
                    "/dev/null",
                    "-q",
                    "--rootdir=" + str(root),
                    "--junitxml=" + str(evidence / "parent-input.xml"),
                    "--basetemp=" + str(evidence / "cases"),
                    "tests/integration/runtime/test_parent_input.py",
                ],
                cwd=root,
                env=environment,
                capture_output=True,
                timeout=60,
                check=False,
            )
        finally:
            resource.rmdir()
        files = collect_files(evidence)
        if fault == "traversal":
            files["../foreign.json"] = base64.b64encode(b"{}").decode()
        if fault == "collision":
            files["parent-input-launch.json"] = base64.b64encode(b"{}").decode()
        json.dump(
            {
                "exit_code": None if fault == "missing-exit" else process.returncode,
                "files": files,
                "cleanup_complete": not resource.exists()
                and not list(evidence.rglob("owned-resource")),
                "retained_remote_root": None,
                "runner": {
                    "name": driver_name,
                    "image": image,
                    "build_id": build,
                    "absent": not resource.exists(),
                },
            },
            sys.stdout,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
