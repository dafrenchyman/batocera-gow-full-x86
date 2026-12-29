"""Real pytest outcomes around modeled image and owned-resource boundaries."""

import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.usefixtures("parent_case")


@pytest.fixture(params=["wayland", "x11"])
def parent_case(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[None]:
    """Read independent image observations and retire a real owned allocation."""
    observed = json.loads(Path(os.environ["PARENT_GATE_INSPECTION"]).read_bytes())
    candidate = {
        "schema": 1,
        "nodeid": request.node.nodeid,
        "image": observed["Id"],
        "build_id": observed["Config"]["Labels"]["io.gow.full-x86.build-id"],
        "source_overlay": "GOW_PARENT_INPUT_SOURCE" in os.environ,
        "helper_overlay": "GOW_PARENT_INPUT_SHIM" in os.environ,
        "helper_path": "/opt/gow-full-x86/native-parent-input/parent-pointer.so",
    }
    (tmp_path / "candidate.json").write_text(json.dumps(candidate), encoding="utf-8")
    installed = tmp_path / "stock-evidence"
    installed.mkdir(mode=0o700)
    manifest_path = (
        Path(__file__).parent / "executable_fixtures/integration-manifest.json"
    )
    manifest = json.loads(manifest_path.read_bytes())
    (installed / "integration-manifest.json").write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )
    resource = tmp_path / "owned-resource"
    resource.mkdir()
    try:
        yield
    finally:
        resource.rmdir()
        (tmp_path / "outcome.json").write_text('{"held":[]}', encoding="utf-8")
        if request.node.name.startswith("test_parent_and_stock_gamepad_"):
            combined_files(tmp_path)
        for kind in ("producer", "consumer"):
            prefix = "source" if kind == "producer" else kind
            name = "gow-parent-" + prefix + "-" + uuid.uuid4().hex
            (tmp_path / (kind + "-cleanup.json")).write_text(
                json.dumps(
                    {
                        "name": name,
                        "returncode": 0,
                        "absent": not resource.exists(),
                    }
                ),
                encoding="utf-8",
            )
            resource_proof(tmp_path, kind, name, observed["Id"])


def resource_proof(root: Path, role: str, name: str, image: str) -> None:
    """Publish independent modeled Docker/kernel facts; never real native proof."""
    fault = os.environ.get("PARENT_GATE_FAULT")
    if fault == "missing-resource-proof" and role == "producer":
        return
    if role == "producer":
        image = (
            "sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5"
        )
    proof = {
        "name": name,
        "image": image,
        "container": uuid.uuid4().hex * 2,
        "owner": name,
        "role": role,
        "pid": os.getpid(),
        "docker": {
            "Memory": 4294967296,
            "MemorySwap": 4294967296,
            "NanoCpus": 4000000000,
            "PidsLimit": 512,
        },
        "kernel": {
            "cgroup": "0::/",
            "memory.max": ("max" if fault == "kernel-resource-drift" else "4294967296"),
            "memory.swap.max": "0",
            "cpu.max": "400000 100000",
            "pids.max": "512",
        },
        "gate_released": fault != "unreleased-resource-gate",
    }
    (root / (role + "-resources.json")).write_text(json.dumps(proof), encoding="utf-8")


def outcome() -> None:
    """Make failure and skip actual pytest results rather than response echoes."""
    os.write(2, b"parent-case-private\x00\xff\n")
    fault = os.environ.get("PARENT_GATE_FAULT")
    if fault == "skip":
        pytest.skip("explicit unavailable test boundary")
    assert fault != "fail", "actual failing case"


def test_parent_keyboard_press_release_and_modifiers_once() -> None:
    """Exercise a real passing, failing or skipped item."""
    outcome()


def test_parent_pointer_button_and_scroll_once() -> None:
    """Exercise the second required case identity."""
    outcome()


