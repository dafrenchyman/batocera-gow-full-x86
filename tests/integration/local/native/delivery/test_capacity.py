"""Admit allocations against the actual consuming filesystems and writer."""

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

import batocera_gow.common.storage as native_storage
from batocera_gow.common.records import NativeError, record
from batocera_gow.common.storage import (
    StorageAdmissionError,
    admit_storage,
    storage_observation,
)
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.delivery.admission import (
    image_load_phases,
    local_evidence_admission,
    local_storage_admission,
)
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from tests.integration.local.native.delivery.preparation_fixtures import Target
from tests.integration.local.native.delivery.target_fixtures import DockerOnlyOperations

_GIB = 1024**3


@pytest.mark.parametrize("fault", ["bytes", "inodes", "quota", "unknown"])
def test_consuming_capacity_refuses_before_any_owned_allocation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    tmp_path: Path,
    fault: str,
) -> None:
    """Wire allowance or unrelated home free space cannot supply Docker capacity."""
    observation = storage_observation(tmp_path)
    observation.update(available_bytes=20 * _GIB, available_inodes=1000000)
    if fault == "bytes":
        observation["available_bytes"] = _GIB
    elif fault == "inodes":
        observation["available_inodes"] = 4096
    elif fault == "quota":
        observation["quota"] = "unknown"
    else:
        observation.pop("available_bytes")

    class CapacityTarget(Target):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "image_capacity":
                admit_storage(
                    {"docker": observation},
                    {"load": {"docker": {"bytes": 2 * _GIB, "inodes": 1}}},
                )
            return super().request(value, timeout)

    snapshot, config, images, artifacts = session_inputs
    target = CapacityTarget()
    try:
        with (
            pytest.raises(NativeError),
            NativeSession(
                snapshot=snapshot,
                config=config,
                transport=target,
                images=images,
                artifacts=artifacts,
            ),
        ):
            pytest.fail("Unadmitted storage must not allocate")
        assert target.states == {"foreign-state": "foreign-owner"}
        assert "image_allocate" not in target.actions
        assert target.loads == 0
    finally:
        artifacts.close()


def test_phase_peaks_group_actual_filesystems_without_summing_serial_phases(
    tmp_path: Path,
) -> None:
    """An archive coexisting with unpacked bytes shares the real backing allowance."""
    first = storage_observation(tmp_path)
    first.update(available_bytes=10 * _GIB, available_inodes=1000000)
    alias = dict(first)
    allocations = {
        "archive": {"bytes": 4 * _GIB, "inodes": 1},
        "image-store": {"bytes": 4 * _GIB, "inodes": 1},
    }
    with pytest.raises(NativeError, match="Insufficient"):
        admit_storage(
            {"archive": first, "image-store": alias}, {"load-with-archive": allocations}
        )
    device = alias["device"]
    assert type(device) is int
    distinct = {**alias, "device": device + 1}
    admitted = admit_storage(
        {"archive": first, "image-store": distinct}, {"load-with-archive": allocations}
    )
    assert record(admitted["load-with-archive"])["filesystems"] == 2
    serial = admit_storage(
        {"archive": first, "image-store": alias},
        {
            "export": {"archive": allocations["archive"]},
            "load": {"image-store": allocations["image-store"]},
        },
    )
    assert set(serial) == {"export", "load"}


def test_real_tmpfs_capacity_also_requires_available_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bounded writable tmpfs with free bytes does not establish memory allowance."""
    with tempfile.TemporaryDirectory(
        prefix="gow-capacity-", dir="/dev/shm"
    ) as directory:
        observed = storage_observation(Path(directory))
        assert observed["filesystem"] == "tmpfs"
        monkeypatch.setattr(native_storage, "available_memory", lambda: 0)
        with pytest.raises(NativeError, match="memory"):
            admit_storage(
                {"logs": observed}, {"collect": {"logs": {"bytes": 4096, "inodes": 1}}}
            )


def test_inaccessible_consuming_storage_is_not_an_available_filesystem(
    tmp_path: Path,
) -> None:
    """Missing actual storage refuses instead of inheriting its parent's space."""
    with pytest.raises(FileNotFoundError):
        storage_observation(tmp_path / "missing-store")


