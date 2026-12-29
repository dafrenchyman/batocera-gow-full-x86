"""Preserve user rules and refuse redirected or untrusted private directories."""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime.session.labwc_rules import prepare_config
from batocera_gow.runtime.session.labwc_services import prepare_private_udev_directory


def test_labwc_startup_installs_absent_rules_and_preserves_existing_user_rules(
    tmp_path: Path,
) -> None:
    """Stock bootstrap never rewrites existing rules, mode, ownership or bytes."""
    home = tmp_path / "home"
    system = home / "userdata/system"
    system.mkdir(parents=True)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock-rc.xml"
    stock.write_bytes(b"<labwc_config/>\n")
    config = prepare_config(
        runtime=runtime, uid=os.getuid(), gid=os.getgid(), home=home, stock_rules=stock
    )
    rules = system / ".config/labwc/rc.xml"
    assert rules.read_bytes() == b"<labwc_config/>\n"
    assert (config / "rc.xml").resolve() == rules
    assert [
        (config / name).read_bytes()
        for name in ("autostart", "shutdown", "environment")
    ] == [b"", b"", b""]
    rules.write_bytes(b"<user_rules/>\n")
    rules.chmod(0o640)
    before = rules.stat()
    second = tmp_path / "runtime-second"
    second.mkdir()

    prepare_config(
        runtime=second, uid=os.getuid(), gid=os.getgid(), home=home, stock_rules=stock
    )

    assert rules.read_bytes() == b"<user_rules/>\n"
    after = rules.stat()
    assert (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
        after.st_mtime_ns,
    ) == (
        before.st_ino,
        before.st_mode,
        before.st_uid,
        before.st_gid,
        before.st_mtime_ns,
    )


@pytest.mark.parametrize(
    "transport_mode", [None, "stock-eight", "key-menu-once", "stock-eight-extra"]
)
def test_original_transport_repeat_policy_is_private_and_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transport_mode: str | None
) -> None:
    """Only the exact diagnostic opt-in replaces transient rules, never userdata."""
    home = tmp_path / "home"
    rules = home / "userdata/system/.config/labwc/rc.xml"
    rules.parent.mkdir(parents=True)
    original = (
        b"<labwc_config><keyboard><repeatRate>37</repeatRate>"
        b'</keyboard><mouse><context name="Root"/></mouse></labwc_config>'
    )
    rules.write_bytes(original)
    before = rules.stat()
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock.xml"
    stock.write_bytes(b"<labwc_config/>")
    monkeypatch.setenv("GOW_NATIVE_TRANSPORT", "stock-eight")
    if transport_mode not in (None, "stock-eight"):
        with pytest.raises(ValueError, match="Unsupported native transport diagnostic"):
            prepare_config(
                runtime,
                os.getuid(),
                os.getgid(),
                home=home,
                stock_rules=stock,
                transport_mode=transport_mode,
            )
        assert not (runtime / "labwc").exists()
    else:
        config = prepare_config(
            runtime,
            os.getuid(),
            os.getgid(),
            home=home,
            stock_rules=stock,
            transport_mode=transport_mode,
        )
        selected = config / "rc.xml"
        if transport_mode is None:
            assert selected.is_symlink()
            assert selected.read_bytes() == original
        else:
            assert not selected.is_symlink()
            assert b"<repeatRate>0</repeatRate>" in selected.read_bytes()
            assert b'name="Root"' in selected.read_bytes()
            assert selected.stat().st_uid == os.getuid()
    assert rules.read_bytes() == original
    after = rules.stat()
    assert (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
        after.st_mtime_ns,
    ) == (
        before.st_ino,
        before.st_mode,
        before.st_uid,
        before.st_gid,
        before.st_mtime_ns,
    )


@pytest.mark.parametrize("malformation", ["dtd", "encoded-dtd", "oversized"])
def test_diagnostic_projection_refuses_unsafe_xml_before_parsing(
    tmp_path: Path, malformation: str
) -> None:
    """User-owned XML cannot add entity declarations or unbounded parser input."""
    home = tmp_path / "home"
    rules = home / "userdata/system/.config/labwc/rc.xml"
    rules.parent.mkdir(parents=True)
    declaration = (
        '<!DOCTYPE labwc_config [<!ENTITY name "Root">]>'
        '<labwc_config><mouse><context name="&name;"/></mouse></labwc_config>'
    )
    original = (
        b" " * (2 * 1024 * 1024 + 1)
        if malformation == "oversized"
        else declaration.encode("utf-16" if malformation == "encoded-dtd" else "utf-8")
    )
    rules.write_bytes(original)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock.xml"
    stock.write_bytes(b"<labwc_config/>")
    with pytest.raises(RuntimeError, match="LabWC diagnostic rules"):
        prepare_config(
            runtime,
            os.getuid(),
            os.getgid(),
            home=home,
            stock_rules=stock,
            transport_mode="stock-eight",
        )
    assert rules.read_bytes() == original
    assert not (runtime / "labwc/rc.xml").exists()


@pytest.mark.parametrize("linked", [".config", ".config/labwc", ".config/labwc/rc.xml"])
def test_labwc_startup_refuses_redirected_userdata_without_chowning_target(
    tmp_path: Path,
    linked: str,
) -> None:
    """No root write/chown can follow a user-supplied configuration redirection."""
    home = tmp_path / "home"
    system = home / "userdata/system"
    system.mkdir(parents=True)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    stock = tmp_path / "stock-rc.xml"
    stock.write_bytes(b"<labwc_config/>\n")
    outside = tmp_path / "unrelated"
    outside.mkdir()
    before = outside.stat()
    link = system / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside)

    with pytest.raises((OSError, RuntimeError)):
        prepare_config(
            runtime=runtime,
            uid=os.getuid(),
            gid=os.getgid(),
            home=home,
            stock_rules=stock,
        )

    after = outside.stat()
    assert (after.st_ino, after.st_mode, after.st_uid, after.st_gid) == (
        before.st_ino,
        before.st_mode,
        before.st_uid,
        before.st_gid,
    )
    assert list(outside.iterdir()) == []


def test_private_udev_refuses_redirected_directory_without_touching_target(
    tmp_path: Path,
) -> None:
    """The real no-follow boundary never creates metadata in a redirected tree."""
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "udev"
    link.symlink_to(outside, target_is_directory=True)
    before = outside.stat()

    with pytest.raises(NotADirectoryError):
        prepare_private_udev_directory(link)

    after = outside.stat()
    assert (before.st_ino, before.st_mode, before.st_uid, before.st_gid) == (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
    )
    assert list(outside.iterdir()) == []


def test_private_udev_refuses_writable_existing_tree_without_repair(
    tmp_path: Path,
) -> None:
    """Untrusted existing directories are neither chmodded nor populated."""
    directory = tmp_path / "udev"
    directory.mkdir()
    directory.chmod(0o777)
    before = directory.stat()

    with pytest.raises(RuntimeError, match="root-controlled"):
        prepare_private_udev_directory(directory)

    after = directory.stat()
    assert (before.st_ino, before.st_mode, before.st_uid, before.st_gid) == (
        after.st_ino,
        after.st_mode,
        after.st_uid,
        after.st_gid,
    )
    assert list(directory.iterdir()) == []
