"""Modeled native coordination fixtures; never target acceptance evidence."""

import dataclasses
import json
import sys
from pathlib import Path

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import Budgets, NativeConfig
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native_request import Exchange, RequestError, exchange
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.session_inputs import fixture_inventory
from tests.integration.local.native.validation.session_world import World


class FixtureTransport:
    """Carry modeled native observations through a real finite child and pipes.

    Only transport settlement is actual process evidence. The World still supplies
    synthetic native observations, never native hardware acceptance.
    """

    target_kind = "ssh"
    target = "test-target"
    target_identity = None

    def __init__(self, world: World) -> None:
        """Borrow the independent producer without changing its modeled outcomes."""
        self.world = world
        self.last_exchange: Exchange | None = None

    def observation_command(self) -> list[str]:
        """Run the finite provider wire fixture, which never reports a GPU pass."""
        helper = (
            Path(__file__).parents[2] / "runtime/diagnostics/emulators/probe_helpers"
        )
        return [sys.executable, "-S", str(helper / "provider_exchange.py"), "missed"]

    def control_prefix(self) -> bytes:
        """The local fixture executable needs no delivered source bundle."""
        return b""

    def response(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Produce a modeled reply before handing it to the finite wire child."""
        return self.world.request(value, timeout)

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Publish the complete produced response and observe exit plus both EOFs."""
        self.last_exchange = None
        try:
            result = self.response(value, timeout)
            self.last_exchange = exchange(
                [
                    sys.executable,
                    str(
                        Path(__file__).parents[1]
                        / "transport/executable_fixtures/native_request_child.py"
                    ),
                    "echo-result",
                ],
                json.dumps(result).encode(),
                timeout=timeout,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            raise
        received = record(json.loads(self.last_exchange.stdout))
        self.last_exchange = dataclasses.replace(
            self.last_exchange,
            facts={**self.last_exchange.facts, "payload_received": True},
        )
        return received


def config(
    selectors: tuple[str, ...] = ("frontend/full", "transport/lifecycle"),
) -> NativeConfig:
    """Keep finite tiny fake-clock budgets independent of native timing claims."""
    return NativeConfig(
        "sha256:" + "a" * 64,
        "worktree",
        "c" * 64,
        ContentRoots("/library", "/library/bios"),
        fixture_inventory(
            "/opt/gow-full-x86/runtime.py",
            *(
                (
                    "/opt/gow-full-x86/suite-gamepad.json",
                    "/opt/gow-full-x86/suite-es-input.cfg",
                    "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroGenerator.py",
                    "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroControllers.py",
                    "/usr/bin/retroarch",
                    "/usr/bin/udevadm",
                    "/usr/lib/libSDL2-2.0.so.0.3200.8",
                    "/lib/libudev.so.1.6.3",
                    "/usr/lib/libretro/fceumm_libretro.so",
                    "/usr/share/libretro/info/fceumm_libretro.info",
                    "/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py",
                )
                if "nes/fceumm" in selectors
                else ()
            ),
        ),
        "/dev/dri/renderD128",
        "video/x-raw",
        selectors=selectors,
        project_root=Path.cwd(),
        catalog=load_catalog(),
        target_kind="ssh",
        target="test-target",
        target_identity=None,
        budgets=Budgets(
            call=2,
            create=3,
            startup=4,
            scenario=4,
            evidence=3,
            cleanup=4,
            poll=0.5,
            lease=1,
        ),
        image_selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
        build_id="e" * 32,
    )


def execute(
    tmp_path: Path,
    world: World,
    *,
    selectors: tuple[str, ...] = ("frontend/full", "transport/lifecycle"),
    native_config: NativeConfig | None = None,
    transport: FixtureTransport | None = None,
) -> tuple[Coordinator, dict[str, object]]:
    """Exercise the public coordinator and real artifact publication together."""
    run_id = "1" * 32
    artifacts = Artifacts(tmp_path / "output", run_id)
    coordinator = Coordinator(
        native_config or config(selectors),
        FixtureTransport(world) if transport is None else transport,
        world.clock,
        artifacts,
        run_id,
    )
    try:
        return coordinator, coordinator.run()
    finally:
        artifacts.close()
