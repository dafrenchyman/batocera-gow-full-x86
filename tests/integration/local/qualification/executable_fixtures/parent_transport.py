"""Finite external adapter fixture: actual pytest observations, no native emulation."""

import base64
import json
import os
import sys
import tempfile
from pathlib import Path

from batocera_gow.common.records import record
from batocera_gow.host.native_request import Exchange, RequestError, exchange
from batocera_gow.host.qualification.parent.cases import parent_case_node
from batocera_gow.host.qualification.parent.contracts import strings
from batocera_gow.host.qualification.parent.files import collect_files
from batocera_gow.host.qualification.parent.process import failure_record
from batocera_gow.host.qualification.parent.roots import pin_parent_run_root


def main() -> int:
    """Run only selected real pytest leaves and retain independent inner settlement."""
    request = record(json.load(sys.stdin))
    selected = strings(request.get("selected_cases"))
    fault = sys.argv[1]
    owner = str(request["owner"])
    image = "sha256:" + "a" * 64
    build = "f" * 32
    with tempfile.TemporaryDirectory(prefix="gp-", dir="/tmp") as temporary:
        root = Path(temporary)
        root_pin = pin_parent_run_root(
            root=root, owner=owner, image=image, build_id=build, required=len(selected)
        )
        for name, encoded in record(request["files"]).items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(str(encoded), validate=True))
        fixture_data = (
            root / "tests/integration/runtime/parent_input/executable_fixtures"
        )
        if "fixture_manifest" in request:
            (fixture_data / "integration-manifest.json").write_text(
                json.dumps(request["fixture_manifest"]),
                encoding="utf-8",
            )
        inspection = root / "inspection.json"
        inspection.write_text(
            json.dumps(
                {
                    "Id": "sha256:" + "b" * 64 if fault == "wrong-image" else image,
                    "Config": {
                        "Labels": {
                            "io.gow.full-x86.build-id": "e" * 32
                            if fault == "wrong-build"
                            else build
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        evidence = root / "evidence"
        evidence.mkdir()
        driver_name = "gow-parent-pytest-" + owner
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
        failure: RequestError | None = None
        process: Exchange
        try:
            process = exchange(
                command=[
                    sys.executable,
                    "-m",
                    "pytest",
                    "-c",
                    "/dev/null",
                    "-q",
                    "--capture=no",
                    "--rootdir=" + str(root),
                    "--junitxml=" + str(evidence / "parent-input.xml"),
                    "--basetemp=" + str(evidence / "cases"),
                    *(parent_case_node(case) for case in selected),
                ],
                payload=b"",
                cwd=root,
                environment=environment,
                timeout=min(60, float(str(request.get("scenario_seconds", 60)))),
                max_response_bytes=1024**2,
            )
        except RequestError as error:
            failure = error
            process = error.exchange
        finally:
            resource.rmdir()
        settlement = {
            **process.facts,
            "source_role": "owned-parent-driver",
            "payload_received": (evidence / "parent-input.xml").is_file(),
            "selected_cases": selected,
        }
        (evidence / "pytest.stdout").write_bytes(process.stdout)
        (evidence / "pytest.stderr").write_bytes(process.stderr)
        (evidence / "parent-driver-settlement.json").write_text(
            json.dumps(settlement, sort_keys=True),
            encoding="utf-8",
        )
        files = collect_files(evidence)
        if fault == "traversal":
            files["../foreign.json"] = base64.b64encode(b"{}").decode()
        if fault == "collision":
            files["parent-input-launch.json"] = base64.b64encode(b"{}").decode()
        result: dict[str, object] = {
            "exit_code": None
            if fault == "missing-exit"
            else process.facts.get("returncode"),
            "files": files,
            "cleanup_complete": not resource.exists()
            and not list(evidence.rglob("owned-resource")),
            "retained_remote_root": None,
            "runner": {
                "name": driver_name,
                "image": image,
                "build_id": build,
                "absent": not resource.exists(),
                "root_pin": root_pin,
            },
        }
        sys.stderr.buffer.write(b"parent-transport-private\x00\xff\n")
        if failure is not None:
            json.dump(
                {
                    "ok": False,
                    "private_failure": {
                        **failure_record(failure, operation="fixture-parent-driver"),
                        **result,
                        "process_settlement": settlement,
                    },
                },
                sys.stdout,
            )
            return 1
        json.dump({"ok": True, "result": result}, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
