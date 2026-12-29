"""Exercise installed recovery CLI without target requests or external processes.

Run with the noneditable wheel's Python using -I -B, outside the checkout. The
workspace must be a new independent directory. This fixture creates only local
private evidence, never a target namespace, container or development resource.
"""

import argparse
import errno
import io
import json
import os
import runpy
import sys
import uuid
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from importlib.metadata import distribution
from pathlib import Path
from types import FrameType

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native.recovery.records import reconciliation_operation
from batocera_gow.host.native.recovery.staging import (
    StagingTarget,
    preview_settled_staging,
    sweep_settled_staging,
)


class Arguments(argparse.Namespace):
    """Keep installed location and the independent write boundary explicit."""

    installed_site_packages: Path
    checkout_root: Path
    workspace: Path

    def __init__(self) -> None:
        """Initialize fields that required argparse options always replace."""
        super().__init__()
        self.installed_site_packages = Path()
        self.checkout_root = Path()
        self.workspace = Path()


def arguments() -> Arguments:
    """Require explicit installed, checkout and fresh workspace paths."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-site-packages", required=True, type=Path)
    parser.add_argument("--checkout-root", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    result = Arguments()
    parser.parse_args(namespace=result)
    return result


def installed_owners(installed: Path) -> None:
    """Require installed defining owners, not editable or checkout imports."""
    for suffix in (
        "cli",
        "cli_saved",
        "artifacts.publisher",
        "artifacts.readers",
        "context",
        "recovery.operation",
        "recovery.reconciliation",
        "recovery.origins",
        "recovery.records",
        "recovery.resources",
        "recovery.namespace",
        "recovery.workspace",
        "recovery.staging",
    ):
        owner = import_module("batocera_gow.host.native." + suffix)
        assert owner.__file__ is not None
        assert Path(owner.__file__).resolve().is_relative_to(installed)
    assert reconcile_run.__module__ == "batocera_gow.host.native.recovery.operation"
    assert (
        reconciliation_operation.__module__
        == "batocera_gow.host.native.recovery.records"
    )
    for operation in (StagingTarget, preview_settled_staging, sweep_settled_staging):
        assert operation.__module__ == "batocera_gow.host.native.recovery.staging"
    direct = distribution("batocera-gow").read_text("direct_url.json")
    if direct is not None:
        assert (
            record(record(json.loads(direct)).get("dir_info", {})).get("editable")
            is not True
        )


def retained_bytes(root: Path) -> dict[Path, bytes]:
    """Read every original file so no receipt can rewrite original evidence."""
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def invoke(argv: list[str]) -> tuple[int, str, str]:
    """Execute the installed console launcher with captured ordinary CLI I/O."""
    launcher = Path(sys.executable).with_name("batocera-gow-native")
    stdout, stderr = io.StringIO(), io.StringIO()
    previous_argv = sys.argv
    sys.argv = [str(launcher), *argv]
    status: int | str | None = None
    try:
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                runpy.run_path(str(launcher), run_name="__main__")
            except SystemExit as error:
                status = error.code
    finally:
        sys.argv = previous_argv
    assert isinstance(status, int)
    return status, stdout.getvalue(), stderr.getvalue()


def cli_surfaces(workspace: Path) -> None:
    """Exercise the actual list/help commands without output artifacts."""
    before = set(workspace.iterdir())
    status, stdout, stderr = invoke(["--help"])
    assert status == 0, stderr
    assert "collect" in stdout
    assert "cleanup" in stdout
    assert "--from-run" in stdout
    assert "--recovery-timeout-seconds" in stdout
    for profile in ("batocera-v43.1-generic", "batocera-v44-v3"):
        status, stdout, stderr = invoke(["list", "--image-profile", profile])
        assert status == 0, stderr
        listed = record(json.loads(stdout))
        assert listed["native_effects"] is False
        assert listed["cases"]
    assert set(workspace.iterdir()) == before


def recovery_arguments(
    *, operation: str, original: Path, output: Path, target: str, root: str
) -> list[str]:
    """Select a saved SSH boundary explicitly without resolving any live target."""
    return [
        operation,
        "--from-run",
        str(original),
        "--project-root",
        str(original.parent.parent),
        "--output",
        str(output),
        "--target",
        "ssh",
        "--ssh-target",
        target,
        "--host-root",
        root,
    ]


def authority(target: str, root: str) -> list[str]:
    """Return this invocation's exact synthetic target/root grant."""
    return [
        "--authorize-native",
        "--native-authorized-target",
        target,
        "--native-authorized-root",
        root,
    ]


