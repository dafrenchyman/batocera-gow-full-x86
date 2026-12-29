"""Exercise installed saved readers and real commands over original-format fixtures."""

import json
import subprocess
import sys
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.reports.replay import load_replay
from batocera_gow.host.native.reports.retired import (
    DiagnosticEvidenceExpiredError,
    refuse_new_review,
)
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.retention.observation import UseObservation
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.native.retention.protection import protect_evidence
from batocera_gow.host.output.references import ReferenceScanner
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import LEGACY_SELECTION

OWNERS = (
    "artifacts.paths",
    "reports.case_reduction",
    "reports.session_summary",
    "reports.launcher_refusal",
    "reports.saved",
    "reports.saved_contracts",
    "reports.saved_context",
    "reports.saved_origins",
    "reports.saved_cases",
    "reports.composition",
    "reports.shared_proof",
    "reports.pulse_preservation",
    "reports.review_origins",
    "reports.public_summary",
    "reports.case_review",
    "reports.review_copy",
    "reports.session_review",
    "reports.replay",
    "reports.matrix_contracts",
    "reports.guest_review",
    "reports.regression",
    "reports.qualification_identity",
    "reports.coverage",
    "reports.review_judgments",
    "reports.legacy_review",
    "reports.review_admission",
    "reports.review_originals",
    "reports.retired",
    "reports.retirement_records",
    "validation.source_logs",
    "validation.partial_source_logs",
    "validation.stock_completion",
    "validation.mrboom_evidence",
    "reports.probe",
)