@pytest.mark.parametrize(
    ("short_role", "image_store_pressure"),
    [("docker", True), ("image_store", True), ("docker_tmp", False)],
)
def test_remote_capacity_attributes_pressure_to_actual_image_filesystems(
    tmp_path: Path, short_role: str, *, image_store_pressure: bool
) -> None:
    """The real capacity reducer distinguishes an independent Docker tmp device."""
    base = storage_observation(tmp_path)
    roles = ("docker", "image_store", "docker_tmp")

    class StoreCapacity(DockerOnlyOperations):
        def _daemon_storage(self, info: object, daemon: Path) -> dict[str, object]:
            assert record(info)["ID"] == "fixture-daemon"
            assert daemon == Path("/proc/self")
            return {
                role: {
                    **base,
                    "device": index,
                    "available_bytes": 1 if role == short_role else 32 * _GIB,
                }
                for index, role in enumerate(roles)
            }

    request: dict[str, object] = {
        "action": "image_capacity",
        "timeout": 4.0,
        "storage_phases": {
            "image-load": {role: {"bytes": 8192, "inodes": 1} for role in roles}
        },
    }
    with pytest.raises(StorageAdmissionError) as refusal:
        StoreCapacity(request).dispatch()
    assert refusal.value.facts["reason"] == "bytes-insufficient"
    assert refusal.value.facts["image_store_pressure"] is image_store_pressure


def test_local_capacity_queries_use_the_supplied_execution_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ambient Docker settings cannot override an invocation's selected context."""
    monkeypatch.setenv("DOCKER_HOST", "tcp://ambient.invalid:2375")
    environment = {**os.environ, "DOCKER_HOST": "tcp://selected.invalid:2375"}
    with pytest.raises(NativeError, match="mapped-writer"):
        local_storage_admission(
            command=[
                sys.executable,
                str(
                    Path(__file__).parent
                    / "executable_fixtures/native_storage_docker.py"
                ),
            ],
            state_root=tmp_path,
            phases={"tiny-state": {"state": {"bytes": 4096, "inodes": 1}}},
            environment=environment,
            cwd=tmp_path,
        )
    observed = record(json.loads((tmp_path / "storage-query.json").read_bytes()))
    assert observed == {
        "cwd": str(tmp_path),
        "docker_host": "tcp://selected.invalid:2375",
    }
    assert (
        record(local_evidence_admission(tmp_path)["observation"])["device"]
        == tmp_path.stat().st_dev
    )


def test_load_capacity_charges_actual_block_rounding_and_metadata_before_stream(
    tmp_path: Path,
) -> None:
    """A byte-only fitting load still refuses its actual expanded allocation."""
    observed = storage_observation(tmp_path)
    observed.update(available_bytes=4 * _GIB + 5 * 1024**2, allocation_unit=4096)
    phases = image_load_phases(1024**2, 262144)
    load = record(phases["load"])
    observations = dict.fromkeys(load, observed)
    with pytest.raises(native_storage.StorageAdmissionError) as caught:
        admit_storage(observations, {"load": load})
    assert caught.value.facts["phase"] == "load"
    assert caught.value.facts["reason"] == "bytes-insufficient"
    assert caught.value.facts["bytes"] == 6 * _GIB + 37 * 1024**2
    assert caught.value.facts["byte_reserve"] == 4 * _GIB


def test_load_capacity_refuses_unknown_allocation_geometry(tmp_path: Path) -> None:
    """Missing effective-writer geometry is not an implicit 4KiB allowance."""
    observed = storage_observation(tmp_path)
    observed.pop("allocation_unit")
    load = record(image_load_phases(1024**2, 262144)["load"])
    with pytest.raises(native_storage.StorageAdmissionError) as caught:
        admit_storage(dict.fromkeys(load, observed), {"load": load})
    assert caught.value.facts["reason"] == "allowance-unknown"
