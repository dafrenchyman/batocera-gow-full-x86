"""Read-only saved commands preserve public allowlists and original target identity."""

import json
import uuid
from pathlib import Path
from typing import NoReturn

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.reports.public_summary import (
    export_public_summary,
    public_summary,
)
from batocera_gow.host.native.reports.saved import compose_saved_runs
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import DockerImages
from tests.integration.local.native.reports.producer_fixtures import (
    Producer,
    original_bytes,
)


def test_explicit_export_is_only_the_public_allowlist_and_never_overwrites(
    tmp_path: Path,
    retained_producer: Producer,
) -> None:
    """Export only public fields without touching or overwriting retained input."""
    path, _world = retained_producer(tmp_path / "private", ("transport/lifecycle",))
    report = compose_saved_runs((path,), require=("transport/lifecycle",))
    report["private_error"] = "private-media-and-cookie-marker"
    row = record(sequence(report["cases"])[0])
    row["visual_acceptance"] = {"private": "private-media-and-cookie-marker"}
    before = original_bytes(path.parent)
    output = tmp_path / "shareable.json"
    export_public_summary(output, report)
    public = json.loads(output.read_bytes())
    assert public == public_summary(report)
    assert "private-media-and-cookie-marker" not in output.read_text(encoding="utf-8")
    assert "original_runs" not in public
    assert "case_origins" not in public
    assert original_bytes(path.parent) == before
    with pytest.raises(FileExistsError):
        export_public_summary(output, report)


@pytest.mark.parametrize("changed", ["target", "target_kind", "target_identity"])
def test_foreground_target_binding_cannot_change_after_original_commit(
    tmp_path: Path, changed: str
) -> None:
    """Reject target rebinding without changing the committed original context."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "target": "local",
                "target_kind": "local",
                "target_identity": {"machine_id": "a" * 32},
            },
        )
        path = artifacts.path / "run-context.json"
        original = path.read_bytes()
        try:
            if changed == "target_identity":
                identity = context.state["target_identity"]
                assert isinstance(identity, dict)
                identity["machine_id"] = "b" * 32
            else:
                context.state[changed] = "replacement"
            with pytest.raises(NativeError, match="target binding"):
                context.commit()
            assert path.read_bytes() == original
        finally:
            context.close()


def test_report_list_and_refused_review_cli_never_open_native_or_image_effects(
    tmp_path: Path,
    retained_producer: Producer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep list, report, export and refused review away from live boundaries."""
    transport, _world = retained_producer(
        tmp_path / "transport", ("transport/lifecycle",)
    )
    receiver, _world = retained_producer(
        tmp_path / "receiver", ("receivers/stock_context_pointer_button",)
    )
    frontend, _world = retained_producer(tmp_path / "frontend", ("frontend/full",))

    def unexpected_effect(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail("Read-only saved operations must not contact SSH or Docker")

    monkeypatch.setattr(SSHTransport, "request", unexpected_effect)
    monkeypatch.setattr(DockerImages, "inspect", unexpected_effect)
    with Artifacts(tmp_path / "judgments", uuid.uuid4().hex) as artifacts:
        artifacts.put(
            "judgments.json",
            json.dumps(
                {"frontend-ready.png": "Expected frontend menu is visible."}
            ).encode(),
        )
        before_review = original_bytes(frontend.parent)
        assert (
            main(
                [
                    "review",
                    "--from-run",
                    str(frontend),
                    "--review-case",
                    "frontend/full",
                    "--reviewer",
                    "agent:cli-fixture",
                    "--judgments",
                    str(artifacts.path / "judgments.json"),
                ]
            )
            == 2
        )
        assert original_bytes(frontend.parent) == before_review
        assert capsys.readouterr().out == ""
    before = original_bytes(tmp_path)
    assert (
        main(["list", "receivers/stock_context_pointer_button", "transport/lifecycle"])
        == 0
    )
    assert json.loads(capsys.readouterr().out)["native_effects"] is False
    assert (
        main(
            [
                "report",
                "--from-run",
                str(transport),
                "--from-run",
                str(receiver),
                "--require",
                "receivers/stock_context_pointer_button",
                "transport/lifecycle",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "passed"
    assert original_bytes(tmp_path) == before
    output = tmp_path / "summary.json"
    assert (
        main(
            [
                "report",
                "--from-run",
                str(transport),
                "--require",
                "transport/lifecycle",
                "--export-summary",
                str(output),
            ]
        )
        == 0
    )
    assert json.loads(output.read_bytes()) == json.loads(capsys.readouterr().out)
