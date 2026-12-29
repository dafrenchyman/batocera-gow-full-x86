"""Backup ordering and metadata freshness before atomic activation."""

import os
import stat
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload.deployment.activation import (
    ActivationError,
    activate_config,
)


def test_backup_precedes_write_and_preserves_original_metadata(tmp_path: Path) -> None:
    """Back up original bytes, then preserve config owner, mode and xattrs."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    config.chmod(0o640)
    os.setxattr(config, "user.gow-test", b"original attribute")
    before = config.stat()
    saved = tmp_path / "backup.toml"
    events: list[str] = []
    ownership: list[bool] = []

    def backup() -> None:
        assert config.read_text(encoding="utf-8") == "original"
        assert config.stat().st_ino == before.st_ino
        saved.write_bytes(config.read_bytes())
        events.append("backup")

    def restart() -> None:
        assert config.read_text(encoding="utf-8") == "changed"
        events.append("restart")

    assert activate_config(
        config_path=config,
        expected_config="original",
        text="changed",
        idle=lambda: None,
        restart=restart,
        ownership=ownership.append,
        backup=backup,
    )
    after = config.stat()
    assert saved.read_text(encoding="utf-8") == "original"
    assert after.st_ino != before.st_ino
    assert (after.st_uid, after.st_gid, stat.S_IMODE(after.st_mode)) == (
        before.st_uid,
        before.st_gid,
        0o640,
    )
    assert os.getxattr(config, "user.gow-test") == b"original attribute"
    assert events == ["backup", "restart"]
    assert ownership == [False, True]


@pytest.mark.parametrize("failure", ["changed", "callback", "restart"])
def test_backup_and_activation_failures_retain_original_state(
    tmp_path: Path, failure: str
) -> None:
    """Refuse post-backup edits and preserve original callback/restart failures."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    before = config.stat()
    ownership: list[bool] = []
    restarts: list[str] = []
    backups: list[str] = []
    error = OSError(5, "original private failure")

    def backup() -> None:
        backups.append(config.read_text(encoding="utf-8"))
        if failure == "changed":
            config.write_text("concurrent", encoding="utf-8")
        elif failure == "callback":
            raise error

    def restart() -> None:
        restarts.append("restart")
        raise error

    with pytest.raises(ActivationError if failure == "changed" else OSError) as caught:
        activate_config(
            config_path=config,
            expected_config="original",
            text="changed",
            idle=lambda: None,
            restart=restart,
            ownership=ownership.append,
            backup=backup,
        )
    assert backups == ["original"]
    assert (
        config.read_text(encoding="utf-8")
        == {"changed": "concurrent", "callback": "original", "restart": "changed"}[
            failure
        ]
    )
    assert ownership == ([False] if failure == "restart" else [])
    assert restarts == (["restart"] if failure == "restart" else [])
    if failure != "restart":
        assert config.stat().st_ino == before.st_ino
    else:
        assert config.stat().st_ino != before.st_ino
    if failure != "changed":
        assert caught.value is error
    assert sorted(path.name for path in tmp_path.iterdir()) == ["config.toml"]


def test_unchanged_config_does_not_invoke_backup_or_restart(tmp_path: Path) -> None:
    """Optional backups do not add effects to an already-applied configuration."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    events: list[str] = []
    assert not activate_config(
        config_path=config,
        expected_config="original",
        text="original",
        idle=lambda: None,
        restart=lambda: events.append("restart"),
        ownership=lambda active: events.append(str(active)),
        backup=lambda: events.append("backup"),
    )
    assert events == []


def test_changed_source_refuses_before_backup(tmp_path: Path) -> None:
    """A backup callback is not an effect available before fresh source comparison."""
    config = tmp_path / "config.toml"
    config.write_text("concurrent", encoding="utf-8")
    effects: list[str] = []
    with pytest.raises(ActivationError):
        activate_config(
            config_path=config,
            expected_config="original",
            text="changed",
            idle=lambda: None,
            restart=lambda: effects.append("restart"),
            ownership=lambda active: effects.append(str(active)),
            backup=lambda: effects.append("backup"),
        )
    assert config.read_text(encoding="utf-8") == "concurrent"
    assert effects == []


@pytest.mark.parametrize("mutation", ["mode", "xattr", "inode"])
def test_same_bytes_metadata_change_after_backup_refuses_replacement(
    tmp_path: Path,
    mutation: str,
) -> None:
    """An operator metadata edit cannot be erased by the final atomic replacement."""
    config = tmp_path / "config.toml"
    config.write_text("original", encoding="utf-8")
    config.chmod(0o640)
    backup = tmp_path / "backup.toml"
    effects: list[str] = []

    def retain_and_change() -> None:
        backup.write_bytes(config.read_bytes())
        if mutation == "mode":
            config.chmod(0o600)
        elif mutation == "xattr":
            os.setxattr(config, "user.operator", b"new policy")
        else:
            replacement = tmp_path / "operator-edit"
            replacement.write_bytes(config.read_bytes())
            replacement.chmod(0o640)
            replacement.replace(config)

    with pytest.raises(ActivationError, match="source config changed"):
        activate_config(
            config_path=config,
            expected_config="original",
            text="candidate",
            idle=lambda: None,
            restart=lambda: effects.append("restart"),
            ownership=lambda _active: effects.append("ownership"),
            backup=retain_and_change,
        )
    assert config.read_text(encoding="utf-8") == "original"
    assert backup.read_text(encoding="utf-8") == "original"
    assert effects == []
    if mutation == "mode":
        assert stat.S_IMODE(config.stat().st_mode) == 0o600
    elif mutation == "xattr":
        assert os.getxattr(config, "user.operator") == b"new policy"
