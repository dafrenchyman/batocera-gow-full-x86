"""One owned parent driver run, evidence settlement and independent cleanup."""

import base64
import json
import re
import subprocess
import time
from pathlib import Path

from batocera_gow.host.qualification.parent.cases import parent_case_node
from batocera_gow.host.qualification.parent.contracts import (
    SAMPLE_BYTES,
    candidate_identity,
    record,
    select_cases,
)
from batocera_gow.host.qualification.parent.files import (
    collect_files,
    install_files,
)
from batocera_gow.host.qualification.parent.native import (
    prepare_parent_driver,
)
from batocera_gow.host.qualification.parent.process import (
    ParentFailures,
    ParentOperationError,
    ProcessResult,
    command,
    failure_record,
    json_command,
    private_facts,
    supervise,
)
from batocera_gow.host.qualification.parent.resources import (
    resource_arguments,
    resource_inspection,
)
from batocera_gow.host.qualification.parent.roots import (
    create_parent_root,
    private_write,
    remove_original_root,
)


def children_absent(docker: list[str], evidence: Path, required: int) -> bool:
    """Independently query every recorded exact producer/consumer identity."""
    deadline = time.monotonic() + 30
    candidates = list((evidence / "cases").rglob("candidate.json"))
    if len(candidates) != required:
        return False
    for candidate in candidates:
        for kind in ("producer", "consumer"):
            path = candidate.with_name(kind + "-cleanup.json")
            if path.is_symlink() or not path.is_file():
                return False
            receipt = record(json.loads(path.read_bytes()))
            name = str(receipt.get("name", ""))
            if (
                re.fullmatch(r"gow-parent-[a-z0-9-]+", name) is None
                or receipt.get("absent") is not True
                or type(receipt.get("returncode")) is not int
                or time.monotonic() >= deadline
                or command(
                    docker=docker,
                    arguments=["ps", "-aq", "--filter", "name=^/" + name + "$"],
                    timeout=max(0.001, deadline - time.monotonic()),
                ).strip()
            ):
                return False
    return True


def cleanup_driver(docker: list[str], *, name: str, image: str, owner: str) -> bool:
    """Stop only a freshly inspected exact-image, exact-label owned driver."""
    deadline = time.monotonic() + 30

    def query(arguments: list[str]) -> str:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Driver cleanup deadline expired"
            raise TimeoutError(message)
        return command(docker=docker, arguments=arguments, timeout=remaining)

    def inspect(identifier: str) -> dict[str, object]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Driver cleanup deadline expired"
            raise TimeoutError(message)
        return resource_inspection(
            json_command(
                docker=docker,
                arguments=["inspect", identifier],
                timeout=remaining,
            )
        )

    if not query(["ps", "-aq", "--filter", "name=^/" + name + "$"]).strip():
        return True
    driver = inspect(name)
    identifier = str(driver.get("Id", ""))
    if (
        driver.get("Name") != "/" + name
        or driver.get("Image") != image
        or re.fullmatch(r"[0-9a-f]{64}", identifier) is None
        or record(record(driver.get("Config")).get("Labels")).get(
            "io.gow.parent-input.owner"
        )
        != owner
    ):
        message = "Driver cleanup ownership changed"
        raise RuntimeError(message)
    pinned = inspect(identifier)
    if (
        pinned.get("Id") != identifier
        or pinned.get("Image") != image
        or pinned.get("Config") != driver.get("Config")
    ):
        message = "Driver cleanup identity changed"
        raise RuntimeError(message)
    query(["stop", "--time", "2", identifier])
    return not query(["ps", "-aq", "--filter", "name=^/" + name + "$"]).strip()


def _retain_parent_driver(
    observed: ProcessResult | None,
    *,
    evidence: Path,
    failures: ParentFailures,
) -> ProcessResult | None:
    """Retain original driver output, payload and settlement independently."""
    if observed is None and isinstance(failures.original, ParentOperationError):
        output = record(failures.original.facts.get("private_output", {}))
        observed = ProcessResult(
            stdout=base64.b64decode(str(output.get("stdout", ""))),
            stderr=base64.b64decode(str(output.get("stderr", ""))),
            facts={
                key: value
                for key, value in failures.original.facts.items()
                if key != "private_output"
            },
        )
    if observed is not None:
        # XML is an actual application payload. Driver exit or a successful SSH
        # envelope cannot substitute for receiving it.
        settlement = {
            **observed.facts,
            "payload_received": (evidence / "parent-input.xml").is_file()
            and not (evidence / "parent-input.xml").is_symlink(),
            "source_role": "owned-parent-driver",
        }
        observed = ProcessResult(
            stdout=observed.stdout,
            stderr=observed.stderr,
            facts=settlement,
        )
        for filename, payload in (
            ("pytest.stdout", observed.stdout),
            ("pytest.stderr", observed.stderr),
            (
                "parent-driver-settlement.json",
                json.dumps(settlement, sort_keys=True).encode() + b"\n",
            ),
        ):
            try:
                private_write(evidence / filename, payload)
            except (OSError, ValueError) as error:
                failures.record(error, operation="publish-parent-driver")
    return observed


