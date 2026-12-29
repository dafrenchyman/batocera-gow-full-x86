"""Retain independent real backend outcomes, readback and private receipt failures."""

import base64
import json
import subprocess

import pytest

from batocera_gow.runtime.diagnostics.system.resolution.native_validation import (
    validate_resolution_operation,
)
from batocera_gow.runtime.display.producer import ProducerMode

from .backend import Backend


def test_backend_failure_survives_stock_style_success_masking(backend: Backend) -> None:
    """Independent receipt status exposes the backend failure AUTO can hide."""
    backend.environment["TEST_APPLY_EXIT"] = "73"
    before = (backend.root / "state.json").read_bytes()
    result = backend.adapter().execute(
        ["--output", "WL-1", "--on", "--mode", "1280x720@60.000000Hz"]
    )
    assert result.returncode == 73
    assert result.stderr == "real apply failed\n"
    assert (backend.root / "state.json").read_bytes() == before
    assert backend.commands()[-1] == ["--output", "WL-1", "--on", "--mode", "1280x720"]
    receipt = backend.receipts()[0]
    assert receipt["stage"] == "apply"
    assert receipt["returncode"] == 73
    assert receipt["verified"] is False
    assert receipt["backend_calls"] == [
        {"args": ["--json"], "returncode": 0, "stderr": ""},
        {
            "args": ["--output", "WL-1", "--on", "--mode", "1280x720"],
            "returncode": 73,
            "stderr": "real apply failed\n",
        },
    ]


def test_successful_backend_with_changed_state_is_failure(backend: Backend) -> None:
    """A zero backend status cannot conceal a changed position or geometry."""
    before = (backend.root / "state.json").read_text(encoding="utf-8")
    (backend.root / "next-state.json").write_text(
        before.replace('"x": 0', '"x": 10'), encoding="utf-8"
    )
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720"])
    assert result.returncode == 2
    receipt = backend.receipts()[0]
    assert receipt["before"] != receipt["after"]
    assert receipt["verified"] is False
    assert receipt["stage"] == "verify"


@pytest.mark.parametrize("after", [False, True])
def test_query_failure_retains_status_before_or_after_apply(
    backend: Backend, *, after: bool
) -> None:
    """Neither initial nor independent readback failure becomes successful apply."""
    backend.environment["TEST_AFTER_QUERY_EXIT" if after else "TEST_QUERY_EXIT"] = "71"
    result = backend.adapter().execute(["--output", "WL-1", "--on"])
    assert result.returncode == 71
    assert result.stderr == "real query failed\n"
    assert (backend.root / "applied").exists() is after
    assert backend.receipts()[0]["verified"] is False


def test_receipts_are_private_unique_and_do_not_capture_environment(
    backend: Backend,
) -> None:
    """Every invocation leaves separate evidence without copying private settings."""
    adapter = backend.adapter()
    assert adapter.query().returncode == 0
    assert adapter.query().returncode == 0
    receipts = list((backend.root / "receipts").glob("*.json"))
    assert len(receipts) == 2
    assert (backend.root / "receipts").stat().st_mode & 0o777 == 0o700
    for path in receipts:
        assert path.stat().st_mode & 0o777 == 0o600
        assert "must-not-appear-in-evidence" not in path.read_text(encoding="utf-8")


def test_nonprivate_receipt_directory_refuses_before_backend(backend: Backend) -> None:
    """A writable shared evidence directory must not weaken outcome attribution."""
    receipt_directory = backend.root / "receipts"
    receipt_directory.mkdir(mode=0o755)
    receipt_directory.chmod(0o755)
    result = backend.adapter().query()
    assert result.returncode == 2
    assert backend.commands() == []


def test_missing_executable_is_recorded_without_fake_backend_success(
    backend: Backend,
) -> None:
    """OS-level backend startup failure is a durable command failure."""
    backend.command.unlink()
    result = backend.adapter().query()
    assert result.returncode == 2
    receipt = backend.receipts()[0]
    assert receipt["returncode"] == 2
    assert receipt["stage"] == "query-state"
    assert receipt["verified"] is False


