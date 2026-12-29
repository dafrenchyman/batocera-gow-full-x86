"""Test xemu disc."""

import errno
import json
import tomllib
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
)

from .consumption_observers import local_input_view
from .global_patches import patch_original_global
from .xemu_consumption_files import write_xbox_settings
from .xemu_mount_fixtures import owned_xbox_disc_probe


@pytest.mark.parametrize(
    "settings",
    ["bounded", "oversized", "symlink", "directory", "malformed", "invalid-utf8"],
)
def test_xbox_disc_requires_bounded_nofollow_generated_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: str
) -> None:
    """Consume the selected ISO without rewriting or following generated TOML."""
    disc, config = tmp_path / "private-disc.iso", tmp_path / "xemu.toml"
    target = tmp_path / "private-config"
    disc.write_bytes(b"private immutable ISO fixture")
    write_xbox_settings(config, disc, "none")
    original = config.read_bytes()
    if settings in ("bounded", "oversized"):
        size = 65536 if settings == "bounded" else 65537
        config.write_bytes(original + b"#" + b"x" * (size - len(original) - 1))
    elif settings == "symlink":
        config.rename(target)
        config.symlink_to(target)
    elif settings == "directory":
        config.unlink()
        config.mkdir()
    elif settings == "malformed":
        config.write_text("private invalid TOML [[[", encoding="utf-8")
    else:
        config.write_bytes(b"\xffprivate invalid encoding")
    patch_original_global(monkeypatch=monkeypatch, name="XEMU_CONFIG", value=config)
    patch_original_global(
        monkeypatch=monkeypatch,
        name="Path",
        value=local_input_view(
            {"/userdata/roms": tmp_path}, {}, tmp_path / "unused-status"
        ),
    )
    probe = owned_xbox_disc_probe(tmp_path, disc.name)
    if settings == "bounded":
        assert probe.xemu.xemu_disc() == disc
        assert config.stat().st_size == 65536
    elif settings == "symlink":
        with pytest.raises(OSError, match=r"\[Errno 40\]") as refused:
            probe.xemu.xemu_disc()
        assert refused.value.errno == errno.ELOOP
        assert target.read_bytes() == original
        assert config.is_symlink()
    elif settings == "directory":
        with pytest.raises(IsADirectoryError):
            probe.xemu.xemu_disc()
    elif settings == "malformed":
        with pytest.raises(tomllib.TOMLDecodeError):
            probe.xemu.xemu_disc()
    elif settings == "invalid-utf8":
        with pytest.raises(UnicodeDecodeError):
            probe.xemu.xemu_disc()
    else:
        with pytest.raises(ProbeError):
            probe.xemu.xemu_disc()
    assert disc.read_bytes() == b"private immutable ISO fixture"
    assert "private" not in json.dumps(probe.result)
    assert probe.result["native_device_consumption"] == {"status": "untested"}
