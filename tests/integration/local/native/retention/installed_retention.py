"""Exercise installed retention over private disposable host evidence only.

Invoke the noneditable wheel's Python with -I -B outside the checkout. Supply
--installed-site-packages, --checkout-root and a nonexistent --workspace.
Docker visibility is an in-process empty transcript, proc/sys discovery uses
owned modeled files, and target requests, processes and sockets are forbidden.
Only the fixture workspace may acquire evidence, locks, receipts or deletions.
Linux must expose this process's original descriptor identities and flock state.
"""

import argparse
import errno
import io
import json
import os
import pkgutil
import runpy
import subprocess
import sys
import time
import uuid
from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from importlib.metadata import distribution
from pathlib import Path
from types import FrameType
from unittest.mock import patch

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.reports.retired import refuse_new_review
from batocera_gow.host.native.retention.observation import (
    AuthorizedUseObserver,
    UseObservation,
)
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import (
    DEFAULT_EXPIRY_SECONDS,
    RetentionPolicy,
)
from batocera_gow.host.native.retention.preview import preview_retention
from batocera_gow.host.native.retention.protection import (
    hold_publisher,
    protect_evidence,
)
from batocera_gow.host.native.retention.review import review_artifacts
from batocera_gow.host.native.retention.workflow import workflow_retention
from batocera_gow.host.output.references import ReferenceScanner

CREATED_UTC = 1700000000.0
DUE_UTC = CREATED_UTC + 259201


class Arguments(argparse.Namespace):
    """Keep the installed import location and independent write boundary explicit."""

    installed_site_packages: Path
    checkout_root: Path
    workspace: Path

    def __init__(self) -> None:
        """Initialize fields that the three required parser options replace."""
        super().__init__()
        self.installed_site_packages = Path()
        self.checkout_root = Path()
        self.workspace = Path()


