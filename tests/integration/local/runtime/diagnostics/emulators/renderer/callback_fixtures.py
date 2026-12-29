"""Own the real provider callback with effect-refusing retained transport."""

import sys
from pathlib import Path
from uuid import uuid4

from batocera_gow.host.native.acquisition.provider import (
    settle_provider,
    start_provider,
)
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.retained import RetainedEvidence
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.selection import LEGACY_SELECTION

from .process_fixtures import HELPERS


class CallbackTransport(RetainedEvidence):
    """Refuse native effects while running a real finite observation child."""

    def observation_command(self) -> list[str]:
        """Use the maintained private protocol failure fixture, never SSH/root."""
        return [sys.executable, "-S", str(HELPERS / "provider_exchange.py"), "missed"]

    def control_prefix(self) -> bytes:
        """The direct owned fixture has no delivered source bundle."""
        return b""


class CallbackCoordinator(Coordinator):
    """Exercise provider callbacks without starting a native session."""

    def begin_observation(self, case: NativeCase) -> None:
        """Invoke the owned child with the configured observation command."""
        start_provider(coordinator=self, case=case)

    def finish_observation(self, case: NativeCase, *, abort: bool = False) -> None:
        """Retain settlement and private child bytes through the real callback."""
        settle_provider(coordinator=self, case=case, abort=abort)


def callback_owner(artifacts: Artifacts) -> CallbackCoordinator:
    """Construct the real callback owner with effect-refusing retained transport."""
    project = Path(__file__).resolve().parents[7]
    config = NativeConfig(
        target_kind="ssh",
        target="fixture-only",
        target_identity=None,
        image="sha256:" + "a" * 64,
        source="worktree",
        stock_sha256="b" * 64,
        roots=None,
        inventory={"/usr/bin/python3": {}},
        render_node=None,
        video_caps=None,
        selectors=("system/packaged-runtime",),
        session_required=False,
        project_root=project,
        image_selection=LEGACY_SELECTION,
        build_id="c" * 32,
        catalog=load_catalog(
            project / "tests/assets/media/stock-es_systems-v43.1.cfg",
            selection=LEGACY_SELECTION,
        ),
    )
    return CallbackCoordinator(
        config=config,
        transport=RetainedEvidence(artifacts.path),
        clock=SystemClock(),
        artifacts=artifacts,
        run_id=uuid4().hex,
    )
