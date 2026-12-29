"""Current-beta activation preserves backups and failed partial effects."""

import os
import stat
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload.deployment.beta_observation import (
    BetaActivationError,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import ManagedServiceError
from batocera_gow.host.remote_payload.json_data import decode, record
from tests.integration.local.deployment.beta_fixtures import CONFIG, BetaFixture


@pytest.mark.parametrize("busy", [False, True], ids=["idle", "authorized-busy"])
def test_current_beta_copy_routes_without_generic_prepare_and_preserves_backup(
    beta: BetaFixture, *, busy: bool
) -> None:
    """Append one real TOML app, restart the managed unit once and read back."""
    if busy:
        beta.busy()
        beta.request["allow_session_interruption"] = True
    prepared = beta.prepare()
    assert not beta.root.exists()
    assert prepared["home_created"] is False
    original = beta.config.stat()
    result = beta.deployment.dispatch(beta.request)
    assert result["changed"] is True
    assert result["normal_startup_observed"] is False
    assert result["app_id"] == "1001"
    assert not Path(str(result["native_home"])).exists()
    assert (beta.root / "config.toml.before").read_text(encoding="utf-8") == CONFIG
    assert beta.config.stat().st_ino != original.st_ino
    assert stat.S_IMODE(beta.config.stat().st_mode) == 0o640
    assert result["image_references_unchanged"] is True
    assert result["metadata_unchanged"] is True
    assert result["config"] == beta.config.read_text(encoding="utf-8")
    assert os.getxattr(beta.config, "user.gow-beta-test") == b"preserved"
    journal = record(
        decode((beta.root / "activation-private.json").read_text(encoding="utf-8"))
    )
    assert journal["status"] == "completed"
    assert journal["restart"] == "completed"
    assert journal["rollback"] == "not-attempted"
    assert [
        call for call in beta.calls if call[0] == "systemctl" and call[1] == "restart"
    ] == [["systemctl", "restart", "wolf.service"]]
    assert not any(
        call[:2] in [["docker", "restart"], ["docker", "pull"], ["docker", "run"]]
        for call in beta.calls
    )


@pytest.mark.parametrize("fault", ["restart", "catalogue", "publication"])
def test_beta_partial_effects_keep_original_failure_backup_and_no_retry(
    beta: BetaFixture, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Post-replace failure retains the backup without rollback or restart retry."""
    beta.prepare()
    beta.request["allow_session_interruption"] = True
    beta.busy()
    if fault == "restart":
        beta.service.restart_status = 7
    elif fault == "catalogue":
        beta.catalogue_fault = "protected"
    else:
        real_sync = os.fsync

        def fail_after_restart(descriptor: int) -> None:
            if beta.service.properties["MainPID"] == "346":
                raise OSError(5, "private publication failure")
            real_sync(descriptor)

        monkeypatch.setattr(os, "fsync", fail_after_restart)
    with pytest.raises((ManagedServiceError, BetaActivationError, OSError)) as caught:
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_text(encoding="utf-8") == beta.request["config"]
    assert (beta.root / "config.toml.before").read_text(encoding="utf-8") == CONFIG
    journal = record(
        decode((beta.root / "activation-private.json").read_text(encoding="utf-8"))
    )
    assert journal["status"] == ("entered" if fault == "publication" else "failed")
    assert journal["config_replaced"] is True
    assert journal["rollback"] == "not-attempted"
    if fault == "restart":
        assert record(record(journal["original_failure"])["facts"])["status"] == 7
    if fault == "publication":
        assert any("publication also failed" in note for note in caught.value.__notes__)
    assert sum(call[:2] == ["systemctl", "restart"] for call in beta.calls) == 1
