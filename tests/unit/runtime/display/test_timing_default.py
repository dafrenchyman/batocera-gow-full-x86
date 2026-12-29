"""Exercise startup timing ownership against real disposable userdata files."""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime.display.timing_default import supply_timing_default


def test_absent_default_follows_fresh_producer_without_rewriting_correct_file(
    tmp_path: Path,
) -> None:
    """Only the project key changes; unchanged startup retains inode and metadata."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    original = b"# operator bytes\r\nother.setting = yes\r\n"
    config.write_bytes(original)
    config.chmod(0o640)
    os.setxattr(config, "user.timing-test", b"keep")

    result = supply_timing_default(home=tmp_path, producer_refresh=60)

    assert result.disposition == "installed"
    assert (
        config.read_bytes() == original + b"global.retroarch.video_refresh_rate=60\r\n"
    )
    assert config.stat().st_mode & 0o7777 == 0o640
    assert os.getxattr(config, "user.timing-test") == b"keep"
    before = config.stat()
    assert (
        supply_timing_default(home=tmp_path, producer_refresh=60).disposition
        == "unchanged"
    )
    assert config.stat() == before

    assert (
        supply_timing_default(home=tmp_path, producer_refresh=120).disposition
        == "updated"
    )
    assert (
        config.read_bytes() == original + b"global.retroarch.video_refresh_rate=120\r\n"
    )
    assert config.stat().st_mode & 0o7777 == 0o640
    assert os.getxattr(config, "user.timing-test") == b"keep"


@pytest.mark.parametrize("prior_owned", [False, True])
def test_direct_generated_user_timing_refuses_before_any_policy_write(
    tmp_path: Path,
    *,
    prior_owned: bool,
) -> None:
    """Never clobber the direct107 edit that stock otherwise preserves."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"# user settings\n")
    if prior_owned:
        supply_timing_default(home=tmp_path, producer_refresh=60)
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    generated.parent.mkdir(parents=True)
    generated.write_bytes(b'video_refresh_rate = "107"\n')
    before = {path: path.read_bytes() for path in system.rglob("*") if path.is_file()}

    with pytest.raises(RuntimeError, match="generated timing"):
        supply_timing_default(home=tmp_path, producer_refresh=120)

    assert {
        path: path.read_bytes() for path in system.rglob("*") if path.is_file()
    } == before


def test_previous_owned_generated_rate_allows_fresh_producer_update(
    tmp_path: Path,
) -> None:
    """Value-based ownership admits stock generation from the prior owned global."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"# settings\n")
    supply_timing_default(home=tmp_path, producer_refresh=60)
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    generated.parent.mkdir(parents=True)
    original = b'video_refresh_rate = "60"\nvideo_vsync = "true"\n'
    generated.write_bytes(original)

    result = supply_timing_default(home=tmp_path, producer_refresh=120)

    assert result.disposition == "updated"
    assert generated.read_bytes() == original
    assert (
        config.read_bytes() == b"# settings\nglobal.retroarch.video_refresh_rate=120\n"
    )


@pytest.mark.parametrize(
    ("scope", "rate"),
    [
        ("mrboom", 117),
        ('mrboom.folder["/userdata/roms/mrboom"]', 115),
        ('mrboom["MrBoom.libretro"]', 113),
    ],
)
def test_stock_scoped_generation_preserves_restart_and_fresh_default(
    tmp_path: Path, scope: str, rate: int
) -> None:
    """A current explicit policy plus stock's full copy admits its generated rate."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"# settings\n")
    supply_timing_default(home=tmp_path, producer_refresh=120)
    config.write_bytes(
        config.read_bytes() + f"{scope}.retroarch.video_refresh_rate={rate}\n".encode()
    )
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    copy = generated.parent / "config/remaps/common/common.rmp"
    copy.parent.mkdir(parents=True)
    content = f'video_refresh_rate = "{rate}"\nvideo_vsync = "true"\n'.encode()
    generated.write_bytes(content)
    copy.write_bytes(content)
    before = config.read_bytes()

    unchanged = supply_timing_default(home=tmp_path, producer_refresh=120)
    updated = supply_timing_default(home=tmp_path, producer_refresh=144)

    assert unchanged.disposition == "unchanged"
    assert updated.disposition == "updated"
    assert unchanged.problems
    assert updated.problems
    assert generated.read_bytes() == copy.read_bytes() == content
    assert config.read_bytes() == before.replace(
        b"global.retroarch.video_refresh_rate=120\n",
        b"global.retroarch.video_refresh_rate=144\n",
    )


