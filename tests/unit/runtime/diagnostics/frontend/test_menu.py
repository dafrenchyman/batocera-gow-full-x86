"""Preserve native frontend menu contracts."""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.frontend import menu as frontend_menu
from batocera_gow.runtime.diagnostics.frontend import native_capture
from batocera_gow.runtime.input.admission import DiagnosticError
from tests.unit.runtime.diagnostics.frontend.menu_fixtures import MenuProbe


@pytest.mark.parametrize(("protocol", "mask"), [("wayland", 0o022), ("x11", 0o077)])
def test_menu_renderer_text_cannot_admit_an_unconfined_live_process(
    menu_probe: MenuProbe, protocol: str, mask: int
) -> None:
    """Real refusal retains complete private output only after writer cleanup."""
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    if int(fields["CapBnd"], 16) == 0:
        pytest.skip("this caller already has no retained capability bound")
    previous_mask = os.umask(mask)
    try:
        with pytest.raises(DiagnosticError, match="ancestry not observed"):
            menu_probe.run(protocol)
    finally:
        os.umask(previous_mask)
    menu_probe.assert_closed()
    assert not list(menu_probe.directory.glob("*.png"))
    assert not list(menu_probe.directory.glob("*.working"))
    assert not list(menu_probe.directory.glob("*.partial"))
    assert (
        menu_probe.collect()
        == (
            f'[GL] Found GL context: "{menu_probe.context}"\n'
            "[GL] Vendor: NVIDIA Corporation, Renderer: synthetic fixture\n"
        ).encode()
    )


@pytest.mark.parametrize("fault", ["growth", "final-collision", "partial-collision"])
def test_menu_log_publication_failures_close_writers_and_preserve_collisions(
    menu_probe: MenuProbe, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual producer failures retain bounds, cleanup and nonreplacement."""
    partial = menu_probe.log.with_name(menu_probe.log.name + ".partial")
    publish = resources.publish_bytes

    def collide(path: Path, data: bytes) -> None:
        if path == menu_probe.log:
            menu_probe.assert_closed()
            target = menu_probe.log if fault == "final-collision" else partial
            target.write_bytes(b"existing evidence")
        publish(path, data)

    expected = DiagnosticError if fault == "growth" else FileExistsError
    if fault == "growth":
        monkeypatch.setattr(frontend_menu, "MAX_MENU_LOG_BYTES", 4)
    else:
        monkeypatch.setattr(frontend_menu, "publish_bytes", collide)
        monkeypatch.setattr(native_capture, "publish_bytes", collide)
    with pytest.raises(expected):
        menu_probe.run()
    menu_probe.assert_closed()
    assert not list(menu_probe.directory.glob("*.working"))
    if fault == "final-collision":
        assert menu_probe.log.read_bytes() == b"existing evidence"
    else:
        assert not menu_probe.log.exists()
    if fault == "partial-collision":
        assert partial.read_bytes() == b"existing evidence"
    else:
        assert not partial.exists()


@pytest.mark.parametrize(
    "name", ["retroarch-wayland.log", "retroarch-wayland.log.working"]
)
def test_menu_log_existing_names_refuse_without_consuming_foreign_files(
    menu_probe: MenuProbe, name: str
) -> None:
    """Public producer admission refuses before starting any owned child."""
    existing = menu_probe.directory / name
    existing.write_bytes(b"unrelated existing evidence")
    with pytest.raises(FileExistsError):
        menu_probe.run()
    assert existing.read_bytes() == b"unrelated existing evidence"
    assert menu_probe.children == []
