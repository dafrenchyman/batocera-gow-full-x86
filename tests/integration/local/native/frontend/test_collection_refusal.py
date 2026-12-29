"""Test collection refusal."""

import dataclasses
import errno
import json
import os
import stat
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, text
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.coordination.tools import install_fixture_tools
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.session_inputs import FakeClock


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("docker-absent", ("NativeError", "External operation failed: docker", None)),
        ("init-gone", ("ProcessLookupError", os.strerror(errno.ESRCH), errno.ESRCH)),
        ("foreign-owner", ("NativeError", "Owned container identity mismatch", None)),
    ],
)
def test_frontend_collection_retains_originals_when_live_keyboard_inspection_refuses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    expected: tuple[str, str, int | None],
) -> None:
    """Real private files and SSH protocol survive a failing live Docker query."""
    install_fixture_tools(
        tmp_path,
        monkeypatch,
        {
            "ssh": Path(__file__).parents[1]
            / "transport/executable_fixtures/ssh_payload.py",
            "docker": Path(__file__).parents[1]
            / "coordination/executable_fixtures/inspection_docker.py",
        },
    )
    container_record = tmp_path / "container.json"
    monkeypatch.setenv("INSPECTION_CONTAINER", str(container_record))
    container_id = "e" * 64
    if fault == "docker-absent":
        monkeypatch.setenv("INSPECTION_ABSENT_CONTAINER", container_id)
    helper = files("batocera_gow.host").joinpath("remote_payload/native/request.py")
    transport = SSHTransport(
        SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
    )
    uid, gid = os.getuid() or 1000, os.getgid() or 1000
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = get_case("frontend/full@720p120")
    settings = dataclasses.replace(
        config((definition.id,)),
        host_root=str(tmp_path),
        uid=uid,
        gid=gid,
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=120),
    )
    originals = {
        "startup.json": b'{ "uid": %d, "gid": %d }\n' % (uid, gid),
        "frontend-probe.json": (
            b'{ "status": "passed", "keyboard_source": { "phase": "withdrawn" } }\n'
        ),
        "selected.log": b"original frontend observation\n",
    }
    run_id = "e" * 32
    with Artifacts(tmp_path / "evidence", run_id) as artifacts:
        coordinator = Coordinator(settings, transport, FakeClock(), artifacts, run_id)
        coordinator.preflight["root_pin"] = identity(tmp_path.stat())
        case = NativeCase(
            name="frontend",
            case_id=run_id + "-frontend",
            token=uuid4().hex,
            payload={},
            runner={},
            container_id=container_id,
            canonical_id=definition.id,
        )
        coordinator.call("allocate", 10, case)
        home = tmp_path / "test-runs" / case.case_id
        assert (home / ".native-owner").read_text(encoding="utf-8") == case.token
        for name, data in originals.items():
            source = home / ".native-evidence" / name
            source.write_bytes(data)
            source.chmod(0o600)
            os.chown(source, uid, gid)
        owner = "foreign-owner" if fault == "foreign-owner" else case.token
        container_record.write_text(
            json.dumps(
                [
                    {
                        "Id": container_id,
                        "Image": settings.image,
                        "Config": {"Labels": {"io.gow.integration.owner": owner}},
                        "Mounts": [{"Destination": "/home/retro", "Source": str(home)}],
                        "State": {"Pid": 2**31 - 1},  # Outside Linux's PID range.
                    }
                ]
            ),
            encoding="utf-8",
        )
        with pytest.raises(
            NativeError, match=r"^Native keyboard independent root inspection refused$"
        ):
            collect(coordinator=coordinator, case=case, deadline=10)
        for name, data in originals.items():
            assert (artifacts.path / ("frontend-" + name)).read_bytes() == data
        assert case.report == json.loads(originals["frontend-probe.json"])
        assert not case.behavior_passed
        assert case.keyboard_observation is None
        assert not (artifacts.path / "frontend-keyboard-root.json").exists()
        (failure,) = case.diagnostic_failures
        assert failure["operation"] == "inspect-keyboard-source"
        assert failure["operands"] == {"case_id": case.case_id}
        error_class, message, error_number = expected
        assert failure["class"] == error_class
        assert failure["errno"] == error_number
        assert message in text(failure["message"])
        retained = artifacts.path / "frontend-keyboard-inspection-failure.json"
        assert json.loads(retained.read_bytes()) == failure
        assert stat.S_IMODE(retained.stat().st_mode) == 0o600
