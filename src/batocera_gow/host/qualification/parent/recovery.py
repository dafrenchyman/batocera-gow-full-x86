"""Saved parent collection and cleanup with independent current non-use proof."""

import json
import math
import re
import subprocess
import time
from pathlib import Path

from batocera_gow.host.qualification.parent import native
from batocera_gow.host.qualification.parent.contracts import (
    MAX_FILES,
    PARENT_PRODUCER_IMAGE,
    record,
    recovery_remaining,
)
from batocera_gow.host.qualification.parent.files import (
    collect_files,
)
from batocera_gow.host.qualification.parent.process import (
    ParentFailures,
    ParentOperationError,
    command,
    failure_record,
    json_command,
)
from batocera_gow.host.qualification.parent.resources import (
    resource_inspection,
    validate_resources,
)
from batocera_gow.host.qualification.parent.roots import (
    private_json,
    remove_original_root,
    retained_root,
)


def _root_container_users(
    docker: list[str],
    root: Path,
    *,
    deadline: float,
) -> list[dict[str, object]]:
    """Inspect all current containers, not a name prefix or a saved absence claim."""
    identifiers = command(
        docker=docker,
        arguments=["ps", "-aq", "--no-trunc"],
        timeout=recovery_remaining(deadline),
    ).split()
    if any(re.fullmatch(r"[0-9a-f]{64}", item) is None for item in identifiers):
        message = "Parent recovery container inventory malformed"
        raise ValueError(message)
    if not identifiers:
        return []
    # Discover mount users without retaining unrelated Docker configuration.
    rows = command(
        docker=docker,
        arguments=[
            "inspect",
            "--format",
            '{"Id":{{json .Id}},"Mounts":{{json .Mounts}}}',
            *identifiers,
        ],
        timeout=recovery_remaining(deadline),
    ).splitlines()
    if len(rows) != len(identifiers):
        message = "Parent recovery container inventory incomplete"
        raise ValueError(message)
    projected = [record(json.loads(value)) for value in rows]
    if {str(value.get("Id", "")) for value in projected} != set(identifiers):
        message = "Parent recovery container inventory identities differ"
        raise ValueError(message)
    users: list[dict[str, object]] = []
    for row in projected:
        if _container_uses_root(row, root):
            admitted = resource_inspection(
                json_command(
                    docker=docker,
                    arguments=["inspect", str(row["Id"])],
                    timeout=recovery_remaining(deadline),
                )
            )
            if admitted.get("Id") != row["Id"] or not _container_uses_root(
                admitted, root
            ):
                message = "Parent recovery mount user changed during inspection"
                raise ValueError(message)
            users.append(admitted)
    return users


def _container_uses_root(row: dict[str, object], root: Path) -> bool:
    """Admit mount visibility before deciding whether an actor uses this root."""
    mounts = row.get("Mounts")
    if not isinstance(mounts, list):
        message = "Parent recovery mount observation unavailable"
        # Missing serialized observation is malformed data, not API type misuse.
        raise ValueError(message)  # noqa: TRY004
    for value in mounts:
        mount = record(value)
        source = Path(str(mount.get("Source", "")))
        if mount.get("Type") in ("bind", "volume") and not source.is_absolute():
            message = "Parent recovery host mount source unavailable"
            raise ValueError(message)
        if source.is_absolute():
            source = source.resolve(strict=False)
        if source.is_absolute() and (
            source.is_relative_to(root) or root.is_relative_to(source)
        ):
            return True
    return False


