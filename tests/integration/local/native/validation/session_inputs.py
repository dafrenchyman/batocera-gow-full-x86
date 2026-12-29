"""Clock and stock-path inputs for modeled native session fixtures."""

import stat


class FakeClock:
    """Advance deadlines without sleeps or wall-clock timing assertions."""

    def __init__(self) -> None:
        """Start the modeled monotonic clock at zero seconds."""
        self.value: float = 0.0

    def now(self) -> float:
        """Return deterministic monotonic seconds."""
        return self.value

    def sleep(self, seconds: float) -> None:
        """Advance exactly the requested finite observation interval."""
        self.value += seconds


def fixture_inventory(*paths: str) -> dict[str, object]:
    """Declare synthetic installed paths without content fingerprints."""
    return {
        path: {
            "type": stat.S_IFREG,
            "mode": 0o644,
            "uid": 0,
            "gid": 0,
            "size": 1,
            "link": "",
        }
        for path in paths
    }