def test_symlinked_receipt_directory_is_not_used(backend: Backend) -> None:
    """Independent outcomes cannot be redirected through an application symlink."""
    target = backend.root / "other"
    target.mkdir(mode=0o700)
    (backend.root / "receipts").symlink_to(target, target_is_directory=True)
    result = backend.adapter().query()
    assert result.returncode == 2
    assert list(target.iterdir()) == []
    assert backend.commands() == []


def retained_operation(
    backend: Backend, result: subprocess.CompletedProcess[str]
) -> dict[str, object]:
    """Assemble a saved operation from real adapter child output and receipts."""
    state = json.loads((backend.root / "state.json").read_bytes())
    streams = {
        channel: {
            "bytes_base64": base64.b64encode(
                getattr(result, channel).encode()
            ).decode(),
            "eof": True,
            "overflow": False,
            "read_failed": False,
        }
        for channel in ("stdout", "stderr")
    }
    return {
        "before": state,
        "after": state,
        "receipts": backend.receipts(),
        "commands": [
            {"status": "completed", "returncode": result.returncode, **streams}
        ],
    }


def test_retained_current_selection_requires_independent_real_readback(
    backend: Backend,
) -> None:
    """A genuine same-mode command passes; dropping its readback cannot pass."""
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720@60Hz"])
    observed = retained_operation(backend, result)
    producer = ProducerMode(width=1280, height=720, refresh=60)
    validate_resolution_operation(name="current", observed=observed, producer=producer)
    receipts = observed["receipts"]
    assert isinstance(receipts, list)
    receipts[0]["after"] = None
    with pytest.raises(ValueError, match="readback"):
        validate_resolution_operation(
            name="current", observed=observed, producer=producer
        )


def test_retained_stock_zero_cannot_mask_real_backend_failure(backend: Backend) -> None:
    """Stock-style masking cannot repair the actual backend's exit73 receipt."""
    backend.environment["TEST_APPLY_EXIT"] = "73"
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720@60Hz"])
    observed = retained_operation(backend, result)
    commands = observed["commands"]
    assert isinstance(commands, list)
    commands[0]["returncode"] = 0
    with pytest.raises(ValueError, match="masked"):
        validate_resolution_operation(
            name="current",
            observed=observed,
            producer=ProducerMode(width=1280, height=720, refresh=60),
        )


def test_retained_wrong_rate_needs_prevalidation_not_arbitrary_failure(
    backend: Backend,
) -> None:
    """The real typed refresh refusal passes without a mutation or repair."""
    result = backend.adapter().apply(["--output", "WL-1", "--mode", "1280x720@61Hz"])
    observed = retained_operation(backend, result)
    producer = ProducerMode(width=1280, height=720, refresh=60)
    validate_resolution_operation(
        name="wrong-rate", observed=observed, producer=producer
    )
    receipts = observed["receipts"]
    assert isinstance(receipts, list)
    receipts[0]["error"] = "unrelated launcher failure"
    with pytest.raises(ValueError, match="validation refusal"):
        validate_resolution_operation(
            name="wrong-rate", observed=observed, producer=producer
        )


def test_real_query_failure_cannot_pass_as_unfittable_cap(backend: Backend) -> None:
    """A real backend exit73 leaves no mutation but is not the no-fit boundary."""
    backend.environment["TEST_QUERY_EXIT"] = "73"
    result = backend.adapter().query()
    assert result.returncode == 73
    observed = retained_operation(backend, result)
    with pytest.raises(ValueError, match="cap"):
        validate_resolution_operation(
            name="unfittable-cap",
            observed=observed,
            producer=ProducerMode(width=1280, height=720, refresh=60),
        )
    assert backend.commands() == [["--json"]]
    assert not (backend.root / "applied").exists()
