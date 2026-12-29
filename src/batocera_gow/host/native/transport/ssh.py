"""Checked source framing over the configured SSH boundary."""

import base64
import json
import shlex
import zlib

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.transport.delivered import DeliveredTransport
from batocera_gow.host.native.transport.sources import checked_loader, native_bundle
from batocera_gow.host.ssh_config import SSHConfig


class SSHTransport(DeliveredTransport):
    """Deliver maintained modules through the configured exact SSH boundary."""

    target_kind = "ssh"
    target_identity = None

    def __init__(self, config: SSHConfig, payload: str) -> None:
        """Borrow validated SSH settings and checked sources, never request code."""
        super().__init__()
        self.config = config
        self.target = config.target
        self.payload = payload
        bundle = native_bundle(payload)
        encoded = base64.b64encode(zlib.compress(json.dumps(bundle).encode("utf-8")))
        if len(encoded) + 1 > 4 * 1024**2:
            message = "Checked native source frame exceeds its finite bound"
            raise NativeError(message)
        self.source_frame = b"GOWSRC1\n" + len(encoded).to_bytes(4, "big") + encoded
        loader = checked_loader()
        self.remote_command = (
            "sudo -n python3 -I -B -c " + shlex.quote(loader) + " --stdin-bundle"
        )

    def observation_command(self) -> list[str]:
        """Use the same checked SSH loader for requests and owned observers."""
        return [*self.config.argv(), self.remote_command]

    def control_prefix(self) -> bytes:
        """Deliver checked modules on stdin before private control/image bytes."""
        return self.source_frame
