"""Admit only positive producer metadata and safe immutable startup receipts."""

import errno
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.display.producer import ProducerMode, load_producer_mode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter

from .backend import Backend


@pytest.mark.parametrize("refresh", [60, 120])
def test_producer_requires_actual_positive_integer_metadata(refresh: int) -> None:
    """A fresh producer supplies every value; no query-time defaults exist."""
    mode = ProducerMode.from_environment(
        {
            "GAMESCOPE_WIDTH": "1280",
            "GAMESCOPE_HEIGHT": "720",
            "GAMESCOPE_REFRESH": str(refresh),
        }
    )
    assert (mode.width, mode.height, mode.refresh) == (1280, 720, refresh)


@pytest.mark.parametrize("bad", ["", "0", "-1", "59.94", "nan", "True"])
def test_invalid_producer_rate_is_not_replaced_with_sixty(bad: str) -> None:
    """Malformed or absent producer data cannot become a nominal fallback."""
    with pytest.raises(ValueError):  # noqa: PT011 - Invalid producer data must refuse, regardless of wording.
        ProducerMode.from_environment(
            {
                "GAMESCOPE_WIDTH": "1280",
                "GAMESCOPE_HEIGHT": "720",
                "GAMESCOPE_REFRESH": bad,
            }
        )


def test_missing_producer_metadata_is_an_error() -> None:
    """A missing dimension refuses startup even when the other values exist."""
    with pytest.raises(ValueError):  # noqa: PT011 - Missing producer metadata must refuse, regardless of wording.
        ProducerMode.from_environment(
            {"GAMESCOPE_HEIGHT": "720", "GAMESCOPE_REFRESH": "60"}
        )


def test_mode_file_refuses_symlinks_and_writable_files(tmp_path: Path) -> None:
    """Producer identity cannot come from redirected or writable application state."""
    path = tmp_path / "producer.json"
    path.write_text('{"width":1280,"height":720,"refresh":120}', encoding="utf-8")
    path.chmod(0o666)
    with pytest.raises(ValueError):  # noqa: PT011 - Writable metadata cannot supply producer authority.
        load_producer_mode(path)
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(OSError) as error:  # noqa: PT011 - errno, not platform wording, is the contract.
        load_producer_mode(link)
    assert error.value.errno == errno.ELOOP


def test_application_owned_mode_file_is_not_producer_authority(tmp_path: Path) -> None:
    """Application uid ownership never passes as root startup metadata."""
    path = tmp_path / "producer.json"
    path.write_text('{"width":1280,"height":720,"refresh":120}', encoding="utf-8")
    path.chmod(0o644)
    if os.geteuid() == 0:
        os.chown(path, 1000, -1)
    with pytest.raises(ValueError):  # noqa: PT011 - Application ownership cannot supply producer authority.
        load_producer_mode(path)


@pytest.mark.parametrize("bad", [0, -1, True])
def test_direct_producer_construction_also_requires_positive_integer_hz(
    bad: int,
) -> None:
    """Frozen public configuration has the same invariant at both entry points."""
    with pytest.raises(ValueError):  # noqa: PT011 - Invalid producer data must refuse, regardless of wording.
        ProducerMode(width=1280, height=720, refresh=bad)


@pytest.mark.usefixtures("root_owned_metadata")
def test_root_owned_mode_file_is_authority_despite_changed_inherited_metadata(
    backend: Backend,
) -> None:
    """A consumer cannot renegotiate the producer by changing its environment."""
    path = backend.root / "producer.json"
    path.write_text('{"width":1280,"height":720,"refresh":120}', encoding="utf-8")
    path.chmod(0o644)
    backend.environment.update(
        GAMESCOPE_WIDTH="640", GAMESCOPE_HEIGHT="480", GAMESCOPE_REFRESH="30"
    )
    adapter = ResolutionAdapter(
        mode=load_producer_mode(path),
        backend=backend.command,
        environment=backend.environment,
    )
    assert "1280x720 px, 120.000000 Hz (current)" in adapter.query().stdout
    assert backend.receipts()[0]["producer"] == {
        "width": 1280,
        "height": 720,
        "refresh": 120,
    }


@pytest.mark.usefixtures("root_owned_metadata")
@pytest.mark.parametrize(
    "content",
    [
        "{}",
        "[]",
        "not-json",
        '{"width":1280,"height":720,"refresh":0}',
        '{"width":1280,"height":720,"refresh":59.94}',
        '{"width":1280,"height":720,"refresh":true}',
        '{"width":1280,"height":720,"refresh":"120"}',
        '{"width":true,"height":720,"refresh":120}',
        '{"width":1280,"height":-1,"refresh":120}',
    ],
)
def test_root_owned_but_invalid_mode_json_cannot_supply_defaults(
    tmp_path: Path, content: str
) -> None:
    """Root ownership alone does not validate the producer metadata contract."""
    path = tmp_path / "producer.json"
    path.write_text(content, encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(ValueError):  # noqa: PT011 - Invalid metadata cannot supply defaults, regardless of wording.
        load_producer_mode(path)


@pytest.mark.usefixtures("root_owned_metadata")
def test_oversized_mode_file_is_refused_before_reading_payload(tmp_path: Path) -> None:
    """Startup metadata is bounded rather than accepting an arbitrary state dump."""
    path = tmp_path / "producer.json"
    path.write_text(" " * 4097, encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(ValueError):  # noqa: PT011 - Oversized metadata must refuse before payload parsing.
        load_producer_mode(path)
