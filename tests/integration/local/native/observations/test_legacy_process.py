"""Observe original resource legacy process."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "shell-commandword",
        "shell-wrong-tail",
        "shell-executable",
        "wrong-session-python",
        "wrong-command",
        "wrong-init-role",
        "wrong-session",
        "wrong-source",
        "wrong-start",
        "wrong-root",
        "namespace",
        "executable",
        "wrong-parent",
        "no-visibility",
        "top-unavailable",
        "ambiguous",
        "dead",
        "dies-during",
        "changed-during",
    ],
)
def test_legacy_required_hotkeys_public_integrity_pins_owned_process_roles(
    tmp_path: Path, fault: str
) -> None:
    """Actual pidfds close role races; Docker argv never authenticates a role."""
    fixture = Path(__file__).parent / "executable_fixtures/legacy_required_hotkeys.py"
    completed = subprocess.run(  # noqa: S603 - owned temp processes, no Docker or device effects.
        [
            sys.executable,
            "-m",
            "tests.integration.local.native.observations.executable_fixtures.legacy_required_hotkeys",
            str(tmp_path),
            fault,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert fixture.is_file()
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    observed = json.loads(completed.stdout)
    assert observed["descriptor_delta"] == 0
    assert observed["reaped"] is True
    assert observed["descendants_reaped"] is True
    if fault not in {"success", "shell-commandword"}:
        assert "refused" in observed
        assert "proof" not in observed
        expected_codes = {
            "wrong-command": "legacy-role-binding",
            "wrong-init-role": "native-init-binding",
            "wrong-session": "legacy-role-binding",
            "shell-wrong-tail": "legacy-role-binding",
            "shell-executable": "legacy-role-binding",
            "wrong-session-python": "legacy-role-binding",
            "wrong-source": "legacy-role-installed-binding",
            "wrong-start": "legacy-role-installed-binding",
            "wrong-root": "legacy-role-installed-binding",
            "namespace": "legacy-role-binding",
            "executable": "legacy-role-binding",
            "wrong-parent": "legacy-role-binding",
            "top-unavailable": "legacy-role-visibility",
            "ambiguous": "legacy-role-ambiguous",
            "changed-during": "legacy-role-changed",
        }
        if fault in expected_codes:
            assert observed["failure"] == {
                "category": "native",
                "code": expected_codes[fault],
                "errno": None,
            }
        assert observed["inspections"] == (
            1
            if fault
            in {
                "wrong-source",
                "wrong-start",
                "wrong-root",
                "dies-during",
                "changed-during",
            }
            else 0
        )
        return
    assert observed["inspections"] == 1
    proof = observed["proof"]
    assert set(proof) == {
        "source",
        "init",
        "creator",
        "session",
        "creator_role",
        "session_role",
        "required_relation",
    }
    assert proof["source"] == "root-host-proc-inspection"
    assert proof["creator_role"] == "runtime-hotkeys"
    assert proof["session_role"] == "runtime-session"
    assert proof["required_relation"] == "LegacySession-required-hotkeys"
    for role, pid, parent in (("creator", 23, 22), ("session", 22, 1)):
        receipt = proof[role]
        assert set(receipt) == {
            "pid",
            "parent",
            "start",
            "pid_namespace_device",
            "pid_namespace_inode",
            "executable_device",
            "executable_inode",
            "host_pid",
        }
        assert receipt["pid"] == pid
        assert receipt["parent"] == parent
        assert receipt["host_pid"] == observed[role + "_host"]
        assert receipt["start"] > 0
        for key in ("pid_namespace_device", "pid_namespace_inode"):
            assert receipt[key] == proof["init"][key]
        assert receipt["executable_device"] == proof["init"]["executable_device"]
        assert receipt["executable_inode"] == proof["init"]["executable_inode"]
