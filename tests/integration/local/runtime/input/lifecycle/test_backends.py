"""Exercise public lifecycle requests around modeled process/kernel boundaries.

Files, FD identities and independent receipt publication are real. Only the
external stock process table, input device and netlink operations are modeled;
these tests do not qualify a native route or execute a privileged notification.
"""

import pytest

import batocera_gow.runtime.input.lifecycle as input_lifecycle
from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.runtime.input.lifecycle.fixtures import (
    Final,
    Monitor,
    Process,
)

V44 = ImageSelection("44", "v3", "stock-labwc")


@pytest.mark.parametrize("backend", ["duckstation", "xenia-canary", "xemu"])
def test_production_selected_backend_discovers_and_completes_without_registration(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
) -> None:
    """Ordinary gameStart and tick must discover native and server-parented Wine."""
    owner, final, commands, _monitor = service
    system = {"duckstation": "psx", "xenia-canary": "xbox360", "xemu": "xbox"}[backend]
    rom = f"/userdata/roms/{system}/private-media"
    arguments = ["gameStart", system, backend, backend, rom]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        system,
        "-rom",
        rom,
    ]
    commands[300] = [*commands[300][:2], *arguments]
    executable = "/usr/bin/duckstation-qt"
    commands[400] = [executable, "-batch", "-nogui", "--", rom]
    if backend == "xenia-canary":
        Process.parents[400] = 1
        executable = StockContract(V44).wine_preloader
        commands[400] = [str(xenia_process.CANARY), rom]
    elif backend == "xemu":
        executable = "/usr/bin/xemu"
        commands[400] = [
            executable,
            "-config_path",
            "/userdata/system/configs/xemu/xemu.toml",
        ]
    Process.executables[400] = executable
    monkeypatch.setattr(
        xenia_process,
        "selected_process",
        lambda pid, selected, *, selection, uid: (
            pid == 400 and selected == rom and selection == V44 and uid == 1000
        ),
    )
    assert owner.event(Process(300), arguments)["accepted"] is True
    owner.tick()
    assert owner.emulator_identity is not None
    assert owner.emulator_identity["pid"] == 400
    assert owner.emulator_identity["argv"] == commands[400]
    pinned = owner.emulator
    owner.tick()
    assert owner.emulator is pinned
    Process.alive.remove(400)
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    receipt = owner.event(Process(300), arguments)
    assert receipt["status"] == "passed"
    assert receipt["emulator_exited"] is True
    assert receipt["default_context_reset"] is True
    assert final.publisher.notifications == ["change"]


@pytest.mark.parametrize("fault", ["ambiguous", "stale", "wrong-account"])
def test_production_discovery_refuses_ambiguous_or_unowned_exact_wine_actors(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """No exact-prefix scan may choose the first match or adopt prelaunch state."""
    owner, final, commands, _monitor = service
    rom = "/userdata/roms/xbox360/private.iso"
    arguments = ["gameStart", "xbox360", "xenia-canary", "xenia-canary", rom]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        "xbox360",
        "-rom",
        rom,
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [str(xenia_process.CANARY), rom]
    Process.parents[400] = 1
    Process.executables[400] = StockContract(V44).wine_preloader
    if fault == "ambiguous":
        commands[401] = list(commands[400])
        Process.parents[401] = 1
        Process.executables[401] = Process.executables[400]
        Process.alive.add(401)
    elif fault == "stale":
        Process.starts[400] = 1000
    monkeypatch.setattr(
        xenia_process,
        "selected_process",
        lambda pid, selected, *, selection, uid: (
            pid in (400, 401) and selected == rom and selection == V44 and uid == 1000
        ),
    )
    owner.event(Process(300), arguments)
    if fault == "wrong-account":

        def refuse_account(**_kwargs: object) -> None:
            message = "Application account changed"
            raise PermissionError(message)

        monkeypatch.setattr(input_lifecycle, "verify_application", refuse_account)
    owner.tick()
    assert owner.emulator is None
    assert owner.pin_refusal is not None
    assert 400 in Process.closed
    if fault == "ambiguous":
        assert 401 in Process.closed
        del commands[401]
    owner.tick()
    assert owner.emulator is None
    Process.alive.discard(400)
    Process.alive.discard(401)
    monkeypatch.setattr(input_lifecycle, "verify_application", lambda **_kwargs: None)
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    with pytest.raises(PermissionError, match="pinned emulator death"):
        owner.event(Process(300), arguments)
    assert final.publisher.notifications == []


@pytest.mark.parametrize("altered", [False, True])
def test_duckstation_hook_pins_only_the_exact_stock_native_command(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    *,
    altered: bool,
) -> None:
    """A PSX hook cannot wake another emulator or an altered generated command."""
    owner, final, commands, _monitor = service
    arguments = [
        "gameStart",
        "psx",
        "duckstation",
        "duckstation",
        "/userdata/roms/psx/private.chd",
    ]
    commands[200] = [
        "/usr/bin/python",
        "/usr/bin/batocera-launch",
        "-system",
        "psx",
        "-rom",
        arguments[-1],
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [
        "/usr/bin/duckstation-qt",
        "-batch",
        "-nogui",
        "--",
        arguments[-1],
    ]
    Process.executables[400] = "/usr/bin/duckstation-qt"
    if altered:
        commands[400].insert(1, "-visual")
    assert owner.event(Process(300), arguments)["accepted"] is True
    owner.tick()
    if altered:
        assert owner.emulator is None
        assert final.publisher.notifications == []
        return
    assert owner.emulator is not None
    Process.alive.remove(400)
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    receipt = owner.event(Process(300), arguments)
    assert receipt["status"] == "passed"
    assert receipt["arguments"] == arguments
    assert receipt["emulator_exited"] is True
    assert receipt["neutral"] is True
    assert final.publisher.notifications == ["change"]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "metadata",
        "alternate-config",
        "extra-argument",
        "foreign-launcher",
        "replaced",
    ],
)
def test_xemu_stock_hook_refuses_metadata_or_changed_launch_actor(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    fault: str,
) -> None:
    """Only the exact stock game actor can earn an independent completion receipt."""
    owner, final, commands, _monitor = service
    arguments = ["gameStart", "xbox", "xemu", "xemu", "/userdata/roms/xbox/private.iso"]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        "xbox",
        "-rom",
        arguments[-1],
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [
        "/usr/bin/xemu",
        "-config_path",
        "/userdata/system/configs/xemu/xemu.toml",
    ]
    Process.executables[400] = "/usr/bin/xemu"
    if fault == "metadata":
        commands[400] = ["/usr/bin/xemu", "-version"]
    elif fault == "alternate-config":
        commands[400][-1] = "/userdata/system/configs/xemu/other.toml"
    elif fault == "extra-argument":
        commands[400].append("-version")
    elif fault == "foreign-launcher":
        Process.parents[400] = 1
    assert owner.event(Process(300), arguments)["accepted"] is True
    owner.tick()
    if fault in ("metadata", "alternate-config", "extra-argument", "foreign-launcher"):
        assert owner.emulator is None
        assert final.publisher.notifications == []
        return
    assert owner.emulator is not None
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    if fault == "replaced":
        Process.starts[400] = 4001
        owner.tick()
        with pytest.raises(PermissionError):
            owner.event(Process(300), arguments)
        assert final.publisher.notifications == []
    else:
        Process.alive.remove(400)
        receipt = owner.event(Process(300), arguments)
        assert receipt["status"] == "passed"
        assert receipt["arguments"] == arguments
        assert receipt["emulator_exited"] is True
        assert receipt["default_context_reset"] is True
        assert final.publisher.notifications == ["change"]
