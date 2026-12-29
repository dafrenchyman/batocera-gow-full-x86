"""Test prechord source."""

import base64
import errno
import json
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
)

from .global_patches import patch_original_global
from .source_exit_fixtures import OwnedExitProbe
from .source_supervision_fixtures import supervised_source


@pytest.mark.parametrize("control", ["pre-chord-death", "withhold-chord"])
@pytest.mark.parametrize("damage", ["none", "mount-replaced", "exhausted"])
def test_pre_chord_partial_log_retains_only_checked_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str, control: str
) -> None:
    """Retain pinned bytes without entering ordinary renderer or exit admission."""
    with supervised_source(tmp_path / "duckstation.log", "ordinary") as (
        launcher,
        actor,
        release,
        _,
    ):
        probe = OwnedExitProbe(tmp_path, release, mode="forced")
        probe.borrow_stock(launcher=launcher, actor=actor, monkeypatch=monkeypatch)
        probe.control = control
        probe.forced = control == "pre-chord-death"
        if not probe.forced:
            probe.result["expected_refusal"] = {
                "control": control,
                "boundary": "native-chord",
                "condition": "Native Guide+Start press/release incomplete",
                "status": "observed",
            }
        mount = record(probe.result["source_log_containment"])

        def recheck(*_args: object, **_kwargs: object) -> dict[str, object]:
            if damage == "exhausted":
                raise OSError(errno.ENOSPC, "Source-log tmpfs capacity is exhausted")
            if damage == "mount-replaced":
                return {**mount, "mount_id": "0"}
            return mount

        patch_original_global(
            monkeypatch=monkeypatch, name="validate_duckstation_logs", value=recheck
        )
        try:
            if damage == "none":
                probe.duckstation_logs.finalize_duckstation_renderer()
            else:
                with pytest.raises((OSError, ProbeError)):
                    probe.duckstation_logs.finalize_duckstation_renderer()
            source = record(
                json.loads(
                    (tmp_path / "duckstation-source-log-private.json").read_bytes()
                )
            )
            assert base64.b64decode(str(source["stdout_base64"])) == (
                b"early renderer evidence\n"
            )
            assert (source["pid"], source["start"]) == (actor.pid, actor.start)
            settlement = record(source["settlement"])
            assert settlement == probe.result["source_log_settlement"]
            assert settlement["status"] == "failed"
            assert settlement["writer_settled"] is settlement["read_eof"] is False
            assert settlement["exit_deadline"] is None
            assert settlement.get("partial_containment") == (
                mount if damage == "none" else None
            )
            assert "renderer" not in probe.result
        finally:
            probe.cleanup.close_process_observers([])
