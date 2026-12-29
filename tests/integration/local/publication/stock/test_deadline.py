"""Owned publication client settlement retains uncertain remote outcomes."""

import os
import shlex
import sys
import time
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication import commands
from batocera_gow.host.publication.commands import DeliveryError, SystemRunner
from batocera_gow.host.publication.stock.operation import StockPublisher
from batocera_gow.host.remote_payload.json_data import decode, record, sequence

from .fixtures import PUBLICATION_PROCESS_FIXTURE, save


@pytest.mark.parametrize(
    "launcher",
    [
        "direct",
        pytest.param(
            "sudo",
            marks=pytest.mark.skipif(
                os.environ.get("GOW_TEST_PUBLISH_SUDO") != "1" or os.geteuid() == 0,
                reason="Opt in as a nonroot user with existing passwordless sudo",
            ),
        ),
    ],
)
def test_push_deadline_settles_owned_clients_but_preserves_uncertain_receipt(
    base_input: tuple[ProjectPaths, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    launcher: str,
) -> None:
    """Only local client settlement is observed, even when the client ran as root."""
    paths, selected, state = base_input
    fixture = PUBLICATION_PROCESS_FIXTURE
    command = [sys.executable, str(fixture), str(state)]
    if launcher == "sudo":
        command[:0] = ["sudo", "-n"]
    model = record(decode(state.read_text(encoding="utf-8")))
    model["stall_push"] = True
    save(state, model)
    monkeypatch.setattr(commands, "PUSH_TIMEOUT_SECONDS", 6)
    runner = SystemRunner(paths, {**os.environ, "DOCKER": shlex.join(command)})
    publisher = StockPublisher(paths=paths, output=selected.parent, runner=runner)

    started = time.monotonic()
    with pytest.raises(DeliveryError, match=r"upload deadline.*effects unknown"):
        publisher.publish_stock_base(selected=selected, working_tree=False)
    assert time.monotonic() - started < 6
    model = record(decode(state.read_text(encoding="utf-8")))
    actors = record(model["stalled_push"])
    assert actors["uid"] == (0 if launcher == "sudo" else os.geteuid())
    for role in ("client", "descendant"):
        assert not Path(f"/proc/{actors[role]}").exists()
    calls = sequence(model["calls"])
    assert sequence(calls[-1])[0] == "push"
    assert sequence(calls[-1])[-1] in record(model["registry"])
    receipt = record(
        decode(
            (selected.parent / "base-publication-manifest.json").read_text(
                encoding="utf-8"
            )
        )
    )
    assert receipt["status"] == "failed"
    assert receipt["immutable_status"] == "push-unknown"
    assert receipt["digest"] is None
    failure = record(receipt["failure"])
    assert failure["client_cleanup_complete"] is True
    assert "upload deadline" in str(failure["detail"])
