"""Real provider callbacks retain private bytes and unresolved settlement."""

import base64
import json
import socket
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.renderer_provider_observation import (
    ProviderObservation,
    ProviderObservationError,
)

from .callback_fixtures import CallbackTransport, callback_owner
from .process_fixtures import HELPERS


def test_real_owner_callback_retains_child_bytes_and_rejects_missed_target(
    tmp_path: Path,
) -> None:
    """The actual callback publishes independent child facts, never a GPU pass."""
    with Artifacts(tmp_path / "evidence", uuid4().hex) as artifacts:
        owner = callback_owner(artifacts)
        owner.transport = CallbackTransport(artifacts.path)
        case = NativeCase(
            name="psx-duckstation",
            case_id=uuid4().hex,
            token=uuid4().hex,
            payload={},
            runner={},
            report={"status": "passed"},
        )
        owner.begin_observation(case)
        owner.finish_observation(case)
        saved = json.loads(
            read_private_artifact(
                artifacts.path / "psx-duckstation-provider-observer-private.json"
            )
        )
        assert (
            base64.b64decode(saved["stderr_base64"])
            == b"unclassified provider fixture bytes\x00\xff\n"
        )
        assert (
            json.loads(base64.b64decode(saved["stdout_base64"]))["result"]["coverage"]
            == "missed"
        )
        assert saved["exchange"]["exit_observed"] is True
        assert saved["exchange"]["stdout_eof"] is True
        assert saved["exchange"]["stderr_eof"] is True
        assert saved["exchange"]["settled"] is True
        assert case.provider_settled is True
        assert case.diagnostic_failures[0]["operation"] == "acquire-renderer-provider"


@pytest.mark.parametrize("publication_available", [True, False])
def test_real_owner_callback_preserves_unsettled_failure_and_partial_output(
    tmp_path: Path,
    *,
    publication_available: bool,
) -> None:
    """Original unsettled child failure survives publication refusal and cleanup."""
    limits = ArtifactLimits() if publication_available else ArtifactLimits(artifact=128)
    with Artifacts(tmp_path / "evidence", uuid4().hex, limits=limits) as artifacts:
        owner = callback_owner(artifacts)
        with tempfile.TemporaryDirectory(prefix="g13c.", dir="/tmp") as temporary:
            address = str(Path(temporary) / "ready.sock")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(address)
                listener.listen(1)
                listener.settimeout(2)
                observer = ProviderObservation(
                    command=[
                        sys.executable,
                        "-S",
                        str(HELPERS / "provider_exchange.py"),
                        "partial-held",
                    ],
                    request={"action": "provider-observe", "ready_socket": address},
                    deadline=time.monotonic() + 3,
                )
                case = NativeCase(
                    name="psx-duckstation",
                    case_id=uuid4().hex,
                    token=uuid4().hex,
                    payload={},
                    runner={},
                    report={"status": "passed"},
                    provider_observer=observer,
                )
                try:
                    connection, _address = listener.accept()
                    with connection:
                        connection.settimeout(2)
                        assert connection.recv(6) == b"ready\n"
                        observer.limit_deadline(time.monotonic() - 1)
                        with pytest.raises(
                            NativeError, match="settlement is unresolved"
                        ) as caught:
                            owner.finish_observation(case)
                        assert isinstance(
                            caught.value.__cause__, ProviderObservationError
                        )
                        assert (
                            owner.interrupted
                            == "Provider observer settlement is unresolved"
                        )
                        assert case.provider_settled is False
                        assert not (
                            artifacts.path
                            / "psx-duckstation-provider-observer-private.json"
                        ).exists()
                        if publication_available:
                            assert (
                                artifacts.path
                                / (
                                    "psx-duckstation-"
                                    "provider-observer-partial-private.json"
                                )
                            ).is_file()
                        else:
                            assert any(
                                failure["operation"] == "retain-provider-partial-output"
                                for failure in case.diagnostic_failures
                            )
                    result = observer.finish(abort=True, cleanup_timeout=2)
                    assert result["stdout"] == b"{private incomplete provider payload"
                    assert (
                        result["stderr"]
                        == b"unclassified provider fixture bytes\x00\xff\n"
                    )
                    assert result["exchange"]["settled"] is True
                    if publication_available:
                        owner.finish_observation(case, abort=True)
                        saved = json.loads(
                            read_private_artifact(
                                artifacts.path
                                / "psx-duckstation-provider-observer-private.json"
                            )
                        )
                        assert (
                            base64.b64decode(saved["stdout_base64"]) == result["stdout"]
                        )
                        assert (
                            base64.b64decode(saved["stderr_base64"]) == result["stderr"]
                        )
                        assert case.provider_settled is True
                        assert (
                            owner.interrupted
                            == "Provider observer settlement is unresolved"
                        )
                finally:
                    observer.finish(abort=True, cleanup_timeout=2)