def _recovery_roles(root: Path, pin: dict[str, object]) -> dict[str, dict[str, object]]:
    """Admit saved resource receipts without creating any recovery roles."""
    roles: dict[str, dict[str, object]] = {}
    count = 0
    for path in root.rglob("*-resources.json"):
        count += 1
        if count > MAX_FILES:
            message = "Parent recovery receipt inventory exceeds finite bound"
            raise ValueError(message)
        role = path.name.removesuffix("-resources.json")
        if role not in ("driver", "producer", "consumer"):
            continue
        proof = private_json(path)
        name = str(proof.get("name", ""))
        image = PARENT_PRODUCER_IMAGE if role == "producer" else str(pin["image"])
        validate_resources(proof=proof, role=role, name=name, image=image)
        if role == "driver" and name != "gow-parent-pytest-" + str(pin["owner"]):
            message = "Parent recovery driver receipt owner differs"
            raise RuntimeError(message)
        identifier = str(proof["container"])
        previous = roles.get(identifier)
        if previous is not None and any(
            previous.get(key) != proof.get(key)
            for key in ("name", "image", "owner", "pid", "role", "docker")
        ):
            message = "Parent recovery resource receipts disagree"
            raise RuntimeError(message)
        roles[identifier] = proof
    return roles


def _admit_recovery_role(row: dict[str, object], proof: dict[str, object]) -> None:
    """Bind a saved receipt to the exact freshly observed actor before any stop."""
    configuration = record(row.get("Config"))
    state = record(row.get("State"))
    host = record(row.get("HostConfig"))
    if (
        row.get("Id") != proof.get("container")
        or row.get("Name") != "/" + str(proof.get("name"))
        or row.get("Image") != proof.get("image")
        or record(configuration.get("Labels")).get("io.gow.parent-input.owner")
        != proof.get("owner")
        or any(host.get(key) != value for key, value in record(proof["docker"]).items())
        or (state.get("Running") is True and state.get("Pid") != proof.get("pid"))
        or type(state.get("Running")) is not bool
    ):
        failed_operation = "admit-parent-recovery-role"
        raise ParentOperationError(
            failed_operation, {"expected": proof, "observed": row}
        )


def _cleanup_recovery_role(
    docker: list[str],
    identifier: str,
    *,
    proof: dict[str, object],
    deadline: float,
) -> None:
    """Stop and remove one freshly admitted exact saved actor, never a name match."""

    def query(arguments: list[str]) -> str:
        return command(
            docker=docker,
            arguments=arguments,
            timeout=recovery_remaining(deadline),
        )

    def inspect(identifier: str) -> dict[str, object]:
        return resource_inspection(
            json_command(
                docker=docker,
                arguments=["inspect", identifier],
                timeout=recovery_remaining(deadline),
            )
        )

    if not query(["ps", "-aq", "--filter", "id=" + identifier]).strip():
        return
    fresh = inspect(identifier)
    _admit_recovery_role(fresh, proof)
    state = record(fresh["State"])
    if state["Running"] is True:
        query(["stop", "--time", "2", identifier])
    if query(["ps", "-aq", "--filter", "id=" + identifier]).strip():
        fresh = inspect(identifier)
        _admit_recovery_role(fresh, proof)
        if record(fresh["State"])["Running"] is not False:
            message = "Parent recovery actor did not stop"
            raise RuntimeError(message)
        query(["rm", identifier])


def _admit_saved_users(
    users: list[dict[str, object]],
    *,
    root: Path,
    pin: dict[str, object],
    operation: object,
) -> dict[str, dict[str, object]]:
    """Require complete saved receipts before any recovery actor can be stopped."""
    if len(users) > 3 * int(str(pin["required_cases"])) + 1:
        message = "Parent saved-state role inventory exceeds selected cases"
        raise ValueError(message)
    if operation == "collect" and users:
        failed_operation = "collect-parent-root"
        raise ParentOperationError(
            failed_operation,
            {
                "root_pin": pin,
                "retained_remote_root": str(root),
                "observed": users,
                "cleanup_complete": False,
            },
        )
    roles = _recovery_roles(root, pin) if users else {}
    for row in users:
        proof = roles.get(str(row.get("Id", "")))
        if proof is None:
            failed_operation = "admit-parent-recovery-role"
            raise ParentOperationError(
                failed_operation,
                {
                    "root_pin": pin,
                    "retained_remote_root": str(root),
                    "observed": row,
                    "cleanup_complete": False,
                },
            )
        _admit_recovery_role(row, proof)
    return roles


