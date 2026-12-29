"""Dispatch installed probes from immutable image selection."""

import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    entrypoint as transport_probe_entrypoint,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
)


@pytest.mark.parametrize("backend", ["stock-labwc", "xwayland-openbox"])
def test_installed_probe_dispatch_uses_immutable_selection_and_publishes_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
) -> None:
    """The real entry point never guesses legacy43 from DISPLAY or a missing cookie."""
    selection = tmp_path / "image-selection.json"
    selection.write_text(
        json.dumps(
            {
                "release": "44" if backend == "stock-labwc" else "43.1",
                "cpu_variant": "v3" if backend == "stock-labwc" else "generic",
                "display_backend": backend,
            }
        ),
        encoding="utf-8",
    )
    original_lstat = Path.lstat

    def root_owned(path: Path) -> os.stat_result:
        info = original_lstat(path)
        if path == selection:
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(Path, "lstat", root_owned)
    monkeypatch.setattr(transport_probe_entrypoint, "RUNTIME_ROOT", tmp_path)
    monkeypatch.setattr(os, "getuid", lambda: 0)
    monkeypatch.setenv("GOW_INPUT_TRIAL_RESULTS", str(tmp_path))
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.delenv("XAUTHORITY", raising=False)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    assert transport_probe_entrypoint.main() == 1
    result = evidence.object_record(
        json.loads((tmp_path / "transport-probe.json").read_bytes())
    )
    assert result["status"] == "failed"
    assert result["cases"] == []
    assert result["cleanup"] == {"status": "passed", "errors": []}
    if backend == "stock-labwc":
        assert result["errors"] == ["Native receiver requires stock app identity"]
        reference = evidence.object_record(result["native_transport"])
        data = (tmp_path / "native-transport-consumers.json").read_bytes()
        assert reference["bytes"] == len(data)
        assert evidence.object_record(json.loads(data))["not_run_cases"] == [
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
            "hold-source",
            "remove-source",
            "hold-final",
            "remove-final",
            "complete",
        ]
        assert (
            tmp_path / "native-transport-consumers.json"
        ).stat().st_mode & 0o777 == 0o600
    else:
        assert result["errors"] == ["probe must run as the non-root application UID"]
        assert "native_transport" not in result
