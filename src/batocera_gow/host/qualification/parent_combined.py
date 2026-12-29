"""Retained combined parent and stock input lifecycle admission."""

import json
import signal
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.validation.stock_completion import (
    validate_stock_game_stop,
)

PARENT_MENU_ACTIONS = 2


def validate_parent_combined(directory: Path) -> None:
    """Require retained stock actions, independent callback and both withdrawals."""
    combined = record(
        json.loads(read_private_artifact(directory / "combined-outcome.json"))
    )
    source = record(
        json.loads(read_private_artifact(directory / "source-withdrawal.json"))
    )
    terminal = record(
        json.loads(read_private_artifact(directory / "final-withdrawal.json"))
    )
    probe = record(
        json.loads(
            read_private_artifact(directory / "stock-evidence/emulator-probe.json")
        )
    )
    receipt = record(
        json.loads(
            read_private_artifact(
                directory / "stock-evidence/stock-game-stop-receipt.json"
            )
        )
    )
    admission = record(combined.get("producer_admission"))
    checkpoint = record(probe.get("parent_input_checkpoint"))
    transition = record(probe.get("transition"))
    menus = [record(item) for item in sequence(probe.get("menu_chords"))]
    final = record(
        json.loads(
            read_private_artifact(directory / "held-source/final-observation.json")
        )
    )
    owner = record(
        json.loads(
            read_private_artifact(directory / "held-source/probe-owner-loss.json")
        )
    )
    session = record(
        json.loads(read_private_artifact(directory / "held-source/session-exit.json"))
    )
    cleanup = record(
        json.loads(
            read_private_artifact(directory / "held-source/consumer-cleanup.json")
        )
    )
    before = record(source.get("parent_before"))
    after = record(source.get("parent_after"))
    if (
        any(
            item.get("schema") != 1 or item.get("status") != "passed"
            for item in (combined, source, terminal)
        )
        or combined.get("parent_final_events") != []
        or admission.get("input_fds") != []
        or admission.get("configured_evdev") is not False
        or combined.get("final_pointer_events") != [[2, 0, 7], [2, 1, -4]]
        or combined.get("stock_result") != "stock-evidence/emulator-probe.json"
        or combined.get("source_withdrawal") != source
        or combined.get("terminal_parent_disconnect") is not True
        or source.get("held_guide") is not True
        or source.get("parent_keys_preserved") is not True
        or before.get("held") not in ([30], [4])
        or before.get("buttons") != 1
        or after.get("held") != before.get("held")
        or after.get("buttons") != 1
        or terminal.get("held_parent") != {"held": after.get("held"), "buttons": 1}
        or final.get("schema") != 1
        or final.get("events") != [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
        or owner.get("schema") != 1
        or owner.get("returncode") != -signal.SIGKILL
        or owner.get("release_sent_by_fixture") is not False
        or session.get("schema") != 1
        or session.get("parent_terminal_requested") is not True
        or type(session.get("returncode")) is not int
        or session.get("returncode") not in (0, 1)
        or cleanup.get("returncode") != session.get("returncode")
        or cleanup.get("absent") is not True
        or cleanup.get("forced_stop") is not False
        or any(
            item.get(key) is not True
            for item in (source, terminal)
            for key in ("reader_enodev", "node_absent", "sysfs_absent")
        )
        or terminal.get("scope")
        != "terminal parent display teardown after successful stock lifecycle"
        or probe.get("status") != "passed"
        or probe.get("system") != "mrboom"
        or checkpoint.get("status") != "passed"
        or checkpoint.get("original_emulator_live") is not True
        or len(menus) != PARENT_MENU_ACTIONS
        or any(
            menu.get("events") != [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
            or menu.get("shortcut_api_used") is not False
            or menu.get("neutral") is not True
            for menu in menus
        )
        or transition.get("same_emulator_exited") is not True
        or type(transition.get("launcher_code")) is not int
        or transition.get("launcher_code") != 0
        or transition.get("forced_teardown") is not False
    ):
        message = "Combined parent/stock input evidence incomplete"
        raise NativeError(message)
    validate_stock_game_stop(
        probe,
        receipt,
        arguments=[
            "gameStop",
            "mrboom",
            "libretro",
            "mrboom",
            "/userdata/roms/mrboom/MrBoom.libretro",
        ],
    )
