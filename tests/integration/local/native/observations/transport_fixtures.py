"""Observe original resource transport fixtures."""

import base64
import json

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)


def assert_transport_failure(
    response: dict[str, object], *, error_class: str, error_number: int | None
) -> None:
    """Require the original typed root refusal, not an arbitrary truthy value."""
    failure = response["transport_inspection_failure"]
    assert isinstance(failure, dict)
    assert failure["operation"] == "inspect-transport-root"
    assert failure["class"] == error_class
    assert failure["errno"] == error_number


def assert_collection_lifecycle(observed: dict[str, object], backend: str) -> None:
    """No pre-seed proof is invented; bound legacy durable evidence stays strict."""
    lifecycle = observed["lifecycle"]
    assert isinstance(lifecycle, dict)
    pending = lifecycle["pending"]
    assert isinstance(pending, dict)
    assert set(pending) == {"files", "unavailable", "collection_failures"}
    assert pending["collection_failures"] == []
    files = pending["files"]
    assert isinstance(files, dict)
    assert set(files) == {"startup.json"}
    assert base64.b64decode(str(files["startup.json"])) == b'{"phase":"ready"}'
    early = lifecycle["bound_without_app"]
    assert isinstance(early, dict)
    assert "transport_inspection_failure" not in early
    legacy = backend == "xwayland-openbox"
    assert ("transport_root" in early) is legacy
    if legacy:
        collected = observed["collection"]
        assert isinstance(collected, dict)
        assert early["transport_root"] == collected["transport_root"]
    invalid_early = lifecycle["invalid_non_none_without_app"]
    assert isinstance(invalid_early, list)
    for response in invalid_early:
        assert isinstance(response, dict)
        if legacy:
            assert_transport_failure(
                response, error_class="NativeError", error_number=None
            )
        else:
            assert "transport_inspection_failure" not in response
        assert "transport_root" not in response
    invalid_report = lifecycle["invalid_with_app"]
    assert isinstance(invalid_report, list)
    for response in invalid_report:
        assert isinstance(response, dict)
        assert_transport_failure(response, error_class="NativeError", error_number=None)
        assert "transport_root" not in response


def assert_malformed_transport_rejected(
    collected: dict[str, object], backend: str
) -> None:
    """The real retained malformed payload cannot pass either public host reducer."""
    root = collected["transport_root"]
    assert isinstance(root, dict)
    assert root["receipt"] is None
    assert base64.b64decode(str(root["bytes_base64"])) == b"not-json"
    files = collected["files"]
    assert isinstance(files, dict)
    consumers = json.loads(base64.b64decode(str(files["transport-probe.json"])))
    release, observer = (
        ("43.1", "x11") if backend == "xwayland-openbox" else ("44", "wayland")
    )
    with pytest.raises(NativeError):
        validate_native_transport(
            {"binding": root["binding"], "root": root, "consumers": consumers},
            expected={"release": release, "backend": observer},
        )
