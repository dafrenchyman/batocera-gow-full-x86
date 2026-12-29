"""Device-free system container lifetime, original checkpoints and settlement."""

import base64
import json
import os
import re
import subprocess

from batocera_gow.common.files import identity, open_directory, read_at, write_at
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.qualification.parent.process import (
    ParentOperationError,
    supervise,
)
from batocera_gow.host.remote_payload.native import images, session, system_policy
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.observations import (
    evidence as observation_evidence,
)
from batocera_gow.host.remote_payload.native.observations import (
    failures as observation_failures,
)
from batocera_gow.host.remote_payload.native.observations.failures import (
    PRIVATE_ERROR_OUTPUT_BYTES,
)
from batocera_gow.host.remote_payload.native.state import OwnedState


def _system_command(context: TargetContext, arguments: list[str]) -> bytes:
    """Drain the bounded owned child, retaining both original output streams."""
    try:
        result = supervise(
            argv=["docker", *arguments],
            timeout=context.remaining(),
            operation="system.docker." + arguments[0],
            stdout_limit=1024 * 1024,
        )
    except ParentOperationError as error:
        context.system_operations.append(error.facts)
        message = "Owned system Docker operation failed"
        raise NativeError(message) from error
    context.system_operations.append(
        {
            **result.facts,
            "private_output": {
                "stdout": base64.b64encode(
                    result.stdout[:PRIVATE_ERROR_OUTPUT_BYTES]
                ).decode("ascii"),
                "stderr": base64.b64encode(
                    result.stderr[:PRIVATE_ERROR_OUTPUT_BYTES]
                ).decode("ascii"),
                "stdout_sample_truncated": len(result.stdout)
                > PRIVATE_ERROR_OUTPUT_BYTES,
                "stderr_sample_truncated": len(result.stderr)
                > PRIVATE_ERROR_OUTPUT_BYTES,
            },
        }
    )
    if result.facts.get("returncode") != 0:
        cause = subprocess.CalledProcessError(
            returncode=int(str(result.facts["returncode"])),
            cmd=["docker", *arguments],
            output=result.stdout,
            stderr=result.stderr,
        )
        message = "System Docker operation refused"
        raise NativeError(message) from cause
    return result.stdout


def _system_expected(context: TargetContext, state: OwnedState) -> dict[str, object]:
    identifier = text(context.request.get("canonical_id"))
    if re.fullmatch(r"system/[a-z0-9-]+(?:/[a-z0-9-]+)*", identifier) is None:
        message = "Fixed installed system case required"
        raise NativeError(message)
    if (
        context.request.get("root_pin") != identity(state.root.stat())
        or context.request.get("root_pin")
        != record(context.request.get("pin")).get("root")
        or context.request.get("target_kind") not in ("ssh", "local")
        or not isinstance(context.request.get("target"), str)
        or not context.request.get("target")
    ):
        message = "System root or target authority differs"
        raise NativeError(message)
    return {
        "name": "gow-system-" + state.run_id,
        "image": context.request.get("image"),
        "token": state.token,
        "case_id": identifier,
        "run_id": state.run_id,
        "uid": state.uid,
        "gid": state.gid,
        "host_root": str(state.root),
        "pin": context.request.get("pin"),
        "root_pin": context.request.get("root_pin"),
        "build_id": context.request.get("build_id"),
        "target_kind": context.request.get("target_kind"),
        "target": context.request.get("target"),
        "target_identity": context.request.get("target_identity"),
    }


