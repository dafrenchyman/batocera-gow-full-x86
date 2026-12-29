"""Preserve private original failures and durable recovery of lost responses."""

import copy
import os
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.delivery import preparation as image_preparation
from batocera_gow.host.native.delivery.admission import local_evidence_admission
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import (
    BuildSnapshot,
    DockerImages,
    LocalImages,
)
from tests.integration.local.native.delivery.receipt_fixtures import (
    ProcessTarget,
    assert_failed_receipt_retains_transfer,
    assert_private_transfer_report,
    bind_fixture_producer,
    fail_first_receipt_publication,
)


@pytest.mark.parametrize(
    "mode",
    [
        "pass",
        "failure",
        "lost-pass",
        "lost-failure",
        "lost-receipt",
        "lost-unpublished",
    ],
)
def test_real_transfer_retains_private_originals_without_public_envelope_leaks(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """Real child stderr and storage paths survive privately through final reduction."""
    failure, lost = mode.endswith("failure"), mode.startswith("lost")
    receipt_failure = {
        "lost-receipt": "RequestError",
        "lost-unpublished": "OSError",
    }.get(mode)
    transport, source_images, request, source, consumed = stream_inputs
    original_snapshot, original_config, _, artifacts = session_inputs
    expected = record(request["image_identity"])
    selected = bind_fixture_producer(
        snapshot=original_snapshot, expected=expected, source=source
    )
    config = replace(
        original_config,
        image=selected.image,
        target=transport.target,
        host_root=str(request["host_root"]),
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        selectors=(),
        session_required=False,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    marker = "private-stream-fixture:" + str(source.parent) + "/licensed-input\n"
    monkeypatch.setenv("BUILD_FIXTURE_SAVE_STDERR", marker)
    monkeypatch.setenv("BUILD_FIXTURE_LOAD_STDERR", marker)
    if failure:
        monkeypatch.setenv("BUILD_FIXTURE_LOAD_FAILURE", "1")
    if lost:
        monkeypatch.setenv("BUILD_FIXTURE_LOSE_LOAD_RESPONSE", "1")
    if mode == "lost-unpublished":
        fail_first_receipt_publication(artifacts, monkeypatch)
    if mode == "lost-receipt":
        monkeypatch.setenv("BUILD_FIXTURE_LOSE_RECEIPT_RESPONSE", "1")

    class SelectedImages(DockerImages):
        def inspect(self, image: str) -> dict[str, object]:
            assert image == expected["Id"]
            return copy.deepcopy(expected)

    def fixture_export(
        command: object, path: Path, *, byte_limit: int
    ) -> dict[str, object]:
        assert (command, byte_limit) == (
            tuple(source_images.command),
            config.image_byte_limit,
        )
        return local_evidence_admission(path)

    monkeypatch.setattr(image_preparation, "local_export_admission", fixture_export)

    target = ProcessTarget(
        transport=transport,
        host_root=config.host_root,
        source=source,
        mode=mode,
        context_path=artifacts.path / "run-context.json",
    )
    session = NativeSession(
        snapshot=selected,
        config=config,
        transport=target,
        images=SelectedImages(list(source_images.command)),
        artifacts=artifacts,
    )
    try:
        outcome = (
            pytest.raises(ImageDeliveryError) if failure or lost else nullcontext()
        )
        with outcome as caught, session:
            assert session.prepared is True
        assert target.stream_attempts == 1
        assert target.receipt_attempts == int(lost)
        assert target.transfer_cleanup_attempts == int(receipt_failure is None)
        if receipt_failure is not None:
            assert caught is not None
            assert_failed_receipt_retains_transfer(
                artifacts=artifacts,
                host_root=Path(config.host_root),
                source=source,
                original=caught.value,
                receipt_failure=receipt_failure,
            )
            assert consumed.exists()
            return
        assert_private_transfer_report(
            artifacts=artifacts,
            source=source,
            marker=marker,
            failure=failure,
            lost=lost,
        )
        assert consumed.exists() is not failure
    finally:
        artifacts.close()