def arguments() -> Arguments:
    """Require installed, checkout and fresh workspace paths without defaults."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-site-packages", required=True, type=Path)
    parser.add_argument("--checkout-root", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    result = Arguments()
    _ = parser.parse_args(namespace=result)
    return result


def installed_owners(installed: Path) -> None:
    """Prove every retention module and its public definitions come from the wheel."""
    package = import_module("batocera_gow.host.native.retention")
    modules = [
        package.__name__,
        *(
            item.name
            for item in pkgutil.walk_packages(
                package.__path__, prefix=package.__name__ + "."
            )
        ),
    ]
    for name in (
        *modules,
        "batocera_gow.host.native.cli",
        "batocera_gow.host.native.cli_saved",
    ):
        owner = import_module(name)
        assert owner.__file__ is not None
        assert Path(owner.__file__).resolve().is_relative_to(installed)
    for suffix, definitions in (
        ("policy", (RetentionPolicy,)),
        ("preview", (preview_retention,)),
        ("observation", (AuthorizedUseObserver, UseObservation)),
        ("operation", (DiagnosticRetention,)),
        ("protection", (protect_evidence, hold_publisher)),
        ("review", (review_artifacts,)),
        ("workflow", (workflow_retention,)),
    ):
        for definition in definitions:
            assert definition.__module__ == package.__name__ + "." + suffix
    assert DEFAULT_EXPIRY_SECONDS == 259200
    direct = distribution("batocera-gow").read_text("direct_url.json")
    if direct is not None:
        metadata = record(record(json.loads(direct)).get("dir_info", {}))
        assert metadata.get("editable") is not True


def retained_bytes(root: Path) -> dict[Path, bytes]:
    """Observe private originals and receipt membership without changing them."""
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


class Effects:
    """Reject external effects and make read-only command violations fatal."""

    def __init__(self, workspace: Path) -> None:
        """Limit writes and the deliberate unlink fault to independent owned files."""
        self.workspace = workspace
        self.readonly = False
        self.refuse_unlink: Path | None = None
        self.unlink_refusals = 0
        self.violations: list[str] = []
        self.requests: list[str] = []

    def audit(self, event: str, args: tuple[object, ...]) -> None:
        """Forbid external effects even when application code catches failures."""
        external = event.startswith("socket.") or event in (
            "subprocess.Popen",
            "os.system",
            "os.exec",
            "os.posix_spawn",
            "os.fork",
            "os.forkpty",
            "pty.spawn",
            "os.kill",
            "os.killpg",
        )
        write = (
            event == "open"
            and isinstance(args[2], int)
            and bool(
                args[2]
                & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            )
        )
        mutation = event in (
            "os.remove",
            "os.rename",
            "os.mkdir",
            "os.rmdir",
            "os.chmod",
            "os.chown",
            "os.link",
            "os.symlink",
            "os.truncate",
            "os.utime",
        )
        if external or (
            self.readonly and (write or mutation or event == "fcntl.flock")
        ):
            self.violations.append(event)
            message = "Installed retention fixture forbids effect: " + event
            raise AssertionError(message)
        if write or event == "os.truncate":
            self.require_owned(args[0])
        elif event in ("os.rename", "os.link"):
            self.require_owned(args[0], args[2])
            self.require_owned(args[1], args[3])
        elif event == "os.symlink":
            self.require_owned(args[1], args[2])
        elif mutation:
            descriptor = args[1] if event in ("os.remove", "os.rmdir") else args[-1]
            self.require_owned(
                raw=args[0],
                descriptor=descriptor,
                existing_ancestor=event == "os.mkdir",
            )
        raw = args[0] if args else None
        if (
            event == "os.remove"
            and self.refuse_unlink is not None
            and isinstance(raw, (str, bytes))
        ):
            descriptor = args[1]
            if isinstance(descriptor, int) and descriptor >= 0:
                parent = Path(f"/proc/self/fd/{descriptor}").resolve()
                if parent / os.fsdecode(raw) == self.refuse_unlink:
                    self.unlink_refusals += 1
                    raise PermissionError(errno.EACCES, "fixture deletion refused")

    def require_owned(
        self, raw: object, descriptor: object = -1, *, existing_ancestor: bool = False
    ) -> None:
        """Allow only owned mutation paths and harmless mkdir of existing ancestors."""
        if isinstance(raw, int):
            path = Path(f"/proc/self/fd/{raw}").resolve()
        else:
            assert isinstance(raw, (str, bytes)), raw
            path = Path(os.fsdecode(raw))
            assert ".." not in path.parts, path
            if not path.is_absolute():
                parent = (
                    Path(f"/proc/self/fd/{descriptor}").resolve()
                    if isinstance(descriptor, int) and descriptor >= 0
                    else Path.cwd()
                )
                path = parent / path
            path = path.parent.resolve() / path.name
        if existing_ancestor and path in self.workspace.parents and path.is_dir():
            return
        assert path.is_relative_to(self.workspace), path

    def profile(self, frame: FrameType, event: str, _arg: object) -> None:
        """Stop application transport dispatch before any target operation can run."""
        if (
            event == "call"
            and frame.f_code.co_name in ("request", "request_before", "stream_image")
            and str(frame.f_globals.get("__name__", "")).startswith("batocera_gow.")
        ):
            self.requests.append(frame.f_code.co_name)
            message = "Installed retention fixture refuses target dispatch"
            raise AssertionError(message)


def references(workspace: Path) -> ReferenceScanner:
    """Use the real installed scanner over modeled proc/sys and empty Docker output."""
    root = workspace / "visibility"
    process = root / "proc/123"
    (process / "fd").mkdir(parents=True)
    (process / "task").mkdir()
    (process / "cwd").symlink_to(root, target_is_directory=True)
    (process / "exe").symlink_to(sys.executable)
    (process / "root").symlink_to("/", target_is_directory=True)
    (process / "maps").write_text("", encoding="utf-8")
    (process / "cmdline").write_bytes(b"fixture\0")
    (process / "stat").write_text(
        "123 (fixture) S " + "0 " * 18 + "1\n", encoding="ascii"
    )
    mounts = "1 0 8:1 / / rw - ext4 /dev/root rw\n"
    (process / "mountinfo").write_text(mounts, encoding="utf-8")
    observer = root / "proc/scanner"
    observer.mkdir()
    (observer / "mountinfo").write_text(mounts, encoding="utf-8")
    (root / "proc/self").symlink_to("scanner", target_is_directory=True)
    (root / "sys/block").mkdir(parents=True)
    return ReferenceScanner(
        root=workspace,
        docker=["installed-retention-empty-docker"],
        environment={},
        proc_root=root / "proc",
        sys_root=root / "sys",
    )


def empty_docker(
    command: list[str], **_options: object
) -> subprocess.CompletedProcess[str]:
    """Answer only the scanner's exact read-only inventory request without a child."""
    assert command == [
        "installed-retention-empty-docker",
        "container",
        "ls",
        "--all",
        "--quiet",
        "--no-trunc",
    ], command
    return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")


def owned(root: Path, *, limits: ArtifactLimits | None = None) -> Path:
    """Create an original failed workflow through real installed publishers."""
    with (
        patch.object(target=time, attribute="time", return_value=CREATED_UTC),
        Artifacts(
            root=root / "history", run_id=uuid.uuid4().hex, limits=limits
        ) as artifacts,
    ):
        context = RunContext(
            artifacts,
            {
                "mode": "packaged",
                "stage": "preparation",
                "target": "saved.invalid",
                "target_kind": "ssh",
                "host_root": str(root / "unallocated-target-root"),
            },
        )
        artifacts.put("private.log", b"private failure observation")
        artifacts.put("second.log", b"another attributed failure observation")
        context.failed(
            "fixture-operation", OSError(errno.EIO, "original private failure")
        )
        context.settled("failed", cleanup_complete=True)
        return artifacts.path


