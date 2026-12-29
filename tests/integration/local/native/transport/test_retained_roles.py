"""Require exact host-authenticated required-hotkeys process roles."""

import copy
import signal

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from tests.integration.local.native.observations.legacy_transport_fixtures import (
    legacy_transport_receipts,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    fixture_rows,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "absent-container",
        "missing-proof",
        "extra-proof",
        "source",
        "creator-role",
        "session-role",
        "relation",
        "init",
        "extra-init",
        "creator",
        "session",
        "missing-creator-field",
        "extra-session-field",
        "boolean-identity",
        "zero-identity",
        "string-identity",
        "creator-start",
        "creator-parent",
        "session-parent",
        "creator-namespace",
        "session-namespace",
        "session-executable",
        "same-host-pid",
        "init-session-pid",
        "init-host-pid",
        "missing-signal",
        "wrong-signal",
        "missing-death",
        "foreign-killed-creator",
    ],
)
def test_legacy_terminal_requires_host_bound_required_hotkeys_role(fault: str) -> None:
    """Only a pinned required child plus its observed kill proves role failure."""
    evidence, expected = legacy_transport_receipts()
    expected["required_hotkeys"] = copy.deepcopy(expected["required_hotkeys"])
    proof = fixture_record(expected["required_hotkeys"])
    creator = fixture_record(proof["creator"])
    session = fixture_record(proof["session"])
    root = fixture_record(evidence["root"])
    receipt = fixture_record(root["receipt"])
    last = fixture_rows(receipt["cases"])[-1]
    removal = fixture_record(last["removal"])
    replacements: dict[str, tuple[dict[str, object], str, object]] = {
        "absent-container": (root, "terminal_lifecycle", {"container": "absent"}),
        "extra-proof": (proof, "authenticated", True),
        "source": (proof, "source", "unverified"),
        "creator-role": (proof, "creator_role", "unverified"),
        "session-role": (proof, "session_role", "unverified"),
        "relation": (proof, "required_relation", "unverified"),
        "init": (fixture_record(proof["init"]), "start_time_ticks", 999999),
        "extra-init": (fixture_record(proof["init"]), "pid", 1),
        "creator": (proof, "creator", {}),
        "session": (proof, "session", {}),
        "extra-session-field": (session, "argv", []),
        "boolean-identity": (session, "host_pid", True),
        "zero-identity": (session, "start", 0),
        "string-identity": (creator, "host_pid", "1234"),
        "creator-start": (creator, "start", int(str(creator["start"])) + 1),
        "creator-parent": (creator, "parent", int(str(session["pid"])) + 1),
        "session-parent": (session, "parent", 2),
        "creator-namespace": (
            creator,
            "pid_namespace_inode",
            int(str(creator["pid_namespace_inode"])) + 1,
        ),
        "session-namespace": (
            session,
            "pid_namespace_inode",
            int(str(session["pid_namespace_inode"])) + 1,
        ),
        "session-executable": (
            session,
            "executable_inode",
            int(str(session["executable_inode"])) + 1,
        ),
        "same-host-pid": (session, "host_pid", creator["host_pid"]),
        "init-session-pid": (session, "pid", 1),
        "init-host-pid": (creator, "host_pid", 1),
        "wrong-signal": (removal, "signal", signal.SIGTERM),
        "foreign-killed-creator": (
            fixture_record(removal["creator"]),
            "start",
            999999,
        ),
    }
    deletions = {
        "missing-proof": (expected, "required_hotkeys"),
        "missing-creator-field": (creator, "host_pid"),
        "missing-signal": (removal, "signal"),
        "missing-death": (removal, "creator_absent"),
    }
    if fault in replacements:
        target, key, value = replacements[fault]
        target[key] = value
    elif fault in deletions:
        target, key = deletions[fault]
        target.pop(key)
    app = fixture_record(evidence["consumers"])
    fixture_rows(app["cases"])[-1]["root_phase"] = copy.deepcopy(last)
    if fault in {"none", "absent-container"}:
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize("role", ["creator", "session"])
@pytest.mark.parametrize(
    "field",
    [
        "pid",
        "parent",
        "start",
        "pid_namespace_device",
        "pid_namespace_inode",
        "executable_device",
        "executable_inode",
        "host_pid",
    ],
)
@pytest.mark.parametrize("value", [None, True, 0, -1, "123", 1.5])
def test_legacy_required_role_rejects_every_malformed_process_identity(
    role: str,
    field: str,
    value: object,
) -> None:
    """Host authentication never permits incomplete or coerced proc identities."""
    evidence, expected = legacy_transport_receipts()
    expected["required_hotkeys"] = copy.deepcopy(expected["required_hotkeys"])
    proof = fixture_record(expected["required_hotkeys"])
    fixture_record(proof[role])[field] = value
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)
