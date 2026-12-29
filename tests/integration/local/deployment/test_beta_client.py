"""Maintained SDK and CLI drive the real modeled beta transaction."""

import json
import shutil
import stat
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.cli import main
from batocera_gow.host.deployment.evidence import DeliverySelection
from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.deployment.transport import SSHTransport
from batocera_gow.host.publication.commands import SystemRunner
from batocera_gow.host.remote_payload.deployment.beta_activation import (
    CURRENT_BETA_RUNNER,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import capture_fixed
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from tests.integration.local.deployment.beta_fixtures import IMAGE, BetaFixture
from tests.integration.local.deployment.registration_fixtures import (
    NEW_BETA_RUNNER,
    NEW_BETA_TITLE,
)
from tests.integration.local.publication.receipts import (
    publication_build,
    publication_receipt,
)


@pytest.mark.parametrize("entry", ["sdk", "cli"])
def test_remote_client_uses_real_beta_transaction_and_private_receipt(
    beta: BetaFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    """The maintained client sends the exact image and copy through real dispatch."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    receipt = publication_receipt(revision="a" * 40, digest="sha256:" + "a" * 64)
    artifact = publication_build(receipt)
    artifact.update(
        image_id=IMAGE,
        adapter_revision="worktree",
        source_kind="worktree",
        build_id="6" * 32,
        local_image="batocera-gow-full-experiment:batocera-v44-v3-build-" + "6" * 32,
        release="44",
        cpu_variant="v3",
        display_backend="stock-labwc",
    )
    (output / "build-manifest.json").write_text(json.dumps(artifact), encoding="utf-8")
    paths = ProjectPaths(tmp_path, deployment_root=str(beta.root))

    def runner(
        args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        assert args == ["docker", "image", "inspect", IMAGE]
        assert stdin is None
        assert check
        observed = capture_fixed(args, timeout=10)
        return subprocess.CompletedProcess(
            args=args, returncode=0, stdout=observed, stderr=""
        )

    client = Remote(
        transport=beta.deployment.dispatch,
        paths=paths,
        runner=runner,
        content_roots=None,
        selection=DeliverySelection(local=True),
    )
    if entry == "cli":
        beta.busy()

        def transport(
            owner: SSHTransport,
            request: dict[str, Json],
        ) -> dict[str, Json]:
            assert owner.deployment_root == str(beta.root)
            return beta.deployment.dispatch(request)

        def command(
            _owner: SystemRunner,
            args: Sequence[str],
            *,
            stdin: str | None = None,
            check: bool = True,
        ) -> subprocess.CompletedProcess[str]:
            return runner(args, stdin=stdin, check=check)

        monkeypatch.setattr(SSHTransport, "__call__", transport)
        monkeypatch.setattr(SystemRunner, "__call__", command)
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "batocera-gow-remote",
                "--register-copy",
                "--allow-session-interruption",
                "--local",
                "--project-root",
                str(tmp_path),
                "--deployment-root",
                str(beta.root),
                "--ssh-target",
                "fixture-host",
                "--template-runner",
                CURRENT_BETA_RUNNER,
                "--runner-name",
                NEW_BETA_RUNNER,
                "--title",
                NEW_BETA_TITLE,
            ],
        )
        assert main() == 0
        summary = record(decode(capsys.readouterr().out))
        assert summary["registered"] is True
        assert summary["normal_startup_observed"] is False
        evidence = Path(str(summary["private_evidence"]))
    else:
        result = client.register_template(
            template_runner=CURRENT_BETA_RUNNER,
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
        )
        evidence = Path(str(result["client_evidence"]))
    try:
        journal = record(decode(evidence.read_text(encoding="utf-8")))
        assert journal["status"] == "completed"
        assert journal["allow_session_interruption"] is (entry == "cli")
        assert [
            call for call in beta.calls if call[:2] == ["systemctl", "restart"]
        ] == [["systemctl", "restart", "wolf.service"]]
        assert stat.S_IMODE(evidence.stat().st_mode) == 0o600
        assert stat.S_IMODE(evidence.parent.stat().st_mode) == 0o700
    finally:
        shutil.rmtree(evidence.parent)