def _collect_parent_evidence(
    root: Path,
    *,
    files: dict[str, str],
    failures: ParentFailures,
    operation: str,
) -> None:
    """Keep available original files without hiding later collection failures."""
    try:
        files.update(collect_files(root / "evidence"))
    except (OSError, ValueError) as error:
        failures.record(error, operation=operation)


def _saved_recovery_timeout(request: dict[str, object]) -> float:
    """Honor a tighter explicit cleanup budget without changing ordinary limits."""
    recovery = request.get("timeout")
    if recovery is None:
        return 90
    if (
        request.get("operation") != "cleanup"
        or isinstance(recovery, bool)
        or not isinstance(recovery, (float, int))
        or not 0 < recovery < math.inf
    ):
        message = "Invalid parent saved-state recovery timeout"
        raise ValueError(message)
    return min(90, recovery)


def recover(request: dict[str, object]) -> dict[str, object]:
    """Collect or clean saved state without launching or granting input."""
    operation = request.get("operation")
    if operation not in ("collect", "cleanup"):
        message = "Parent recovery requires explicit collect or cleanup"
        raise ValueError(message)
    docker = [native.driver_docker()]
    deadline = time.monotonic() + _saved_recovery_timeout(request)

    with retained_root(request) as (root, pin):
        users = _root_container_users(docker=docker, root=root, deadline=deadline)
        roles = _admit_saved_users(users, root=root, pin=pin, operation=operation)
        files: dict[str, str] = {}
        failures = ParentFailures("parent-" + str(operation))
        _collect_parent_evidence(
            root=root,
            files=files,
            failures=failures,
            operation="parent-" + str(operation),
        )
        if operation == "cleanup":
            for row in sorted(
                users,
                key=lambda item: {
                    "consumer": 0,
                    "producer": 1,
                    "driver": 2,
                }[str(roles[str(item["Id"])]["role"])],
            ):
                try:
                    identifier = str(row["Id"])
                    _cleanup_recovery_role(
                        docker=docker,
                        identifier=identifier,
                        proof=roles[identifier],
                        deadline=deadline,
                    )
                except (
                    OSError,
                    ValueError,
                    RuntimeError,
                    subprocess.SubprocessError,
                ) as error:
                    failures.record(error, operation="cleanup-parent-role")
        remaining: list[dict[str, object]] | None = None
        try:
            remaining = _root_container_users(
                docker=docker, root=root, deadline=deadline
            )
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            failures.record(error, operation="observe-parent-root-nonuse")
        complete = remaining is not None and not remaining
        if complete:
            # Finalizers publish original bytes after consumer exit.
            _collect_parent_evidence(
                root=root,
                files=files,
                failures=failures,
                operation="collect-settled-parent-evidence",
            )
        if failures.original is not None or failures.secondary or not complete:
            raise ParentOperationError(
                "parent-" + str(operation),
                {
                    "root_pin": pin,
                    "retained_remote_root": str(root),
                    "files": files,
                    "cleanup_complete": False,
                    "secondary_failures": failures.secondary,
                    "original_failure": failure_record(
                        failures.original, operation="parent-" + str(operation)
                    )
                    if failures.original is not None
                    else None,
                    "observed": remaining,
                },
            ) from failures.original
        if operation == "cleanup":
            try:
                remove_original_root(
                    root=root,
                    identity=(int(str(pin["device"])), int(str(pin["inode"]))),
                    message="Parent recovery root identity changed before removal",
                    follow_symlinks=False,
                    deadline=deadline if "timeout" in request else None,
                )
            except (OSError, RuntimeError) as error:
                failed_operation = "remove-retained-parent-root"
                raise ParentOperationError(
                    failed_operation,
                    {
                        "root_pin": pin,
                        "retained_remote_root": str(root),
                        "files": files,
                        "cleanup_complete": False,
                    },
                ) from error
        return {
            "operation": operation,
            "files": files,
            "root_pin": pin,
            "cleanup_complete": True,
            "runner": {
                "name": "gow-parent-pytest-" + str(pin["owner"]),
                "image": pin["image"],
                "build_id": pin["build_id"],
                "absent": True,
                "root_pin": pin,
            },
            "retained_remote_root": None if operation == "cleanup" else str(root),
        }
