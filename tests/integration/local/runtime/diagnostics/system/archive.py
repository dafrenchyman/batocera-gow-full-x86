"""Transfer original failed-probe records through the packaged archive owner."""

import io
import json
import shutil
import tarfile
from pathlib import Path

import pytest

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.runtime.diagnostics.system.validation import validate_system_probe
from batocera_gow.runtime.integration_cases import get_case

from .fixtures import V43


class _ProbeArchiveChecks(PackagedChecks):
    """Retain a local failed-case archive without invoking Docker."""

    @classmethod
    def retain_probe_archive(cls, payload: bytes, artifacts: Artifacts) -> None:
        """Use the packaged check's fixed archive publication contract."""
        cls._retain_archive(payload, artifacts)


def retain_failed_probe(
    directory: Path, root: Path, *, diagnostic_failure: str | None = None
) -> Path:
    """Transfer fixed real evidence through the packaged archive owner and reader."""
    (directory / "integration-manifest.json").write_bytes(b"{}\n")
    (directory / "system-probe.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "case_id": "system/packaged-runtime",
                "selection": V43.record(),
                "status": "failed",
            }
        ),
        encoding="utf-8",
    )
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as archive:
        for name in (
            "integration-manifest.json",
            "system-probe.json",
            "system-operations.json",
            "system-progress.jsonl",
        ):
            archive.add(directory / name, arcname=name)
    artifacts = Artifacts(root, "0" * 32)
    try:
        _ProbeArchiveChecks.retain_probe_archive(payload.getvalue(), artifacts)
        retained = artifacts.path
    finally:
        artifacts.close()
    shutil.rmtree(directory)
    probe = json.loads((retained / "system-probe.json").read_bytes())
    if diagnostic_failure is None:
        validate_system_probe(
            definition=get_case("system/packaged-runtime"),
            row={"selection": V43.record(), "behavior": "failed"},
            probe=probe,
            directory=retained,
        )
    else:
        with pytest.raises(ValueError, match=diagnostic_failure):
            validate_system_probe(
                definition=get_case("system/packaged-runtime"),
                row={"selection": V43.record(), "behavior": "failed"},
                probe=probe,
                directory=retained,
            )
    return retained
