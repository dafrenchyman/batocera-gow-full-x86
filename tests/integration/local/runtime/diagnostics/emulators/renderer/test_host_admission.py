"""Original owned allocation and selected provider prerequisite refusals."""

import errno
import json
import os
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from batocera_gow.host.renderer_provider_remote import observe_provider
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import (
    ProviderError,
    record,
)


@pytest.mark.parametrize(
    "change", ["none", "substituted", "owner", "type", "renamed-home"]
)
def test_provider_consumes_original_native_allocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """Only the exact allocation reaches the read-only provider source query."""
    calls: list[tuple[str, ...]] = []

    class LocalOperations(Operations):
        def docker(self, *args: str) -> str:
            calls.append(args)
            return "[]"

    request: dict[str, object] = {
        "action": "allocate",
        "host_root": str(tmp_path),
        "root_pin": identity(tmp_path.stat()),
        "case_id": "provider-allocation-control",
        "token": "provider-allocation-owner",
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "wolf_container": "provider-source-query",
        "api_socket": "unused",
        "timeout": 2,
    }
    allocation = LocalOperations(request).dispatch()
    pin = record(allocation["pin"])
    state = LocalOperations(request).state()
    evidence = state.path / ".native-evidence"
    request.update(action="provider-observe", pin=pin)
    observer = LocalOperations(request)
    if change == "none":
        result = observer.dispatch()
    else:
        checked = OwnedState.checked

        def change_after_validation(
            self: OwnedState, original_pin: dict[str, object]
        ) -> int:
            home = checked(self, original_pin)
            if change == "owner":
                original = identity(evidence.stat())
                original_pin["evidence"] = [*original[:3], original[3] + 1, original[4]]
            elif change == "type":
                evidence.rmdir()
                evidence.touch()
            elif change == "substituted":
                evidence.rename(self.path / "original-evidence")
                evidence.mkdir(mode=0o700)
            else:
                self.path.rename(self.path.with_name("moved-home"))
                evidence.mkdir(parents=True, mode=0o700)
            return home

        # Exercise the real consumer after its home check. A previously checked
        # directory path is not a substitute for that descriptor.
        monkeypatch.setattr(OwnedState, "checked", change_after_validation)
        result = observe_provider(observer, state, pin)
    failure = record(result["failure"])
    if change in ("none", "renamed-home"):
        assert failure["message"] == "Selected provider Wolf identity is ambiguous"
        assert calls == [("inspect", "provider-source-query")]
    else:
        assert calls == []
        if change == "type":
            assert failure["class"] == "NotADirectoryError"
        else:
            assert failure["message"] == "Provider evidence allocation changed"


@pytest.mark.parametrize("fault", ["missing-render", "wrong-type", "inspect-missing"])
def test_provider_preflight_only_classifies_absence_of_the_selected_resource(
    tmp_path: Path, fault: str
) -> None:
    """Retain the selected path's errno without classifying control errors."""
    render = tmp_path / "selected-render"

    class LocalProvider(Operations):
        """Provide the selected inspection shape without a Docker daemon."""

        @override
        def docker(self, *args: str) -> str:
            """Return only read-only fixture observations for the exact target."""
            if args == ("inspect", "fixture-wolf"):
                if fault == "inspect-missing":
                    render.stat()
                return json.dumps(
                    [
                        {
                            "Config": {"Env": ["NVIDIA_DRIVER_VOLUME_NAME=fixture"]},
                            "State": {"Running": True},
                        }
                    ]
                )
            assert args == ("volume", "inspect", "fixture")
            return json.dumps([{"Name": "fixture", "Mountpoint": str(tmp_path)}])

    operations = LocalProvider(
        {
            "action": "provider-preflight",
            "wolf_container": "fixture-wolf",
            "render_node": str(render),
            "timeout": 2,
            "api_socket": "/fixture/unused.sock",
        }
    )
    if fault == "inspect-missing":
        with pytest.raises(FileNotFoundError) as caught:
            operations.dispatch()
        assert caught.value.filename == str(render)
    elif fault == "wrong-type":
        render.touch()
        with pytest.raises(NativeError) as invalid_device:
            operations.dispatch()
        assert isinstance(invalid_device.value.__cause__, ProviderError)
        assert "not a character device" in str(invalid_device.value.__cause__)
    else:
        result = operations.dispatch()
        assert result["status"] == "unavailable"
        assert result["reason"] == "render-device-missing"
        failure = record(result["failure"])
        assert failure["class"] == "FileNotFoundError"
        assert failure["operation"] == "provider-prerequisites"
        assert failure["errno"] == errno.ENOENT
        assert failure["filename"] == str(render)