def command(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
    """Run only fixed installed read-only or local review commands with finite pipes."""
    return subprocess.run(  # noqa: S603 - fixed installed commands and explicit owned fixture paths.
        args=argv, capture_output=True, timeout=30, check=False
    )


def retained_bytes(root: Path) -> dict[Path, bytes]:
    """Observe actual original files without following directory discovery elsewhere."""
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def commands(transport: Path, frontend: Path, workspace: Path) -> Path:
    """Exercise report/list/export and canonical review through installed CLI."""
    native = str(Path(sys.executable).with_name("batocera-gow-native"))
    original = {**retained_bytes(transport.parent), **retained_bytes(frontend.parent)}
    report = command([native, "report", "--from-run", str(transport)])
    assert report.returncode == 0, report.stderr
    public = json.loads(report.stdout)
    assert public["status"] == "passed"
    assert "case_origins" not in public
    assert "service_health" not in public
    listed = command([native, "list", "--from-run", str(transport)])
    assert listed.returncode == 0, listed.stderr
    assert json.loads(listed.stdout)["native_effects"] is False
    pending = command([native, "report", "--from-run", str(frontend)])
    assert pending.returncode == 1, pending.stderr
    assert json.loads(pending.stdout)["status"] == "visual review pending"
    assert {
        **retained_bytes(transport.parent),
        **retained_bytes(frontend.parent),
    } == original
    exported = workspace / "public.json"
    result = command(
        [
            native,
            "report",
            "--from-run",
            str(transport),
            "--export-summary",
            str(exported),
        ]
    )
    assert result.returncode == 0, result.stderr
    assert "case_origins" not in json.loads(exported.read_bytes())
    judgments = workspace / "judgments.json"
    descriptions = {
        "frontend-ready.png": "EmulationStation shows the Atari system carousel.",
        "frontend-keyboard-before.png": "The carousel is visible before the keypress.",
        "frontend-keyboard-after-1.png": "The first capture shows Main Menu open.",
        "frontend-keyboard-after-2.png": "The next capture still shows Main Menu.",
        "frontend-returned.png": "EmulationStation is visible after RetroArch exits.",
        "retroarch-x11.png": "The X11 RetroArch menu shows Load Core.",
        "retroarch-wayland.png": "The Wayland RetroArch menu shows Load Core.",
    }
    judgments.write_text(
        json.dumps(
            {
                name: {
                    "accepted": True,
                    "content": "frontend menu",
                    "description": description,
                }
                for name, description in descriptions.items()
            }
        ),
        encoding="utf-8",
    )
    judgments.chmod(0o600)
    review = command(
        [
            native,
            "review",
            "--from-run",
            str(frontend),
            "--review-case",
            "frontend/full",
            "--reviewer",
            "agent:fixture",
            "--judgments",
            str(judgments),
        ]
    )
    assert review.returncode == 0, review.stderr
    reviewed = Path(review.stdout.decode().strip())
    assert validate_saved_run(reviewed)["status"] == "passed"
    accepted = command([native, "report", "--from-run", str(reviewed)])
    assert accepted.returncode == 0, accepted.stderr
    assert json.loads(accepted.stdout)["acceptance_complete"] is True
    # Review publication charges its child to the original owner's member ledger.
    # That effectful quota record is not original report or capture evidence.
    changed = {path for path, data in original.items() if path.read_bytes() != data}
    assert changed <= {frontend.parent / "retention-members.json"}, changed
    assert validate_saved_run(frontend)["status"] == "visual review pending"
    assert (
        command(
            [str(Path(sys.executable).with_name("batocera-gow-qualify")), "--help"]
        ).returncode
        == 0
    )
    return reviewed


def review_references(workspace: Path) -> ReferenceScanner:
    """Inspect the actual installed scanner using only owned modeled visibility."""
    visibility = workspace / "retention-visibility"
    process = visibility / "proc/123"
    (process / "fd").mkdir(parents=True)
    (process / "task").mkdir()
    (process / "cwd").symlink_to(visibility, target_is_directory=True)
    (process / "exe").symlink_to(sys.executable)
    (process / "root").symlink_to("/", target_is_directory=True)
    (process / "maps").write_text("", encoding="utf-8")
    (process / "cmdline").write_bytes(b"fixture\0")
    (process / "stat").write_text(
        "123 (fixture) S " + "0 " * 18 + "1\n", encoding="ascii"
    )
    mounts = "1 0 8:1 / / rw - ext4 /dev/root rw\n"
    (process / "mountinfo").write_text(mounts, encoding="utf-8")
    observer = visibility / "proc/scanner"
    observer.mkdir()
    (observer / "mountinfo").write_text(mounts, encoding="utf-8")
    (visibility / "proc/self").symlink_to("scanner", target_is_directory=True)
    (visibility / "sys/block").mkdir(parents=True)
    return ReferenceScanner(
        root=workspace,
        docker=["installed-review-empty-docker"],
        environment={},
        proc_root=visibility / "proc",
        sys_root=visibility / "sys",
    )


def retire_reviewed(*, original: Path, reviewed: Path, workspace: Path) -> None:
    """Retire actual installed reviewed captures without granting another review."""
    approved = validate_saved_run(reviewed)
    original_report = original.read_bytes()
    review_record = (reviewed.parent / "visual-review.json").read_bytes()

    def empty_inventory(
        argv: list[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        assert argv == [
            "installed-review-empty-docker",
            "container",
            "ls",
            "--all",
            "--quiet",
            "--no-trunc",
        ]
        return subprocess.CompletedProcess(
            args=argv, returncode=0, stdout="", stderr=""
        )

    def forbid_external(event: str, _arguments: tuple[object, ...]) -> None:
        if event.startswith("socket.") or event in ("subprocess.Popen", "os.system"):
            message = "Installed review retirement cannot contact a target"
            raise AssertionError(message)

    sys.addaudithook(forbid_external)
    scanner = review_references(workspace)
    contexts = [
        json.loads((path.parent / "run-context.json").read_bytes())
        for path in (original, reviewed)
    ]
    now = max(float(context["last_activity_utc"]) for context in contexts) + 259201
    retention = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner,
        observe=lambda _directory, _context: UseObservation(complete=True),
        now=lambda: now,
    )
    with patch.object(target=subprocess, attribute="run", side_effect=empty_inventory):
        with protect_evidence((reviewed,)):
            assert retention.retire(reviewed.parent)["reason"] == "active-owner"
            assert retention.retire(original.parent)["reason"] == "active-owner"
        assert retention.retire(reviewed.parent)["status"] == "retired"
        assert not tuple(reviewed.parent.rglob("*.png"))
        assert retention.retire(original.parent)["status"] == "retired"
        assert not tuple(original.parent.rglob("*.png"))
    assert original.read_bytes() == original_report
    assert (reviewed.parent / "visual-review.json").read_bytes() == review_record
    assert validate_saved_run(reviewed) == approved
    assert (
        compose_saved_runs((reviewed,), require=("frontend/full",))[
            "acceptance_complete"
        ]
        is True
    )
    for path, exception, expected in (
        (original, DiagnosticEvidenceExpiredError, "expired"),
        (reviewed, NativeError, "Retired captures"),
    ):
        try:
            if path == original:
                validate_saved_run(path)
            else:
                refuse_new_review(path.parent)
        except exception as error:
            refusal = error
        else:
            message = "Retirement must not grant new evidence or content approval"
            raise AssertionError(message)
        assert expected in str(refusal)


def replay(workspace: Path) -> None:
    """Keep an original requested selection unobserved without reading private media."""
    directory = workspace / "replay"
    directory.mkdir(mode=0o700)
    definition = get_case("duckstation/opengl")
    requested = {"schema": 1, "identity": "a" * 32}
    for name, value in (
        ("case-context.json", {"case_id": definition.id}),
        ("psx-duckstation-requested-selection.json", requested),
    ):
        path = directory / name
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)
    before = retained_bytes(directory)
    admitted = load_replay(
        path=directory, definitions=[definition], selection=LEGACY_SELECTION
    )
    assert admitted[definition.id].requested == requested
    assert admitted[definition.id].observed is None
    assert retained_bytes(directory) == before


def main() -> None:
    """Use only installed owners and separately supplied immutable modeled originals."""
    installed, transport, frontend, workspace = (
        Path(value).resolve(strict=True) for value in sys.argv[1:]
    )
    for name in OWNERS:
        module = import_module("batocera_gow.host.native." + name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    assert "batocera_gow.host.native.coordination" not in sys.modules
    before = retained_bytes(transport.parent)
    assert validate_saved_run(transport)["status"] == "passed"
    assert (
        compose_saved_runs((transport,), require=("transport/lifecycle",))["status"]
        == "passed"
    )
    assert retained_bytes(transport.parent) == before
    reviewed = commands(transport=transport, frontend=frontend, workspace=workspace)
    replay(workspace)
    retire_reviewed(original=frontend, reviewed=reviewed, workspace=workspace)
    sys.stdout.write(
        "Installed saved origins, composition, replay, report/list/export, "
        "canonical review and guarded review retirement passed\n"
    )


if __name__ == "__main__":
    main()