def _system_original(
    context: TargetContext, state: OwnedState
) -> dict[str, object] | None:
    """Authenticate the original creation ID, not isolation policy or a name."""
    expected = _system_expected(context, state)
    entered = system_policy.read_checkpoint(state, "system-create-entered.json")
    saved = system_policy.read_checkpoint(state, "system-container.json")
    if entered is not None and entered != expected:
        message = "System create checkpoint differs from owned request"
        raise NativeError(message)
    if saved is None and (
        entered is not None
        or context.request.get("container_id") is not None
        or context.request.get("startup_resolved") is not True
    ):
        message = "Original system creation identity is unresolved"
        raise NativeError(message)
    if saved is not None and (
        entered is None
        or {key: saved.get(key) for key in expected} != expected
        or re.fullmatch(r"[a-f0-9]{64}", text(saved.get("id"))) is None
    ):
        message = "Original system container checkpoint differs"
        raise NativeError(message)
    present = (
        _system_command(
            context,
            [
                "ps",
                "-aq",
                "--no-trunc",
                "--filter",
                "name=^/" + text(expected["name"]) + "$",
            ],
        )
        .decode("ascii")
        .split()
    )
    if not present:
        if (
            saved is not None
            and _system_command(
                context,
                [
                    "ps",
                    "-aq",
                    "--no-trunc",
                    "--filter",
                    "id=" + text(saved.get("id")),
                ],
            ).strip()
        ):
            message = "Original system container name changed"
            raise NativeError(message)
        return None
    if saved is None or present != [saved.get("id")]:
        message = "System container ownership identity differs"
        raise NativeError(message)
    values = sequence(json.loads(_system_command(context, ["inspect", present[0]])))
    if len(values) != 1:
        message = "System container inspection is ambiguous"
        raise NativeError(message)
    container = record(values[0])
    labels = record(record(container.get("Config")).get("Labels"))
    if (
        container.get("Id") != saved.get("id")
        or context.request.get("container_id") not in (None, saved.get("id"))
        or container.get("Name") != "/" + text(expected["name"])
        or container.get("Image") != expected["image"]
        or container.get("RestartCount") != 0
        or labels.get("io.gow.integration.owner") != state.token
        or labels.get("io.gow.integration.run") != state.run_id
        or labels.get("io.gow.integration.case") != expected["case_id"]
    ):
        message = "System container ownership identity differs"
        raise NativeError(message)
    return container


def system_identity(
    context: TargetContext, state: OwnedState
) -> dict[str, object] | None:
    """Admit the original start epoch or an actual never-started creation."""
    container = _system_original(context, state)
    if container is None:
        return None
    epoch = system_policy.read_checkpoint(state, "system-started.json")
    status = record(container.get("State"))
    if epoch is None:
        if (
            status.get("Running") is not False
            or status.get("Status") != "created"
            or status.get("StartedAt") != "0001-01-01T00:00:00Z"
        ):
            message = "Original system start epoch is unresolved"
            raise NativeError(message)
    elif epoch.get("id") != container.get("Id") or epoch.get(
        "started_at"
    ) != status.get("StartedAt"):
        message = "System container original start epoch differs"
        raise NativeError(message)
    return container


def image_system_create(context: TargetContext, state: OwnedState) -> dict[str, object]:
    """Create installed system code without Wolf, devices or licensed media."""
    context.verified_image()
    expected = _system_expected(context, state)
    debug = context.request.get("debug")
    if debug not in ("0", "1"):
        message = "System debug requires literal zero or one"
        raise NativeError(message)
    development = context.development_bindings()
    development_arguments = [
        argument
        for mount in development
        for argument in (
            "--mount",
            "type=bind,src="
            + mount["source"]
            + ",dst="
            + mount["destination"]
            + ",readonly",
        )
    ]
    if development:
        development_arguments.extend(
            (
                "--env",
                "GOW_DEVELOPMENT_SNAPSHOT="
                + text(context.request.get("development_snapshot")),
            )
        )
    control = open_directory(state.path / ".native-control")
    try:
        write_at(
            directory=control,
            name="system-create-entered.json",
            data=json.dumps(expected).encode(),
        )
        write_at(
            directory=control,
            name="system-policy.json",
            data=json.dumps(
                {
                    "PUID": str(state.uid),
                    "PGID": str(state.gid),
                    "GOW_DEBUG": str(debug),
                    "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
                    "GOW_INTEGRATION_MODE": text(
                        context.request.get("execution_mode", "packaged")
                    ),
                    **(
                        {
                            "GOW_DEVELOPMENT_SNAPSHOT": text(
                                context.request.get("development_snapshot")
                            )
                        }
                        if development
                        else {}
                    ),
                }
            ).encode(),
        )
    finally:
        os.close(control)
    identifier = (
        _system_command(
            context,
            system_policy.create_arguments(
                state=state,
                request=context.request,
                expected=expected,
                debug=debug,
                development_arguments=development_arguments,
            ),
        )
        .decode("ascii")
        .strip()
    )
    if re.fullmatch(r"[a-f0-9]{64}", identifier) is None:
        message = "Created system container identity unavailable"
        raise NativeError(message)
    control = open_directory(state.path / ".native-control")
    try:
        write_at(
            directory=control,
            name="system-container.json",
            data=json.dumps({**expected, "id": identifier}).encode(),
        )
    finally:
        os.close(control)
    original = system_identity(context, state)
    if original is None:
        message = "Created system container identity unavailable"
        raise NativeError(message)
    system_policy.validate_policy(
        context=context,
        state=state,
        container=original,
        expected=_system_expected(context, state),
    )
    _system_command(context, ["start", identifier])
    started = _system_original(context, state)
    if started is None:
        message = "Started system container identity unavailable"
        raise NativeError(message)
    epoch = record(started.get("State")).get("StartedAt")
    if not isinstance(epoch, str) or not epoch or epoch.startswith("0001-"):
        message = "Original system container start epoch unavailable"
        raise NativeError(message)
    control = open_directory(state.path / ".native-control")
    try:
        write_at(
            directory=control,
            name="system-started.json",
            data=json.dumps(
                {
                    "id": identifier,
                    "started_at": epoch,
                }
            ).encode(),
        )
    finally:
        os.close(control)
    system_policy.validate_policy(
        context=context,
        state=state,
        container=started,
        expected=_system_expected(context, state),
    )
    return {"container_id": identifier, "operations": context.system_operations}