def nonuse(_directory: Path, _context: Mapping[str, object]) -> UseObservation:
    """Model settled target resources only for this disposable filesystem scenario."""
    return UseObservation(complete=True)


def retention(scanner: ReferenceScanner) -> DiagnosticRetention:
    """Borrow actual host reference inspection and the explicit modeled target seam."""
    return DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner,
        observe=nonuse,
        now=lambda: DUE_UTC,
    )


def invoke(argv: list[str]) -> tuple[int, str, str]:
    """Run the installed console launcher in-process with ordinary captured CLI I/O."""
    launcher = Path(sys.executable).with_name("batocera-gow-native")
    stdout, stderr = io.StringIO(), io.StringIO()
    previous = sys.argv
    sys.argv = [str(launcher), *argv]
    status: int | str | None = None
    try:
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                runpy.run_path(str(launcher), run_name="__main__")
            except SystemExit as error:
                status = error.code
    finally:
        sys.argv = previous
    assert isinstance(status, int)
    return status, stdout.getvalue(), stderr.getvalue()


def readonly_commands(path: Path, effects: Effects, *, retired: bool) -> None:
    """Require due and recorded list/report status without writes, locks or children."""
    before = retained_bytes(path.parent)
    effects.readonly = True
    try:
        now = CREATED_UTC + 1 if retired else DUE_UTC
        with patch.object(target=time, attribute="time", return_value=now):
            preview = preview_retention(
                directory=path, policy=RetentionPolicy(), now=now
            )
            assert preview["eligibility"] == "expired"
            for operation, expected in (("list", 0), ("report", 1)):
                status, stdout, stderr = invoke([operation, "--from-run", str(path)])
                assert status == expected, stderr
                summary = record(json.loads(stdout))
                assert summary["diagnostic_retention"] == [
                    {
                        "eligibility": "expired",
                        "retirement": "retired" if retired else None,
                    }
                ]
                assert str(path) not in stdout
                if operation == "list":
                    assert summary["native_effects"] is False
                else:
                    assert summary["status"] == "incomplete"
                    assert summary["acceptance_complete"] is False
    finally:
        effects.readonly = False
    assert retained_bytes(path.parent) == before


def authority_refusals(path: Path, scanner: ReferenceScanner) -> None:
    """Reject saved authority before a target query or retirement publication."""
    before = retained_bytes(path)

    def unauthorized(_request: dict[str, object], _timeout: float) -> dict[str, object]:
        message = "Saved target authority must not dispatch an inspection"
        raise AssertionError(message)

    observer = AuthorizedUseObserver(
        references=scanner,
        request=unauthorized,
        target="fresh.invalid",
        target_kind="ssh",
        host_root="/fresh-authorized-root",
    )
    context = record(json.loads((path / "run-context.json").read_bytes()))
    observation = observer(path, context)
    assert observation.complete is False
    assert observation.protected == ("fresh-original-target-authority-unavailable",)
    refused = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner,
        observe=observer,
        now=lambda: DUE_UTC,
    ).retire(path)
    assert refused == {
        "status": "deferred",
        "reason": "unknown-or-active-resource",
        "protected": ["fresh-original-target-authority-unavailable"],
    }
    with (
        patch.object(target=time, attribute="time", return_value=DUE_UTC),
        Artifacts(path.parent, uuid.uuid4().hex) as current,
    ):
        current_context = RunContext(current, {"mode": "packaged"})
        try:
            results = workflow_retention(
                artifacts=current,
                project_root=scanner.root,
                environment={},
                references=scanner,
            )
            prior = [value for value in results if value["directory"] == str(path)]
            assert prior == [{"directory": str(path), **refused}]
            assert any(value.get("reason") == "active-publisher" for value in results)
        finally:
            current_context.close()
    assert retained_bytes(path) == before


