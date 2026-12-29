"""Atomic registration activation preserves metadata and original failures."""

import os
import stat
from pathlib import Path

import pytest

from batocera_gow.host.deployment import registration
from batocera_gow.host.remote_payload.deployment.activation import activate_config
from tests.integration.local.deployment.registration_fixtures import (
    CONFIG,
    IMAGE,
    MOUNTS,
)


def test_activation_atomically_preserves_metadata_without_private_backup(
    tmp_path: Path,
) -> None:
    """Replace the inode while preserving owner, permissions and extended attributes."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    path.chmod(0o640)
    os.setxattr(path, "user.gow-test", b"retained")
    before = path.stat()
    ownership: list[bool] = []
    restarts: list[str] = []
    new = registration.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    assert activate_config(
        path,
        CONFIG,
        new,
        lambda: None,
        lambda: restarts.append("wolf.service"),
        ownership.append,
    )
    after = path.stat()
    assert before.st_ino != after.st_ino
    assert (after.st_uid, after.st_gid, stat.S_IMODE(after.st_mode)) == (
        before.st_uid,
        before.st_gid,
        0o640,
    )
    assert os.getxattr(path, "user.gow-test") == b"retained"
    assert path.read_text(encoding="utf-8") == new
    assert restarts == ["wolf.service"]
    assert ownership == [False, True]
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("concurrent", [False, True])
def test_final_idle_or_concurrent_edit_blocks_activation(
    tmp_path: Path, *, concurrent: bool
) -> None:
    """A final idle refusal or changed source leaves activation effects untouched."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    count = 0
    restarts: list[bool] = []
    ownership: list[bool] = []

    def idle() -> None:
        nonlocal count
        count += 1
        if concurrent:
            path.write_text(CONFIG + "# Concurrent edit\n", encoding="utf-8")
        elif count == 2:
            message = "new lobby"
            raise RuntimeError(message)

    with pytest.raises(RuntimeError):
        activate_config(
            path,
            CONFIG,
            "new",
            idle,
            lambda: restarts.append(True),
            ownership.append,
        )
    assert path.read_text(encoding="utf-8") == CONFIG + (
        "# Concurrent edit\n" if concurrent else ""
    )
    assert restarts == []
    assert ownership == []


def test_restart_failure_records_unactivated_state_and_allows_retry(
    tmp_path: Path,
) -> None:
    """Failed restart records inactive state; retry preserves identical bytes."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    new = registration.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    ownership: list[bool] = []

    def broken() -> None:
        message = "restart failed"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError):
        activate_config(path, CONFIG, new, lambda: None, broken, ownership.append)
    assert path.read_text(encoding="utf-8") == new
    assert ownership == [False]
    inode = path.stat().st_ino
    assert not activate_config(
        path,
        new,
        new,
        lambda: None,
        lambda: None,
        ownership.append,
        retry_restart=True,
    )
    assert path.stat().st_ino == inode
    assert ownership == [False, True]
