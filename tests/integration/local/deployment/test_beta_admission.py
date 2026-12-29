"""Strict current-beta authority, freshness and bounded source admission."""

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from batocera_gow.host.remote_payload.deployment import beta_activation
from batocera_gow.host.remote_payload.deployment.beta_observation import (
    BetaActivationError,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import ManagedServiceError
from batocera_gow.host.remote_payload.json_data import Json
from tests.integration.local.deployment.beta_fixtures import CONFIG, BetaFixture
from tests.integration.local.deployment.registration_fixtures import NEW_BETA_RUNNER

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize("authorization", [None, "true", 1, 0, [], {}])
@pytest.mark.parametrize("phase", ["preflight", "activation"])
def test_beta_payload_requires_strict_boolean_authorization(
    beta: BetaFixture, authorization: Json, phase: str
) -> None:
    """Reject non-boolean authorization before reading any effect prerequisites."""
    if phase == "activation":
        beta.prepare()
    beta.request["allow_session_interruption"] = authorization
    beta.calls.clear()
    with pytest.raises(BetaActivationError, match="boolean"):
        beta.deployment.dispatch(beta.request)
    assert beta.calls == []
    assert not beta.root.exists()


def test_beta_payload_requires_authorization_field(beta: BetaFixture) -> None:
    """Omission on the checked request is distinct from the client's default false."""
    del beta.request["allow_session_interruption"]
    with pytest.raises(BetaActivationError, match="boolean"):
        beta.deployment.dispatch(beta.request)
    assert beta.calls == []
    assert not beta.root.exists()


@pytest.mark.parametrize(
    "fault",
    [
        "schema",
        "role",
        "token",
        "template",
        "local",
        "path",
        "home",
        "image-changed",
        "inactive",
        "image",
        "changed-config",
        "config-mode",
        "service-changed",
        "references",
        "capacity",
    ],
)
def test_beta_preflight_and_freshness_refuse_without_effects(
    beta: BetaFixture, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Refused authority and source changes precede replacement or restart."""
    if fault in {
        "changed-config",
        "config-mode",
        "service-changed",
        "image-changed",
        "references",
        "capacity",
    }:
        beta.prepare()
    beta.request["allow_session_interruption"] = True
    beta.busy()
    changes: dict[str, dict[str, Json]] = {
        "schema": {"schema": True},
        "role": {"role": "arbitrary-command"},
        "token": {"transaction_id": "f" * 32},
        "template": {"template_runner": "WolfExperimental"},
        "local": {"local": False},
    }
    if fault in changes:
        beta.request.update(changes[fault])
    elif fault == "path":
        beta.deployment.root = beta.root.with_name("foreign")
    elif fault == "home":
        home = beta.service.root / "profile-data/beta" / NEW_BETA_RUNNER
        home.mkdir(parents=True)
        (home / "keep").write_text("protected", encoding="utf-8")
    elif fault == "inactive":
        beta.service.properties["ActiveState"] = "inactive"
    elif fault in {"image", "image-changed"}:
        beta.image_fault = True
    elif fault == "capacity":

        def unavailable(path: Path) -> dict[str, object]:
            raise OSError(5, "private capacity observation unavailable", str(path))

        monkeypatch.setattr(beta_activation, "storage_observation", unavailable)
    else:
        changes_after_preflight: dict[str, Callable[[], object]] = {
            "changed-config": lambda: beta.config.write_text(
                CONFIG + "\n# operator edit\n", encoding="utf-8"
            ),
            "config-mode": lambda: beta.config.chmod(0o600),
            "service-changed": lambda: beta.service.unit.chmod(0o600),
            "references": lambda: beta.references[0].update(Tag="changed"),
        }
        changes_after_preflight[fault]()
    before = beta.config.read_bytes()
    with pytest.raises(
        (BetaActivationError, ManagedServiceError, ValueError, RuntimeError, OSError)
    ):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_bytes() == before
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


@pytest.mark.parametrize(
    "mutation",
    [
        {"release": "43.1"},
        {"cpu_variant": "generic"},
        {"display_backend": "xwayland-openbox"},
        {"argv": ["untrusted-executable"]},
        {"deployment_root": "/untrusted"},
    ],
)
def test_beta_rejects_other_selection_or_executable_request(
    beta: BetaFixture,
    mutation: dict[str, Json],
) -> None:
    """Request metadata cannot broaden the current44 copy into a root endpoint."""
    beta.request.update(mutation)
    with pytest.raises(BetaActivationError, match="transaction identity"):
        beta.deployment.dispatch(beta.request)
    assert not beta.root.exists()
    assert beta.config.read_text(encoding="utf-8") == CONFIG
    assert beta.calls == []


@pytest.mark.parametrize(
    "fault", ["source", "candidate", "unicode", "symlink", "writable"]
)
def test_beta_toml_bounds_and_source_policy_precede_effects(
    beta: BetaFixture,
    fault: str,
) -> None:
    """Oversize or unsafe documents refuse before allocation or service mutation."""
    if fault in {"candidate", "unicode"}:
        beta.prepare()
        beta.request["config"] = (
            "é" * (2 * 1024**2 + 1) if fault == "unicode" else "x" * (4 * 1024**2 + 1)
        )
    elif fault == "source":
        beta.config.write_bytes(b"x" * (4 * 1024**2 + 1))
    elif fault == "symlink":
        target = beta.config.with_name("protected.toml")
        beta.config.rename(target)
        beta.config.symlink_to(target)
    else:
        beta.config.chmod(0o666)
    before = beta.config.read_bytes()
    with pytest.raises(BetaActivationError):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_bytes() == before
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)
