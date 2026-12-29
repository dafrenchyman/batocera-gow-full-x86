"""Installed full-image qualification command; help and imports are inert."""

import argparse
import json
import signal
import sys
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import NoReturn

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.common import docker_command
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.preparation.opening import (
    open_native_session,
    require_authorization,
)
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SettingsError
from batocera_gow.runtime.selection import ImageSelection


@dataclass
class Arguments(argparse.Namespace):
    """Typed invocation inputs, including the effect-free review-resumption mode."""

    project_root: Path
    env_file: Path | None = None
    build_manifest: Path | None = None
    stock_manifest: Path | None = None
    runtime_root: Path | None = None
    output: Path | None = None
    image: str | None = None
    authorize_native: bool = False
    native_authorized_target: str | None = None
    native_authorized_root: str | None = None
    resume_review: Path | None = None
    reviewed_native: list[Path] | None = None
    from_run: list[Path] | None = None


def _interrupt(_number: int, _frame: FrameType | None) -> NoReturn:
    """Unwind bounded owned checks and publish failure on operator interruption."""
    message = "Image qualification interrupted"
    raise InterruptedError(message)


@contextmanager
def _signals() -> Iterator[None]:
    """Borrow signal handlers for the whole workflow, including local checks."""
    previous = {}
    try:
        for number in (signal.SIGTERM, signal.SIGINT):
            previous[number] = signal.signal(number, _interrupt)
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def parse_arguments(argv: Sequence[str] | None = None) -> Arguments:
    """Parse ordinary execution or paired local review-resumption arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--build-manifest", type=Path)
    parser.add_argument("--stock-manifest", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--image", help="Optional exact immutable ID, never a tag")
    parser.add_argument("--authorize-native", action="store_true")
    parser.add_argument("--native-authorized-target")
    parser.add_argument("--native-authorized-root")
    parser.add_argument(
        "--resume-review",
        type=Path,
        help="Original qualification-report.json; local-only resumption",
    )
    parser.add_argument(
        "--reviewed-native",
        type=Path,
        action="append",
        help="Accepted native review report.json; repeat for each reviewed case",
    )
    parser.add_argument(
        "--from-run",
        type=Path,
        action="append",
        help=(
            "Explicit compatible saved packaged native run; repeat to compose all, "
            "without SSH/native execution"
        ),
    )
    args = Arguments(project_root=Path.cwd())
    _ = parser.parse_args(args=argv, namespace=args)
    if (args.resume_review is None) != (args.reviewed_native is None):
        parser.error("--resume-review and --reviewed-native are required together")
    if args.resume_review is not None and args.from_run:
        parser.error("--from-run and --resume-review are distinct qualification modes")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Resolve settings once, then execute or locally resume the explicit scope."""
    args = parse_arguments(argv)
    artifacts: Artifacts | None = None
    snapshot: BuildSnapshot | None = None
    try:
        settings = HostSettings.resolve(
            env_file=args.env_file,
            overrides={
                "BATOCERA_GOW_" + key: str(value)
                for key, value in (
                    ("BUILD_MANIFEST", args.build_manifest),
                    ("STOCK_MANIFEST", args.stock_manifest),
                    ("RUNTIME_ROOT", args.runtime_root),
                    ("OUTPUT", args.output),
                )
                if value is not None
            },
        )
        root = args.project_root.resolve()
        build = Path(
            settings.get("BATOCERA_GOW_BUILD_MANIFEST")
            or root / "output/gow-full-x86/build-manifest.json"
        )
        evidence = evidence_directory(root, build)
        stock = Path(
            settings.get("BATOCERA_GOW_STOCK_MANIFEST")
            or evidence / "stock-manifest.json"
        )
        runtime = Path(
            settings.get("BATOCERA_GOW_RUNTIME_ROOT") or evidence / "runtime"
        )
        artifacts = Artifacts(
            Path(settings.get("BATOCERA_GOW_OUTPUT") or root / "output/qualification"),
            uuid.uuid4().hex,
        )
        docker = docker_command(settings.values)
        snapshot = BuildSnapshot.verify(root, build, runtime, DockerImages(docker))
        if args.image is not None and args.image != snapshot.image:
            message = "Selected image conflicts with verified immutable build"
            raise NativeError(message)  # noqa: TRY301 - command-level refusal report.
        if args.resume_review is not None and args.reviewed_native is not None:
            build_record = record(json.loads(build.read_bytes()))
            report = Qualification.resume_review(
                snapshot=snapshot,
                report_path=args.resume_review,
                reviewed_paths=args.reviewed_native,
                stock_manifest=stock,
                preservation=preservation_evidence(snapshot, build, stock),
                build_id=snapshot.build_id,
                selection=ImageSelection.from_record(build_record),
                artifacts=artifacts,
            )
            sys.stdout.write(
                "Local review qualification "
                + str(report["status"])
                + "; private run "
                + artifacts.path.name
                + "\n"
            )
            return int(report["full_qualification"] is not True)
        if not args.from_run:
            ssh = settings.ssh()
            require_authorization(
                enabled=args.authorize_native,
                target=ssh.target,
                authorized_target=args.native_authorized_target,
                host_root=settings.get("BATOCERA_GOW_HOST_ROOT", "/etc/wolf")
                or "/etc/wolf",
                authorized_root=args.native_authorized_root,
                workers=None,
                worker_environment=settings.values,
            )
        # Derive only evidence/artifact selections, never reread configuration.
        native_settings = HostSettings(
            {
                **settings.values,
                "BATOCERA_GOW_BUILD_MANIFEST": str(build),
                "BATOCERA_GOW_STOCK_MANIFEST": str(stock),
                "BATOCERA_GOW_RUNTIME_ROOT": str(runtime),
                "BATOCERA_GOW_OUTPUT": str(artifacts.path / "native"),
            }
        )
        processes = SystemProcesses()
        qualification = Qualification(
            snapshot,
            lambda: preservation_evidence(snapshot, build, stock),
            LocalChecks(root, processes, settings.values),
            PackagedChecks(
                image=snapshot.image,
                docker=docker,
                processes=processes,
                environment=settings.values,
                selectors=() if args.from_run else ("all",),
            ),
            lambda: open_native_session(
                native_settings,
                project_root=root,
                authorized_target=args.native_authorized_target,
                authorized_root=args.native_authorized_root,
                enabled=args.authorize_native,
                worker_environment=settings.values,
            ),
            artifacts=artifacts,
            saved_runs=args.from_run or (),
        )
        with _signals():
            report = qualification.run()
        sys.stdout.write(
            "Image qualification "
            + str(report["status"])
            + "; private run "
            + artifacts.path.name
            + "\n"
        )
        return int(report["full_qualification"] is not True)
    except (NativeError, SettingsError, OSError, ValueError, InterruptedError):
        if (
            artifacts is not None
            and not (artifacts.path / "qualification-report.json").exists()
        ):
            artifacts.put(
                "qualification-report.json",
                json.dumps(
                    {
                        "schema": 2,
                        "status": "failed",
                        "full_qualification": False,
                        "image": snapshot.image if snapshot is not None else None,
                        "build_id": snapshot.build_id if snapshot is not None else None,
                        "cleanup_complete": True,
                        "phases": {
                            "preservation": {"status": "failed"},
                            "local": {"status": "not-run"},
                            "packaged": {"status": "not-run"},
                            "native": {"status": "not-run"},
                        },
                    }
                ).encode()
                + b"\n",
            )
        sys.stderr.write(
            "Image qualification refused or failed; check explicit authorization "
            "and current normal build evidence.\n"
        )
        return 1
    finally:
        if artifacts is not None:
            artifacts.close()


if __name__ == "__main__":
    raise SystemExit(main())
