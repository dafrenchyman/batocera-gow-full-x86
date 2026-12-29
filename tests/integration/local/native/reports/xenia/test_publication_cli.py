"""Xenia review CLI publication with explicit project-root selection."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.reports.xenia.publication_fixtures import (
    published_xenia_files,
)
from tests.integration.local.native.validation.xenia_review_fixtures import (
    CASE,
    judgments,
)

PROJECT_ROOT = Path(__file__).resolve().parents[6]


def test_review_cli_uses_existing_local_publication_protocol(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Review needs no native authority and publishes consumable independent proof."""
    raw, stock = published_xenia_files(tmp_path)
    decisions = tmp_path / "judgments.json"
    decisions.write_bytes(json.dumps(judgments()).encode())
    decisions.chmod(0o600)
    assert (
        main(
            [
                "review",
                "--review-case",
                CASE,
                "--project-root",
                str(PROJECT_ROOT),
                "--review-report",
                str(raw),
                "--stock-manifest",
                str(stock),
                "--reviewer",
                "independent",
                "--judgments",
                str(decisions),
            ]
        )
        == 0
    )
    reviewed = Path(capsys.readouterr().out.strip())
    assert (
        consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )["acceptance_complete"]
        is True
    )


def test_xenia_review_cli_uses_explicit_project_root_from_another_directory(
    tmp_path: Path,
) -> None:
    """The installed CLI reads its declared catalog, never the caller's cwd."""
    raw, stock = published_xenia_files(tmp_path)
    decisions = tmp_path / "independent-judgments.json"
    decisions.write_bytes(json.dumps(judgments()).encode())
    decisions.chmod(0o600)
    outside = tmp_path / "outside-project"
    outside.mkdir(mode=0o700)
    result = subprocess.run(  # noqa: S603 - current interpreter and literal module; all paths are owned fixtures.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native.cli",
            "review",
            "--review-case",
            CASE,
            "--project-root",
            str(PROJECT_ROOT),
            "--review-report",
            str(raw),
            "--stock-manifest",
            str(stock),
            "--reviewer",
            "independent",
            "--judgments",
            str(decisions),
        ],
        cwd=outside,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    reviewed = Path(result.stdout.strip())
    assert (
        consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )["acceptance_complete"]
        is True
    )
    with pytest.raises(NativeError, match="explicit project root"):
        consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            read_current=validate_saved_run,
        )
