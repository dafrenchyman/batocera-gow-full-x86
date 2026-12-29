"""Run the real load protocol with fixture-only Docker and filesystem inputs."""

import json
import os
import signal
import sys
import time
from pathlib import Path
from unittest.mock import patch

# The checked provider loader has synthetic parents on an uninstalled target.
# This local-only peer needs the genuinely installed production helper instead.
for package_name in (
    "batocera_gow.host.native.delivery",
    "batocera_gow.host.native",
    "batocera_gow.host.remote_payload.native",
    "batocera_gow.host.remote_payload",
    "batocera_gow.host",
    "batocera_gow",
):
    package = sys.modules.get(package_name)
    if package is not None and package.__dict__.get("__path__") == []:
        del sys.modules[package_name]

import batocera_gow.host.remote_payload.native.request as target_request  # noqa: E402 - restore real installed parents after the isolated loader.
from batocera_gow.common.records import record  # noqa: E402 - checked parent restoration must precede package imports.
from batocera_gow.common.storage import admit_storage, storage_observation  # noqa: E402 - same installed fixture boundary.
from batocera_gow.host.native.delivery.errors import ImageDeliveryError  # noqa: E402 - restored installed fixture boundary.
from batocera_gow.host.remote_payload.native import image_receiver as remote  # noqa: E402 - request import restores real installed parents first.
from batocera_gow.host.remote_payload.native.image_receiver import receive_image  # noqa: E402 - same installed fixture boundary.
from batocera_gow.host.remote_payload.native.request import read_request  # noqa: E402 - same installed fixture boundary.
from batocera_gow.host.remote_payload.native.target import (  # noqa: E402 - same installed fixture boundary.
    Operations,
)


class FixtureOperations(Operations):
    """Replace daemon discovery only, retaining real pipes, files and admission."""

    def image_storage(self) -> dict[str, object]:
        """The tiny fixture uses its owned receipt filesystem, not a daemon store."""
        root = Path(os.environ["BUILD_FIXTURE_ARCHIVE_RECEIPT"]).parent
        observed = {"fixture": storage_observation(root)}
        return {
            "admission": admit_storage(
                observed, {"load": {"fixture": {"bytes": 65536, "inodes": 8}}}
            )
        }

    def verified_image(self) -> dict[str, object]:
        """Inspect the identity the real fixture loader derived from consumed TAR."""
        values = json.loads(self.docker("image", "inspect", str(self.request["image"])))
        return record(values[0])


def _receive(request: dict[str, object]) -> int:
    operations = FixtureOperations(request)
    state = operations.state()
    try:
        result = receive_image(
            operations=operations, state=state, pin=record(request["pin"])
        )
    except ImageDeliveryError as error:
        response: dict[str, object] = {"ok": False, "delivery_failure": error.facts}
        exit_code = 1
    else:
        response = {"ok": True, "result": result}
        exit_code = 0
    if os.environ.get("BUILD_FIXTURE_LOSE_LOAD_RESPONSE"):
        return 255
    if not exit_code:
        time.sleep(float(str(request.get("fixture_response_delay", 0))))
    json.dump(response, sys.stdout)
    sys.stdout.flush()
    if not exit_code and request.get("fixture_response") == "no-exit":
        os.close(1)
        os.close(2)
        signal.pause()
    return exit_code


def main() -> int:
    """Read one header without read-ahead, then let production consume the body."""
    if os.environ.get("BUILD_FIXTURE_NATIVE_MAIN"):
        with patch.object(target_request, "Operations", FixtureOperations):
            return target_request.main()
    request = read_request()
    if request.get("receipt_only") is True:
        receipt = FixtureOperations(request).dispatch()
        if os.environ.get("BUILD_FIXTURE_LOSE_RECEIPT_RESPONSE"):
            return 255
        json.dump({"ok": True, "result": receipt}, sys.stdout)
        return 0
    if request.get("fixture_byte_limit") is not None:
        remote.MAX_IMAGE_BYTES = int(str(request["fixture_byte_limit"]))
    policy = sys.modules["batocera_gow.host.native.delivery.archive"].__dict__
    if request.get("fixture_name_memory_limit") is not None:
        policy["NAME_MEMORY_BYTES"] = int(str(request["fixture_name_memory_limit"]))
    if request.get("fixture_min_image_inodes") is not None:
        policy["MIN_IMAGE_INODES"] = int(str(request["fixture_min_image_inodes"]))
    if request.get("fixture_response") == "early-success":
        json.dump(
            {
                "ok": True,
                "result": {
                    "image": request["image"],
                    "identity": request["image_identity"],
                    "pipeline": {
                        "load_exit": 0,
                        "stdin_eof": True,
                        "stdout_eof": True,
                        "stderr_eof": True,
                        "load_descendants_settled": True,
                        "wire_bytes": 0,
                        "raw_bytes": 0,
                    },
                },
            },
            sys.stdout,
        )
        return 0
    if request.get("fixture_response") == "exit-after-json":
        sys.stdout.write('{"ok":true,"result":{"image":"fixture"}}')
        return 23
    return _receive(request)


if __name__ == "__main__":
    raise SystemExit(main())
