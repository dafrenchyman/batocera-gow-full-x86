"""Opt-in native frontend, receiver and selected stock-emulator verification.

Host tests inject transport and clock at the lifecycle boundary. Actual native
runs deliver the checked native request and target owners to isolated sudo
Python over stdin, without an installed helper or saved private request.
"""

import argparse
from pathlib import Path

from batocera_gow.host.native.configuration import Budgets


class IntegrationArguments(argparse.Namespace):
    """Typed command fields and their initial defaults, with no effect authority."""

    operation: str
    selectors: list[str]
    project_root: Path
    env_file: Path | None
    image_profile: str | None
    target: str
    mode: str
    debug: str
    from_run: list[Path]
    recovery_timeout_seconds: float | None
    require: list[str] | None
    export_summary: Path | None
    review_report: Path | None
    reviewer: str | None
    review_case: str | None
    judgments: Path | None
    accept_capture: list[str]
    authorize_native: bool
    native_authorized_target: str | None
    native_authorized_root: str | None
    runtime_root: Path | None
    build_manifest: Path | None
    stock_manifest: Path | None
    output: Path | None
    render_node: str | None
    video_caps: str | None
    ssh_target: str | None
    ssh_identity_file: str | None
    wolf_container: str | None
    api_socket: str | None
    host_root: str | None
    local_root: str | None
    profile: str | None
    uid: int | None
    gid: int | None
    infrastructure_container: list[str] | None
    reproduce_selection: Path | None
    replay_from: Path | None
    case_selection: list[str]
    image_byte_limit: int | None
    retire_obsolete_images: bool

    call_seconds: float
    create_seconds: float
    startup_seconds: float
    scenario_seconds: float
    evidence_seconds: float
    cleanup_seconds: float
    poll_seconds: float
    lease_seconds: float
    invocation_seconds: float

    def __init__(self) -> None:
        """Initialize the exact invocation defaults before typed parsing."""
        super().__init__()
        self.operation = "list"
        self.selectors = []
        self.project_root = Path.cwd()
        self.env_file = None
        self.image_profile = None
        self.target = "ssh"
        self.mode = "packaged"
        self.debug = "on"
        self.from_run = []
        self.recovery_timeout_seconds = None
        self.require = None
        self.export_summary = None
        self.review_report = None
        self.reviewer = None
        self.review_case = None
        self.judgments = None
        self.accept_capture = []
        self.authorize_native = False
        self.native_authorized_target = None
        self.native_authorized_root = None
        self.runtime_root = None
        self.build_manifest = None
        self.stock_manifest = None
        self.output = None
        self.render_node = None
        self.video_caps = None
        self.ssh_target = None
        self.ssh_identity_file = None
        self.wolf_container = None
        self.api_socket = None
        self.host_root = None
        self.local_root = None
        self.profile = None
        self.uid = None
        self.gid = None
        self.infrastructure_container = None
        self.reproduce_selection = None
        self.replay_from = None
        self.case_selection = []
        self.image_byte_limit = None
        self.retire_obsolete_images = False
        self._initialize_budgets()

    def _initialize_budgets(self) -> None:
        """Use the same finite budget defaults as the command options."""
        budgets = Budgets()
        self.call_seconds = budgets.call
        self.create_seconds = budgets.create
        self.startup_seconds = budgets.startup
        self.scenario_seconds = budgets.scenario
        self.evidence_seconds = budgets.evidence
        self.cleanup_seconds = budgets.cleanup
        self.poll_seconds = budgets.poll
        self.lease_seconds = budgets.lease
        self.invocation_seconds = budgets.invocation


def argument_parser(defaults: IntegrationArguments) -> argparse.ArgumentParser:
    """Declare the single canonical command interface and its existing defaults."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation",
        choices=(
            "list",
            "run",
            "prepare-image",
            "report",
            "review",
            "collect",
            "cleanup",
        ),
        help="prepare-image delivers one explicit build over SSH without running tests",
    )
    parser.add_argument("selectors", nargs="*")
    parser.add_argument("--project-root", type=Path, default=defaults.project_root)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--image-profile", choices=("batocera-v43.1-generic", "batocera-v44-v3")
    )
    parser.add_argument("--target", choices=("ssh", "local"), default=defaults.target)
    parser.add_argument(
        "--mode", choices=("packaged", "development"), default=defaults.mode
    )
    parser.add_argument("--debug", choices=("on", "off"), default=defaults.debug)
    parser.add_argument("--image-byte-limit", type=int)
    parser.add_argument(
        "--retire-obsolete-images",
        action="store_true",
        help="allow guarded Wolf test-image retirement if a cold upload lacks space",
    )
    parser.add_argument(
        "--from-run", type=Path, action="append", default=defaults.from_run
    )
    parser.add_argument(
        "--recovery-timeout-seconds",
        type=float,
        help="absolute recovery budget for interrupted SSH cleanup --from-run only",
    )
    parser.add_argument("--require", nargs="+")
    parser.add_argument("--export-summary", type=Path)
    parser.add_argument("--replay-from", type=Path)
    parser.add_argument("--authorize-native", action="store_true")
    parser.add_argument("--native-authorized-target")
    parser.add_argument("--native-authorized-root")
    for name in (
        "runtime-root",
        "build-manifest",
        "stock-manifest",
        "output",
        "reproduce-selection",
        "review-report",
        "judgments",
    ):
        parser.add_argument("--" + name, type=Path)
    for name in (
        "render-node",
        "video-caps",
        "ssh-target",
        "ssh-identity-file",
        "wolf-container",
        "api-socket",
        "host-root",
        "local-root",
        "profile",
        "reviewer",
        "review-case",
    ):
        parser.add_argument("--" + name)
    parser.add_argument("--uid", type=int)
    parser.add_argument("--gid", type=int)
    parser.add_argument("--infrastructure-container", action="append")
    parser.add_argument(
        "--case-selection", action="append", default=defaults.case_selection
    )
    parser.add_argument(
        "--accept-capture", action="append", default=defaults.accept_capture
    )
    for name, value in Budgets().as_dict().items():
        parser.add_argument("--" + name + "-seconds", type=float, default=value)
    return parser
