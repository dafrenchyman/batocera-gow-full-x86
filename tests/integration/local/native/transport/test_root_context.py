"""Read private stock context with exact owner, inode and byte identity."""

import base64
import errno
import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.input import context as stock_context


def test_readonly_context_state_pins_actual_inode_bytes_and_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual persisted file changes remain visible without app write authority."""
    path = tmp_path / "hotkeygen.state"
    monkeypatch.setattr(stock_context, "CONTEXT_PATH", path)
    assert stock_context.context_file(os.getuid()) is None
    raw = b'{"context":{"name":"trial","keys":{"menu":"KEY_SPACE"}}}\n'
    path.write_bytes(raw)
    first = stock_context.context_file(os.getuid())
    assert first is not None
    info = path.stat()
    assert first["identity"] == [info.st_dev, info.st_ino]
    assert first["uid"] == os.getuid()
    encoded = first["bytes_base64"]
    assert isinstance(encoded, str)
    assert base64.b64decode(encoded, validate=True) == raw
    assert first["value"] == {
        "context": {"name": "trial", "keys": {"menu": "KEY_SPACE"}}
    }
    path.write_bytes(raw.replace(b"trial", b"other"))
    second = stock_context.context_file(os.getuid())
    assert second is not None
    assert second["identity"] == first["identity"]
    assert second["bytes_base64"] != first["bytes_base64"]
    path.chmod(0o666)
    with pytest.raises(PermissionError, match="ownership"):
        stock_context.context_file(os.getuid())


def test_readonly_stock_context_refuses_symlinks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An expected basename cannot redirect the privileged observer elsewhere."""
    target = tmp_path / "keep"
    raw = b'{"context":{"name":"keep","keys":{}}}\n'
    target.write_bytes(raw)
    path = tmp_path / "hotkeygen.state"
    path.symlink_to(target)
    monkeypatch.setattr(stock_context, "CONTEXT_PATH", path)
    with pytest.raises(OSError, match=os.strerror(errno.ELOOP)) as refused:
        stock_context.context_file(os.getuid())
    assert refused.value.errno == errno.ELOOP
    assert target.read_bytes() == raw


def test_readonly_stock_context_refuses_replacement_during_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual atomic replacement cannot join old bytes to a new file identity."""
    path = tmp_path / "hotkeygen.state"
    path.write_bytes(b'{"context":{"name":"first","keys":{}}}\n')
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b'{"context":{"name":"second","keys":{}}}\n')
    identity = path.stat().st_dev, path.stat().st_ino
    original_read = os.read

    def replace_after_read(descriptor: int, size: int) -> bytes:
        content = original_read(descriptor, size)
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) == identity:
            replacement.replace(path)
        return content

    monkeypatch.setattr(stock_context, "CONTEXT_PATH", path)
    monkeypatch.setattr(os, "read", replace_after_read)
    with pytest.raises(RuntimeError, match="changed during ownership observation"):
        stock_context.context_file(os.getuid())
    assert not replacement.exists()
    assert json.loads(path.read_bytes())["context"]["name"] == "second"