def refused(argv: list[str], output: Path) -> None:
    """Require refusal before any public result or evidence directory exists."""
    before = retained_bytes(output.parent)
    paths = set(output.parent.rglob("*"))
    status, stdout, stderr = invoke(argv)
    assert status == 2, (argv, stderr)
    assert stdout == ""
    assert stderr
    assert not output.exists()
    assert retained_bytes(output.parent) == before
    assert set(output.parent.rglob("*")) == paths


def authority_refusals(
    *, original: Path, workspace: Path, target: str, root: str
) -> None:
    """Exercise omitted, partial, mismatched and changed saved-boundary grants."""
    original_bytes = retained_bytes(original)
    for operation in ("collect", "cleanup"):
        output = workspace / (operation + "-refused")
        selected = recovery_arguments(
            operation=operation,
            original=original,
            output=output,
            target=target,
            root=root,
        )
        for grant in (
            [],
            ["--native-authorized-target", target, "--native-authorized-root", root],
            ["--authorize-native"],
            ["--authorize-native", "--native-authorized-target", target],
            ["--authorize-native", "--native-authorized-root", root],
            authority("different.invalid", root),
            authority(target, root + "-different"),
        ):
            refused(selected + grant, output)
            assert retained_bytes(original) == original_bytes
        grant = authority(target, root)
        refused([operation, "--output", str(output)], output)
        refused([*selected, "all", *grant], output)
        refused([*selected, "--from-run", str(original), *grant], output)
        for fresh_target, fresh_root in (
            ("different.invalid", root),
            (target, root + "-different"),
        ):
            refused(
                recovery_arguments(
                    operation=operation,
                    original=original,
                    output=output,
                    target=fresh_target,
                    root=fresh_root,
                )
                + authority(fresh_target, fresh_root),
                output,
            )
        assert retained_bytes(original) == original_bytes


def completed(
    *,
    argv: list[str],
    original: Path,
    output: Path,
) -> Path:
    """Admit real separately published recovery without accepting or resuming a run."""
    operation = argv[0]
    status, stdout, stderr = invoke(argv)
    assert status == 0, stderr
    assert json.loads(stdout) == {
        "operation": operation,
        "status": "completed",
        "acceptance_complete": False,
        "test_execution_resumed": False,
    }
    receipts = list(output.glob("*/reconciliation-report.json"))
    receipts = [
        path
        for path in receipts
        if record(json.loads(read_private_artifact(path)))["operation"] == operation
    ]
    assert len(receipts) == 1
    receipt = receipts[0].parent
    report = record(json.loads(read_private_artifact(receipts[0])))
    assert report["resources"] == []
    assert report["original_run"] == str(original)
    assert report["target_kind"] == "ssh"
    assert report["target_identity"] is None
    assert report["local_namespace"] is None
    assert report["publication_failures"] == []
    admitted = reconciliation_operation(receipt)
    assert admitted is not None
    assert admitted.original == original
    assert admitted.operation == operation
    assert admitted.completed is True
    assert admitted.originals_settled is False
    return receipt


