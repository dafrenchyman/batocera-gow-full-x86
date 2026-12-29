"""Preserve preparation contracts through actual owned boundaries."""

import shlex
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system.observations import records
from batocera_gow.runtime.diagnostics.system.preparation import (
    admit_fresh_home,
    bridge_environment,
)


def test_maintained_home_controls_do_not_admit_userdata_or_follow_owner_links(
    tmp_path: Path,
) -> None:
    """Setup recognizes only owned control names and never reads a redirected token."""
    home = tmp_path / "home"
    home.mkdir()
    (home / ".native-evidence").mkdir(mode=0o700)
    assert admit_fresh_home(home) == {"allocation": "private-container-layer"}
    owner = home / ".native-owner"
    owner.write_bytes(b"invalid token")
    owner.chmod(0o600)
    control = home / ".native-control"
    control.mkdir(mode=0o755)
    outside = tmp_path / "outside"
    outside.write_bytes(b"outside owner bytes")
    before = records((owner, control, outside))
    with pytest.raises(RuntimeError, match="Unsafe maintained system owner marker"):
        admit_fresh_home(home)
    assert records((owner, control, outside)) == before
    owner.unlink()
    owner.symlink_to(outside)
    with pytest.raises(OSError, match="native-owner"):
        admit_fresh_home(home)
    assert outside.read_bytes() == b"outside owner bytes"
    (home / "userdata").mkdir()
    with pytest.raises(RuntimeError, match="fresh disposable home"):
        admit_fresh_home(home)


def test_generated_bridge_exports_round_trip_without_shell_execution(
    tmp_path: Path,
) -> None:
    """The real installed Build.bridge export grammar preserves quoted path data."""
    sentinel = tmp_path / "must-not-exist"
    values = {
        "GOW_SETPRIV": "/nix/store/test-util-linux/bin/setpriv",
        "GOW_XWAYLAND": "/nix/store/test-xwayland/bin/Xwayland",
        "GOW_XAUTH": "/nix/store/test-xauth/bin/xauth",
        "GOW_MESA_DRIVERS": f"/nix/store/literal $(touch {sentinel})/lib/dri",
    }
    bridge = tmp_path / "bridge.env"
    bridge.write_text(
        "".join(f"export {key}={shlex.quote(value)}\n" for key, value in values.items())
    )
    assert bridge_environment(bridge.read_text()) == values
    assert not sentinel.exists()


@pytest.mark.parametrize(
    "text",
    [
        "GOW_SETPRIV=/unexported",
        "export OTHER=/bad",
        "export GOW_SETPRIV='unterminated",
        "export GOW_SETPRIV=/one\nexport GOW_SETPRIV=/two",
        "export GOW_SETPRIV=/one; false",
    ],
)
def test_bridge_refusals_retain_original_assignment(text: str) -> None:
    """Malformed installed exports retain their original discriminating cause."""
    with pytest.raises(
        RuntimeError, match="Invalid installed bridge assignment"
    ) as failure:
        bridge_environment(text)
    assert "bridge.env line " in failure.value.__notes__[0]
    assert failure.value.__cause__ is not None