@pytest.mark.parametrize(
    "conflict",
    ["missing-copy", "changed-copy", "direct-edit", "removed-policy", "unmanaged"],
)
def test_scope_attribution_requires_owned_global_policy_and_full_stock_copy(
    tmp_path: Path, conflict: str
) -> None:
    """Neither a matching rate alone nor stock's copy alone admits direct edits."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"")
    if conflict != "unmanaged":
        supply_timing_default(home=tmp_path, producer_refresh=120)
    if conflict != "removed-policy":
        config.write_bytes(
            config.read_bytes() + b"mrboom.retroarch.video_refresh_rate=117\n"
        )
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    copy = generated.parent / "config/remaps/common/common.rmp"
    copy.parent.mkdir(parents=True)
    content = b'video_refresh_rate = "117"\nvideo_vsync = "true"\n'
    generated.write_bytes(content)
    if conflict != "missing-copy":
        copy.write_bytes(
            content + b"# user remap edit\n" if conflict == "changed-copy" else content
        )
    if conflict == "direct-edit":
        generated.write_bytes(b'video_refresh_rate = "107"\n')
    before = {path: path.read_bytes() for path in system.rglob("*") if path.is_file()}

    with pytest.raises(RuntimeError, match="generated timing"):
        supply_timing_default(home=tmp_path, producer_refresh=144)

    assert {
        path: path.read_bytes() for path in system.rglob("*") if path.is_file()
    } == before


def test_copied_raw_timing_without_matching_policy_is_not_admitted(
    tmp_path: Path,
) -> None:
    """Stock can copy a raw107, so equal files without matching policy prove nothing."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"")
    supply_timing_default(home=tmp_path, producer_refresh=120)
    config.write_bytes(
        config.read_bytes() + b"mrboom.retroarch.video_refresh_rate=117\n"
    )
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    copy = generated.parent / "config/remaps/common/common.rmp"
    copy.parent.mkdir(parents=True)
    content = b'video_refresh_rate = "107"\n'
    generated.write_bytes(content)
    copy.write_bytes(content)
    before = config.read_bytes()

    with pytest.raises(RuntimeError, match="generated timing"):
        supply_timing_default(home=tmp_path, producer_refresh=120)

    assert generated.read_bytes() == copy.read_bytes() == content
    assert config.read_bytes() == before


@pytest.mark.parametrize("initial", [b"120", b"60", b"auto"])
def test_preexisting_global_never_becomes_project_owned(
    tmp_path: Path,
    initial: bytes,
) -> None:
    """Even an existing matching120 is user policy on this and future producers."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    original = b"global.retroarch.video_refresh_rate=" + initial + b"\n"
    config.write_bytes(original)
    before = config.stat()

    first = supply_timing_default(home=tmp_path, producer_refresh=120)
    second = supply_timing_default(home=tmp_path, producer_refresh=144)

    assert first.disposition == second.disposition == "preserved-user"
    assert bool(first.problems) == (initial != b"120")
    assert second.problems
    assert config.read_bytes() == original
    assert config.stat().st_ino == before.st_ino
    assert config.stat().st_mtime_ns == before.st_mtime_ns


@pytest.mark.parametrize(
    "edited",
    [
        b"global.retroarch.video_refresh_rate=107\n",
        b"global.retroarch.video_refresh_rate = 120\n",
        b"",
    ],
)
def test_user_edit_or_deletion_permanently_relinquishes_key(
    tmp_path: Path,
    edited: bytes,
) -> None:
    """Preserve matching user edits and never resurrect an intentional deletion."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"")
    supply_timing_default(home=tmp_path, producer_refresh=60)
    config.write_bytes(edited)

    assert (
        supply_timing_default(home=tmp_path, producer_refresh=120).disposition
        == "preserved-user"
    )
    assert (
        supply_timing_default(home=tmp_path, producer_refresh=144).disposition
        == "preserved-user"
    )
    assert config.read_bytes() == edited


