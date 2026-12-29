"""Review pinned original case evidence without mutating its session index."""

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native import session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.reports.case_review import review_saved_case
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.reports.saved_context import compatible_context
from batocera_gow.host.native.reports.saved_origins import read_bound_case_report
from batocera_gow.host.native.reports.session_review import (
    ReviewBuild,
    apply_session_reviews,
)
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)


def test_session_review_reopens_pinned_original_and_publishes_compact_result(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Record real retained review without approving an edited or foreign case."""
    snapshot, _, images, artifacts = session_inputs
    identifier = "frontend/full"
    config = replace(
        matrix_config(),
        build_id=snapshot.build_id,
        selectors=(identifier, "transport/lifecycle"),
    )
    world = SessionWorld()
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    try:
        with NativeSession(
            snapshot, config, FixtureTransport(world), images, artifacts
        ) as session:
            assert session.run(identifier)["status"] == "visual review pending"
        aggregate = artifacts.path / "session-report.json"
        before = aggregate.read_bytes()
        index = json.loads(before)
        origin, _ = read_bound_case_report(
            root=artifacts.path,
            binding=index["report_evidence"][identifier],
            case_id=identifier,
            read_current=validate_saved_run,
        )
        original = origin.read_bytes()
        judgments: dict[str, object] = {
            "frontend-ready.png": {
                "accepted": True,
                "content": "frontend menu",
                "description": "The frontend system carousel is visible before input.",
            }
        }
        review = review_saved_case(
            report_path=origin,
            case_id=identifier,
            reviewer="agent:fixture",
            judgments=judgments,
        )
        with Artifacts(tmp_path / "resumed", "b" * 32) as derived:
            result = apply_session_reviews(
                build=ReviewBuild(
                    snapshot=snapshot,
                    build_id=snapshot.build_id,
                    selection=config.image_selection,
                ),
                session_path=aggregate,
                reviewed_paths=(review,),
                stock_manifest=snapshot.root / "output/build.json",
                artifacts=derived,
            )
            assert result["status"] == "passed"
            assert result["packaged_acceptance"] is True
            assert result["full_regression_gate"] is False
            assert "reports" not in result
            assert (
                record(sequence(result["cases"])[0])["visual_acceptance"] == "accepted"
            )
            assert validate_saved_run(derived.path / "session-report.json") == result
        assert origin.read_bytes() == original
        assert aggregate.read_bytes() == before
        changed_context = json.loads((artifacts.path / "run-context.json").read_bytes())
        changed_context["configuration"]["selectors"] = ["transport/lifecycle"]
        with pytest.raises(NativeError, match="prepared scope"):
            compatible_context(changed_context, session=True)
        index["report_evidence"][identifier]["path"] = str(origin)
        aggregate.write_bytes(json.dumps(index).encode())
        with pytest.raises(NativeError, match="escapes"):
            compose_saved_runs((aggregate,), require=(identifier,))
        aggregate.write_bytes(before)
        metadata = origin.stat()
        origin.write_bytes(original.replace(b'"frontend/full"', b'"frontend/mull"', 1))
        os.utime(origin, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        with pytest.raises(NativeError, match="artifact changed"):
            validate_saved_run(aggregate)
        with Artifacts(tmp_path / "resumed", "c" * 32) as refused:
            with pytest.raises(NativeError, match="artifact changed"):
                apply_session_reviews(
                    build=ReviewBuild(
                        snapshot=snapshot,
                        build_id=snapshot.build_id,
                        selection=config.image_selection,
                    ),
                    session_path=aggregate,
                    reviewed_paths=(review,),
                    stock_manifest=snapshot.root / "output/build.json",
                    artifacts=refused,
                )
            assert not (refused.path / "session-report.json").exists()
    finally:
        artifacts.close()