def saved_interruption(workspace: Path) -> None:
    """Recover one modeled immutable original with no acquired target resources."""
    target = "installed-recovery.invalid"
    root = str(workspace / "unallocated-target-root")
    with Artifacts(workspace / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "target": target,
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": root,
                "image": "fixture/no-resource:installed",
                "build_id": uuid.uuid4().hex,
            },
        )
        context.failed("modeled-interruption", OSError(errno.EINTR, "fixture stop"))
        context.settled("interrupted", cleanup_complete=False, keep_foreground=True)
        original = artifacts.path
        original_bytes = retained_bytes(original)
        try:
            output = workspace / "active-refused"
            for operation in ("collect", "cleanup"):
                refused(
                    recovery_arguments(
                        operation=operation,
                        original=original,
                        output=output,
                        target=target,
                        root=root,
                    )
                    + authority(target, root),
                    output,
                )
                assert retained_bytes(original) == original_bytes
        finally:
            context.close()
    original_bytes = retained_bytes(original)
    preview = preview_settled_staging(original)
    assert preview["status"] == "deferred"
    assert preview["reason"] == "explicit-cleanup-from-run-required"
    assert preview["resources"] == [
        {
            "development_snapshot": None,
            "development_workspace": None,
            "owned_request_count": 0,
            "owned_cases": [],
        }
    ]
    assert retained_bytes(original) == original_bytes
    authority_refusals(original=original, workspace=workspace, target=target, root=root)
    for operation in ("collect", "cleanup"):
        output = workspace / (operation + "-evidence")
        completed(
            argv=recovery_arguments(
                operation=operation,
                original=original,
                output=output,
                target=target,
                root=root,
            )
            + authority(target, root),
            original=original,
            output=output,
        )
        assert retained_bytes(original) == original_bytes
        assert preview_settled_staging(original) == preview
    completed(
        argv=[
            *recovery_arguments(
                operation="cleanup",
                original=original,
                output=original.parent,
                target=target,
                root=root,
            ),
            *authority(target, root),
            "--recovery-timeout-seconds",
            "10",
        ],
        original=original,
        output=original.parent,
    )
    assert preview_settled_staging(original)["status"] == "eligible"
    assert retained_bytes(original) == original_bytes
    saved = record(json.loads(read_private_artifact(original / "run-context.json")))
    assert saved["status"] == "interrupted"
    assert saved["cleanup_complete"] is False
    failure = record(saved["original_failure"])
    assert failure["operation"] == "modeled-interruption"
    assert failure["errno"] == errno.EINTR
    assert not Path(root).exists()


def main() -> None:
    """Run installed evidence-only proof while refusing every external effect."""
    args = arguments()
    installed = args.installed_site_packages.resolve(strict=True)
    checkout = args.checkout_root.resolve(strict=True)
    workspace = args.workspace.resolve()
    assert installed.is_dir()
    assert not installed.is_relative_to(checkout)
    assert not Path.cwd().resolve().is_relative_to(checkout)
    assert not workspace.is_relative_to(checkout)
    assert not workspace.is_relative_to(installed)
    assert not any(Path(path).resolve().is_relative_to(checkout) for path in sys.path)
    assert sys.dont_write_bytecode
    installed_owners(installed)
    workspace.mkdir(mode=0o700)
    os.chdir(workspace)
    for key in tuple(os.environ):
        if key.startswith("BATOCERA_GOW_") or key in ("DOCKER", "PYTEST_XDIST_WORKER"):
            del os.environ[key]
    external: list[str] = []
    requests: list[str] = []

    def forbid_external(event: str, _args: tuple[object, ...]) -> None:
        if event.startswith("socket.") or event in (
            "subprocess.Popen",
            "os.system",
            "os.exec",
            "os.posix_spawn",
            "os.fork",
        ):
            external.append(event)
            message = "Installed recovery fixture refuses external effects: " + event
            raise RuntimeError(message)

    def observe_requests(frame: FrameType, event: str, _arg: object) -> None:
        if (
            event == "call"
            and frame.f_code.co_name in ("request", "request_before", "stream_image")
            and str(frame.f_globals.get("__name__", "")).startswith("batocera_gow.")
        ):
            requests.append(frame.f_code.co_name)

    sys.addaudithook(forbid_external)
    previous_profile = sys.getprofile()
    sys.setprofile(observe_requests)
    try:
        cli_surfaces(workspace)
        saved_interruption(workspace)
    finally:
        sys.setprofile(previous_profile)
    assert requests == []
    assert external == []
    sys.stdout.write(
        "Installed recovery owners, CLI authority and immutable-original proof "
        "passed; no requests dispatched.\n"
    )


if __name__ == "__main__":
    main()