def run(request: dict[str, object]) -> dict[str, object]:
    """Execute the maintained suite in an exact-image networkless driver container."""
    owner, image, build_id, required = candidate_identity(request)
    selected, debug, duration = select_cases(request, required)
    docker, development, arguments = prepare_parent_driver(
        request,
        image=image,
        build_id=build_id,
    )
    executable = docker[0]
    root, identity, root_pin = create_parent_root(
        owner=owner,
        image=image,
        build_id=build_id,
        required=required,
    )
    name = "gow-parent-pytest-" + owner
    evidence = root / "evidence"
    evidence.mkdir(mode=0o700)
    cleanup = False
    returncode = 125
    attempted = False
    failures = ParentFailures("install-parent-driver")
    observed: ProcessResult | None = None
    absent = False
    try:
        install_files(root, record(request.get("files")))
        deadline = time.monotonic() + duration
        argv = [
            *docker,
            "run",
            *resource_arguments("driver"),
            "--rm",
            "--pull",
            "never",
            "--name",
            name,
            "--label",
            "io.gow.parent-input.owner=" + owner,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            # Retain private UID1000 evidence before restoring root ownership.
            "--cap-add",
            "CHOWN",
            "--cap-add",
            "DAC_OVERRIDE",
            "--security-opt",
            "no-new-privileges",
            "--workdir",
            str(root),
            "--mount",
            f"type=bind,src={root},dst={root}",
            "--mount",
            "type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock",
            "--mount",
            "type=bind,src=/nix/store,dst=/nix/store,readonly",
            "-e",
            f"PYTHONPATH={root}/src:{root}/deps",
            "-e",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
            "-e",
            "GOW_PARENT_INPUT_SHORT_ROOT=" + str(root),
            "-e",
            "GOW_PARENT_INPUT_DEBUG=" + debug,
            "-e",
            "GOW_PARENT_INPUT_MODE=" + str(request.get("execution_mode", "packaged")),
            "-e",
            "GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT="
            + str(request.get("development_snapshot") or ""),
            "-e",
            "GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS=" + json.dumps(development),
            "-e",
            "DOCKER=" + executable,
            "-e",
            "GOW_AUTHORIZE_PARENT_INPUT=1",
            "-e",
            "GOW_PARENT_INPUT_IMAGE=" + image,
            "-e",
            "GOW_PARENT_INPUT_BUILD_ID=" + build_id,
            "-e",
            "GOW_PARENT_INPUT_RENDER_NODE=" + str(request["render_node"]),
            "-e",
            "GOW_PARENT_INPUT_NATIVE_ARGS=" + json.dumps(arguments),
            "--entrypoint",
            "/usr/bin/python3",
            image,
            "-m",
            "batocera_gow.host.qualification.parent.driver",
            "--docker",
            executable,
            "--name",
            name,
            "--image",
            image,
            "--proof",
            str(evidence / "driver-resources.json"),
            "--deadline",
            str(deadline),
            "--",
            "-m",
            "pytest",
            "-c",
            "/dev/null",
            "--rootdir=" + str(root),
            "-q",
            "-o",
            "markers=runtime: owned runtime regression",
            "--junitxml=" + str(evidence / "parent-input.xml"),
            "--basetemp=" + str(evidence / "cases"),
            *(parent_case_node(case) for case in selected),
        ]
        failures.operation = "parent-driver"
        attempted = True
        observed = supervise(
            argv=argv,
            timeout=max(0.001, deadline - time.monotonic()),
            operation=failures.operation,
            stdout_limit=SAMPLE_BYTES,
        )
        code = observed.facts.get("returncode")
        returncode = code if isinstance(code, int) else 125
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failures.record(error, operation=failures.operation)
    finally:
        # Storage and publication are not cleanup prerequisites. A failed launch
        # can still have created its exact owned Docker container.
        if attempted:
            try:
                absent = cleanup_driver(docker, name=name, image=image, owner=owner)
                cleanup = absent and children_absent(docker, evidence, required)
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as error:
                failures.record(error, operation="cleanup-parent-driver")
    observed = _retain_parent_driver(observed, evidence=evidence, failures=failures)
    files: dict[str, str] = {}
    try:
        files = collect_files(evidence)
    except (OSError, ValueError) as error:
        failures.record(error, operation="collect-parent-driver")
    if failures.original is not None or failures.secondary:
        raise ParentOperationError(
            failures.operation,
            {
                "original_failure": failure_record(
                    failures.original, operation=failures.operation
                )
                if failures.original is not None
                else None,
                "secondary_failures": failures.secondary,
                "files": files,
                "cleanup_complete": cleanup,
                "retained_remote_root": str(root),
                "root_pin": root_pin,
                "process_settlement": observed.facts if observed is not None else None,
                "private_output": private_facts(observed)["private_output"]
                if observed is not None
                else {},
                "runner": {
                    "image": image,
                    "build_id": build_id,
                    "name": name,
                    "absent": absent,
                    "root_pin": root_pin,
                },
            },
        ) from failures.original
    result: dict[str, object] = {
        "exit_code": returncode,
        "files": files,
        "cleanup_complete": cleanup,
        "retained_remote_root": None if cleanup else str(root),
        "root_pin": root_pin,
        "runner": {
            "image": image,
            "build_id": build_id,
            "name": name,
            "absent": absent,
            "root_pin": root_pin,
        },
    }
    if cleanup:
        try:
            remove_original_root(
                root=root,
                identity=(identity.st_dev, identity.st_ino),
                message="Owned parent-input root identity changed",
                follow_symlinks=True,
            )
        except (OSError, RuntimeError) as error:
            failed_operation = "remove-parent-root"
            raise ParentOperationError(
                failed_operation,
                {
                    **result,
                    "cleanup_complete": False,
                    "retained_remote_root": str(root),
                    "process_settlement": observed.facts
                    if observed is not None
                    else None,
                    "private_output": private_facts(observed)["private_output"]
                    if observed is not None
                    else {},
                },
            ) from error
    return result
