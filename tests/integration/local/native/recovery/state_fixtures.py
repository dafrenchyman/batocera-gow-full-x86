"""Independent owned recovery state and genuine saved reservations."""

import uuid
from pathlib import Path

from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.coordination import Coordinator


def recovery_host(tmp_path: Path) -> tuple[Path, Path]:
    """Prepare independent owned state and protected operator bytes."""
    host_root = tmp_path / "host"
    host_root.mkdir(mode=0o700)
    foreign = host_root / "protected-foreign"
    foreign.write_bytes(b"operator-state")
    return host_root, foreign


def allocate_recovery_case(coordinator: Coordinator) -> Path:
    """Allocate a genuine owned reservation through the maintained coordinator."""
    case = NativeCase(
        name="image-reservation",
        case_id=uuid.uuid4().hex + "-reservation",
        token=uuid.uuid4().hex + uuid.uuid4().hex,
        payload={},
        runner={},
    )
    coordinator.call(
        action="image_allocate", deadline=coordinator.clock.now() + 2, case=case
    )
    return Path(coordinator.config.host_root) / "test-runs" / case.case_id