def test_parent_absolute_and_relative_pointer_coordinates_once() -> None:
    """Exercise the third required case identity."""
    outcome()


def test_parent_held_key_is_neutral_after_focus_return() -> None:
    """Exercise the fourth required case identity."""
    outcome()


def test_parent_locked_relative_motion_and_absolute_return() -> None:
    """Exercise the fifth required case identity."""
    outcome()


def test_parent_and_stock_gamepad_menu_exit_without_reflection() -> None:
    """Exercise the required combined case identity without claiming native proof."""
    outcome()


def combined_files(root: Path) -> None:
    """Publish independently damageable stock-boundary data from the real process."""
    fault = os.environ.get("PARENT_GATE_FAULT")
    model = json.loads(
        (Path(__file__).parent / "executable_fixtures/stock-input.json").read_bytes()
    )
    probe, receipt = model["probe"], model["receipt"]
    probe["parent_input_checkpoint"] = {
        "status": "passed",
        "original_emulator_live": True,
    }
    if fault == "combined-hook":
        receipt["stock_dispatched"] = False
    if fault == "combined-menu":
        probe["menu_chords"][0]["events"] = []
    stock = root / "stock-evidence"
    stock.mkdir(exist_ok=True)
    (stock / "emulator-probe.json").write_text(json.dumps(probe), encoding="utf-8")
    (stock / "stock-game-stop-receipt.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    source: dict[str, object] = {
        "schema": 1,
        "status": "passed",
        "held_guide": True,
        "reader_enodev": True,
        "node_absent": True,
        "sysfs_absent": True,
        "parent_keys_preserved": fault != "combined-source-withdrawal",
    }
    held_parent = {"held": [30], "buttons": 1}
    source.update(parent_before=held_parent, parent_after=held_parent)
    held = root / "held-source"
    held.mkdir()
    (held / "final-observation.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "events": [[1, 42, 1], [1, 59, 1]]
                if fault == "combined-release"
                else [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]],
            }
        ),
        encoding="utf-8",
    )
    (held / "probe-owner-loss.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "returncode": -9,
                "release_sent_by_fixture": fault == "combined-owner-loss",
            }
        ),
        encoding="utf-8",
    )
    (held / "session-exit.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "returncode": 1,
                "parent_terminal_requested": True,
                "error": "RuntimeError",
                "failure": "LabWC final keyboard admission is absent",
            }
        ),
        encoding="utf-8",
    )
    held_name = "gow-parent-consumer-" + uuid.uuid4().hex
    (held / "consumer-cleanup.json").write_text(
        json.dumps(
            {
                "name": held_name,
                "absent": True,
                "returncode": 1,
                "forced_stop": fault == "combined-forced-withdrawal",
            }
        ),
        encoding="utf-8",
    )
    image = json.loads(Path(os.environ["PARENT_GATE_INSPECTION"]).read_bytes())["Id"]
    resource_proof(held, "consumer", held_name, image)
    if fault == "combined-missing":
        return
    terminal = {
        "schema": 1,
        "status": "passed",
        "reader_enodev": True,
        "node_absent": fault != "combined-terminal",
        "sysfs_absent": True,
        "scope": "terminal parent display teardown after successful stock lifecycle",
        "held_parent": {"held": [], "buttons": 0}
        if fault == "combined-held-parent"
        else held_parent,
    }
    combined = {
        "schema": 1,
        "status": "passed",
        "parent_final_events": [[1, 30, 1]] if fault == "combined-reflection" else [],
        "producer_admission": {"input_fds": [], "configured_evdev": False},
        "final_pointer_events": [[2, 0, 7], [2, 1, -4]],
        "stock_result": "stock-evidence/emulator-probe.json",
        "source_withdrawal": source,
        "terminal_parent_disconnect": True,
    }
    for name, data in (
        ("source-withdrawal", source),
        ("final-withdrawal", terminal),
        ("combined-outcome", combined),
    ):
        (root / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")