def image_system_observe(
    context: TargetContext, state: OwnedState
) -> dict[str, object]:
    """Observe this exact container lifetime, not host/session service state."""
    container = system_identity(context, state)
    if container is None:
        message = "Original system container disappeared before settlement"
        raise NativeError(message)
    system_policy.validate_policy(
        context=context,
        state=state,
        container=container,
        expected=_system_expected(context, state),
    )
    control = open_directory(state.path / ".native-control")
    try:
        read_at(
            directory=control,
            name="system-started.json",
            maximum=16384,
            owner=(os.geteuid(), os.getegid()),
        )
    finally:
        os.close(control)
    return {
        "container": container,
        "state": container.get("State"),
        "operations": context.system_operations,
    }


def image_system_stop(context: TargetContext, state: OwnedState) -> dict[str, object]:
    """Settle only the currently admitted owned actor before final acquisition."""
    container = system_identity(context, state)
    if container is not None and record(container.get("State")).get("Running") is True:
        _system_command(context, ["stop", "--time", "2", text(container.get("Id"))])
        container = system_identity(context, state)
    if (
        container is not None
        and record(container.get("State")).get("Running") is not False
    ):
        message = "Owned system actor settlement unavailable"
        raise NativeError(message)
    return {"settled": True, "operations": context.system_operations}


def image_system_collect(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Retain fixed installed artifacts and original console bytes after exit."""
    container = system_identity(context, state)
    if (
        container is not None
        and record(container.get("State")).get("Running") is not False
    ):
        message = "System artifacts require settled original writers"
        raise NativeError(message)
    if container is None:
        session.require_unused_state(
            context=context, state=state, snapshot=images.image_snapshot(context)
        )
    context.request["files"] = [
        "integration-manifest.json",
        "system-probe.json",
        "system-operations.json",
        "system-progress.jsonl",
    ]
    try:
        result = observation_evidence.collect_evidence(
            context=context, state=state, pin=pin
        )
    except (NativeError, OSError, ValueError) as error:
        result = {
            "files": {},
            "collection_failures": [
                observation_failures.private_error("collect-system-files", error)
            ],
        }
    console_failure: dict[str, object] | None = None
    if container is not None:
        try:
            _system_command(context, ["logs", text(container.get("Id"))])
        except (NativeError, OSError, ValueError) as error:
            console_failure = observation_failures.private_error(
                operation="collect-system-console",
                error=error,
                operations=context.system_operations,
            )
    return {
        **result,
        "state": container.get("State") if container is not None else None,
        "operations": context.system_operations,
        "console_observation": "observed"
        if container is not None and console_failure is None
        else "unavailable",
        **({"console_failure": console_failure} if console_failure is not None else {}),
    }


def image_system_cleanup(
    context: TargetContext, state: OwnedState
) -> dict[str, object]:
    """Remove a freshly admitted stopped actor, preserving foreign bindings."""
    container = system_identity(context, state)
    if container is not None:
        if record(container.get("State")).get("Running") is not False:
            message = "System actor is not settled for removal"
            raise NativeError(message)
        _system_command(context, ["rm", text(container.get("Id"))])
        if system_identity(context, state) is not None:
            message = "System actor removal not observed"
            raise NativeError(message)
    return {"absent": True, "operations": context.system_operations}
