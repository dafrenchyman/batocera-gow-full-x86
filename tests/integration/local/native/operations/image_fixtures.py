"""Image fixtures."""

from batocera_gow.host.remote_payload.json_data import Json
from tests.integration.local.native.observations.protocol_fixtures import IMAGE


def image_observation() -> dict[str, Json]:
    """Describe a synthetic already-local image with the required ancestry."""
    return {
        "Id": IMAGE,
        "Config": {
            "Labels": {
                "org.opencontainers.image.revision": "d" * 40,
                "io.gow.full-x86.input.sha256": "e" * 64,
                "org.opencontainers.image.version": "43.1",
                "io.gow.full-x86.cpu-variant": "generic",
                "io.gow.full-x86.display-backend": "xwayland-openbox",
                "io.gow.full-x86.experimental": "true",
                "io.gow.full-x86.source.kind": "git",
                "io.gow.full-x86.build-id": "6" * 32,
            },
            "Entrypoint": [
                "/usr/bin/python3",
                "/opt/gow-full-x86/startup.py",
                "--",
                "/opt/gow-full-x86/entrypoint.sh",
            ],
            "Cmd": ["/opt/gow-full-x86/frontend.sh"],
        },
    }