def test_unchanged_global_does_not_hide_later_direct_generated_edit(
    tmp_path: Path,
) -> None:
    """Conflict protection also runs when no global rate update would be needed."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    (system / "batocera.conf").write_bytes(b"")
    supply_timing_default(home=tmp_path, producer_refresh=60)
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    generated.parent.mkdir(parents=True)
    generated.write_bytes(b'video_refresh_rate = "107"\n')

    with pytest.raises(RuntimeError, match="generated timing"):
        supply_timing_default(home=tmp_path, producer_refresh=60)


@pytest.mark.parametrize(
    "target", ["batocera.conf", ".gow-full-x86-timing.json", "configs"]
)
def test_symlink_paths_cannot_modify_unrelated_content(
    tmp_path: Path, target: str
) -> None:
    """Neither the policy destination, journal nor generated traversal follows links."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    (system / "batocera.conf").write_bytes(b"")
    outside = tmp_path / "outside"
    outside.write_bytes(b"protected\n")
    destination = system / target
    destination.unlink(missing_ok=True)
    destination.symlink_to(outside)

    with pytest.raises((OSError, RuntimeError)):
        supply_timing_default(home=tmp_path, producer_refresh=120)

    assert outside.read_bytes() == b"protected\n"


@pytest.mark.parametrize(
    "content",
    [
        b'video_refresh_rate = "120"\n',
        b'#include "user.cfg"\n',
        b'video_refresh_rate = "60"\nvideo_refresh_rate = "60"\n',
    ],
)
def test_initial_unmanaged_generated_timing_is_never_adopted(
    tmp_path: Path,
    content: bytes,
) -> None:
    """Even producer-matching existing generated values are not ownership evidence."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"")
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    generated.parent.mkdir(parents=True)
    generated.write_bytes(content)

    with pytest.raises(RuntimeError, match="generated timing"):
        supply_timing_default(home=tmp_path, producer_refresh=120)

    assert config.read_bytes() == b""
    assert not (system / ".gow-full-x86-timing.json").exists()
    assert generated.read_bytes() == content


@pytest.mark.parametrize("refresh", [0, -1])
def test_invalid_producer_does_not_write_userdata(tmp_path: Path, refresh: int) -> None:
    """There is no sixty-Hz fallback for absent or invalid producer authority."""
    with pytest.raises(ValueError, match="positive integer"):
        supply_timing_default(home=tmp_path, producer_refresh=refresh)
    assert list(tmp_path.iterdir()) == []


def test_duplicate_global_key_refuses_before_ownership(tmp_path: Path) -> None:
    """Ambiguous parser inputs never become an implicitly owned policy."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    original = (
        b"global.retroarch.video_refresh_rate=60\n"
        b"global.retroarch.video_refresh_rate=120\n"
    )
    config.write_bytes(original)

    with pytest.raises(RuntimeError, match="duplicate timing"):
        supply_timing_default(home=tmp_path, producer_refresh=120)

    assert config.read_bytes() == original
    assert not (system / ".gow-full-x86-timing.json").exists()


def test_pending_transaction_refuses_without_guessing_or_repair(tmp_path: Path) -> None:
    """The persisted pending marker is a failure, never permission to adopt bytes."""
    system = tmp_path / "userdata/system"
    system.mkdir(parents=True)
    config = system / "batocera.conf"
    config.write_bytes(b"global.retroarch.video_refresh_rate=60\n")
    marker = system / ".gow-full-x86-timing.json"
    marker.write_bytes(
        b'{"schema":1,"owned":true,"pending":true,'
        b'"line":"global.retroarch.video_refresh_rate=60\\n","refresh":60}\n'
    )
    before = {path.name: path.read_bytes() for path in system.iterdir()}

    with pytest.raises(RuntimeError, match="interrupted timing ownership"):
        supply_timing_default(home=tmp_path, producer_refresh=120)

    assert {path.name: path.read_bytes() for path in system.iterdir()} == before