def partial_retirement(path: Path, scanner: ReferenceScanner, effects: Effects) -> None:
    """Publish durable intent, observe one real refusal, then settle actual absence."""
    policy = retention(scanner)
    original_context = (path / "run-context.json").read_bytes()
    with protect_evidence((path,)):
        assert policy.retire(path) == {"status": "deferred", "reason": "active-owner"}
        assert (path / "private.log").is_file()
    effects.refuse_unlink = path / "private.log"
    try:
        outcome = policy.retire(path)
    finally:
        effects.refuse_unlink = None
    assert outcome["status"] == "partial"
    assert "second.log" in sequence(outcome["removed"])
    assert not (path / "second.log").exists()
    assert (path / "private.log").read_bytes() == b"private failure observation"
    failures = sequence(outcome["failures"])
    assert len(failures) == 1
    failure = record(failures[0])
    assert failure["file"] == "private.log"
    assert failure["error"] == "PermissionError"
    assert failure["errno"] == errno.EACCES
    assert effects.unlink_refusals == 1
    original_failure = (path / "retention-original-failure.json").read_bytes()
    before = retained_bytes(path)
    assert policy.preview(path)["retirement"] == {
        "status": "incomplete",
        "reason": "expired",
        "error": "RetirementIncompleteError",
    }
    assert retained_bytes(path) == before
    settled = policy.retire(path)
    assert settled["status"] == "retired"
    assert settled["attempt"] == 2
    assert not (path / "private.log").exists()
    assert (path / "retention-original-failure.json").read_bytes() == original_failure
    assert (path / "run-context.json").read_bytes() == original_context
    original = record(record(json.loads(original_context))["original_failure"])
    assert original["operation"] == "fixture-operation"
    assert original["errno"] == errno.EIO
    try:
        refuse_new_review(path)
    except NativeError as error:
        refusal = error
    else:
        message = "Retired originals must not grant another content review"
        raise AssertionError(message)
    assert "Retired captures" in str(refusal)


def failed_publication(workspace: Path, scanner: ReferenceScanner) -> None:
    """A real shared-history quota refusal prevents intent and payload removal."""
    limits = ArtifactLimits(artifact=65536, case=65536, run=65536, history=65536)
    path = owned(workspace / "publication", limits=limits)
    used = sum(item.stat().st_size for item in path.parent.rglob("*") if item.is_file())
    assert used < 65535
    with Artifacts(
        root=path.parent, run_id=uuid.uuid4().hex, limits=limits
    ) as protected:
        protected.put("protected.log", b"x" * (65536 - used - 1))
    try:
        retention(scanner).retire(path)
    except NativeError as error:
        refusal = error
    else:
        message = "Required receipt publication must respect the physical quota"
        raise AssertionError(message)
    assert "quota exceeded" in str(refusal)
    assert (path / "private.log").read_bytes() == b"private failure observation"
    assert (
        path / "second.log"
    ).read_bytes() == b"another attributed failure observation"
    assert not (path / "retention-intent.json").exists()
    assert not (path / "retention-completion.json").exists()


def main() -> None:
    """Exercise only installed owners and independently allocated disposable state."""
    args = arguments()
    installed = args.installed_site_packages.resolve(strict=True)
    checkout = args.checkout_root.resolve(strict=True)
    workspace = args.workspace.resolve()
    assert installed.is_dir()
    assert not installed.is_relative_to(checkout)
    assert not Path.cwd().resolve().is_relative_to(checkout)
    assert not workspace.is_relative_to(checkout)
    assert not workspace.is_relative_to(installed)
    assert not installed.is_relative_to(workspace)
    assert not any(Path(path).resolve().is_relative_to(checkout) for path in sys.path)
    assert sys.flags.isolated
    assert sys.dont_write_bytecode
    assert not sys.flags.optimize
    effects = Effects(workspace)
    sys.addaudithook(effects.audit)
    installed_owners(installed)
    workspace.mkdir(mode=0o700)
    os.chdir(workspace)
    for key in tuple(os.environ):
        if key.startswith("BATOCERA_GOW_") or key in ("DOCKER", "PYTEST_XDIST_WORKER"):
            del os.environ[key]
    previous_profile = sys.getprofile()
    sys.setprofile(effects.profile)
    try:
        scanner = references(workspace)
        with patch.object(target=subprocess, attribute="run", side_effect=empty_docker):
            path = owned(workspace / "retirement")
            readonly_commands(path=path, effects=effects, retired=False)
            authority_refusals(path, scanner)
            partial_retirement(path=path, scanner=scanner, effects=effects)
            readonly_commands(path=path, effects=effects, retired=True)
            failed_publication(workspace, scanner)
        assert not (workspace / "retirement/unallocated-target-root").exists()
        assert not (workspace / "publication/unallocated-target-root").exists()
    finally:
        sys.setprofile(previous_profile)
    assert effects.requests == []
    assert effects.violations == []
    sys.stdout.write(
        "Installed retention origins, read-only CLI, authority refusals, partial "
        "retirement and quota-publication proof passed; "
        "no target requests dispatched.\n"
    )


if __name__ == "__main__":
    main()
