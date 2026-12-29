"""Complete ordered withdrawal and independent keyboard absence proof."""

import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import keyboard_control_object

from . import evidence, observation, protocol

if TYPE_CHECKING:
    from .borrowing import KeyboardOwner


def neutralize(owner: "KeyboardOwner", holder: subprocess.Popen[bytes]) -> None:
    """Require final neutrality before metadata withdrawal or holder destruction."""
    if owner.channel is not None and holder.poll() is None:
        acknowledgement = None
        try:
            protocol.send(owner.channel, {"phase": "abort"})
            acknowledgement = protocol.receive(owner.channel)
        except (OSError, DiagnosticError) as error:
            try:
                holder.wait(timeout=0.3)
            except subprocess.TimeoutExpired as wait_error:
                raise error from wait_error
        if acknowledgement is not None and acknowledgement != {"phase": "neutral"}:
            message = "Holder neutral acknowledgement differs"
            raise DiagnosticError(message)
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        observation.drain(owner)
        if not observation.active(owner.final_reader):
            owner.phase = "neutral"
            owner.observations["neutral"] = True
            evidence.publish(owner)
            return
        time.sleep(0.01)
    message = "Final keyboard failed to neutralize before withdrawal"
    raise DiagnosticError(message)


def close_channel(owner: "KeyboardOwner") -> None:
    """Close only this owner's inherited holder control channel."""
    if owner.channel is not None:
        channel, owner.channel = owner.channel, None
        channel.close()


def close_observation_readers(
    owner: "KeyboardOwner",
    errors: list[Exception],
) -> None:
    """Close owned observation descriptors while retaining every cleanup error."""
    for descriptor in (owner.reader, owner.final_reader):
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError as error:
                errors.append(error)
    owner.reader = owner.final_reader = None
    if owner.holder_pin is not None:
        try:
            owner.holder_pin.close()
        except Exception as error:  # noqa: BLE001 - retain every teardown failure without preventing remaining
            errors.append(error)
        owner.holder_pin = None


def stop_holder(owner: "KeyboardOwner", holder: subprocess.Popen[bytes]) -> None:
    """Acknowledge destruction, close control and reap the original holder."""
    try:
        if owner.channel is not None and holder.poll() is None:
            protocol.send(owner.channel, {"phase": "destroy"})
    finally:
        try:
            close_channel(owner)
        finally:
            try:
                holder.wait(timeout=2)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.wait(timeout=2)


def prove_absence(owner: "KeyboardOwner", holder: subprocess.Popen[bytes]) -> None:
    """Require independent source absence and unchanged final admission."""
    source = owner.source_receipt or {}
    metadata = keyboard_control_object(source.get("metadata", {}))
    syspath = Path("/sys/devices/virtual/input") / str(source.get("sysname", ".absent"))
    deadline = time.monotonic() + 1
    while syspath.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    while observation.active(owner.final_reader) and time.monotonic() < deadline:
        time.sleep(0.01)
    owner.cleanup = {
        "holder_reaped": holder.poll() is not None,
        "creator_absent": owner.holder_pin is None or not owner.holder_pin.valid(),
        "node_absent": not os.path.lexists(
            str(source.get("node", "/dev/input/.absent"))
        ),
        "metadata_absent": not os.path.lexists(
            str(metadata.get("path", "/run/udev/data/.absent"))
        ),
        "sysname_absent": not syspath.exists(),
        "mapping_absent": owner.observations.get("details_withdrawn") is not None,
        "final_neutral": not observation.active(owner.final_reader),
        "same_final": owner.compositor.valid()
        and evidence.observe_final(owner) == owner.final_receipt,
    }
    if not all(owner.cleanup.values()):
        message = "Keyboard cleanup absence or unchanged-final proof failed"
        raise DiagnosticError(message)


def withdraw_locked(owner: "KeyboardOwner") -> None:
    """Attempt every ordered cleanup action before reporting its first failures."""
    if owner.phase == "withdrawn":
        return
    if owner.holder is None:
        close_channel(owner)
        owner.monitor = None
        return
    errors: list[Exception] = []
    holder = owner.holder

    def attempt(action: Callable[[], object]) -> None:
        try:
            action()
        except Exception as error:  # noqa: BLE001 - teardown must attempt every owned resource, then aggregate failures.
            errors.append(error)

    attempt(lambda: neutralize(owner, holder))
    if owner.publisher is not None:
        publisher, owner.publisher = owner.publisher, None
        attempt(publisher.close)
        attempt(
            lambda: owner.observations.update(
                {
                    "remove": observation.wait_udev(
                        owner=owner, action="remove", cleanup=True
                    )
                }
            )
        )
    if owner.node is not None:
        attempt(
            lambda: owner.observations.update(
                {
                    "details_withdrawn": observation.wait_mapping(
                        owner=owner, present=False, cleanup=True
                    )
                }
            )
        )

    attempt(lambda: stop_holder(owner, holder))
    if owner.node is not None:
        attempt(owner.node.close)

    attempt(lambda: prove_absence(owner, holder))
    close_observation_readers(owner, errors)
    owner.holder = None
    owner.monitor = None
    if not errors:
        owner.phase = "withdrawn"
    owner.cleanup["errors"] = [type(error).__name__ for error in errors]
    attempt(lambda: evidence.publish(owner))
    if errors:
        message = "Keyboard fixture cleanup failed"
        raise ExceptionGroup(message, errors)
