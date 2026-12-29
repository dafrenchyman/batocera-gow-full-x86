"""Stock-base fixture and behavior contracts."""

from pathlib import Path

import pytest

from batocera_gow.builder.inventory.records import integer
from batocera_gow.common.records import NativeError
from batocera_gow.common.storage import admit_storage, storage_observation
from batocera_gow.host.build import operation as storage_module
from batocera_gow.host.build import stock
from tests.integration.local.build.stock.fixtures import TinyStockBuild


@pytest.mark.parametrize("fault", ["quota", "inodes", "bytes", "missing-tmp"])
def test_base_storage_refusal_preserves_inputs_and_application_before_load(
    stock_build: TinyStockBuild,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Unknown actual storage cannot inherit a claimed temporary path's allowance."""
    build = stock_build
    image = build.root / "cache/official-fixture.img.gz"
    before = image.read_bytes()

    def admission(
        *,
        command: object,
        state_root: Path,
        phases: dict[str, object],
        environment: object,
        cwd: Path,
    ) -> dict[str, object]:
        del command, environment, cwd
        observed = storage_observation(state_root)
        observations = {
            role: dict(observed)
            for role in ("state", "docker", "image_store", "docker_tmp")
        }
        # The first discovery has no layer measurements yet. Apply growth
        # exhaustion at the later load boundary, and unknown policy immediately.
        if fault == "quota":
            observations["image_store"]["quota"] = "unknown"
        elif fault == "missing-tmp":
            observations["docker_tmp"] = storage_observation(
                state_root / "absent-daemon-tmp"
            )
        elif "load-save-verification" in phases:
            observations["docker_tmp"][
                "available_bytes" if fault == "bytes" else "available_inodes"
            ] = 0
        return {
            "observations": observations,
            "admission": admit_storage(observations, phases),
        }

    monkeypatch.setattr(storage_module, "local_storage_admission", admission)
    with pytest.raises((NativeError, FileNotFoundError)):
        stock.stock_base(build, builder="sha256:" + "d" * 64)
    assert image.read_bytes() == before
    assert (
        build.output / "build-manifest.json"
    ).read_bytes() == b"protected application selection"
    assert not list((build.root / "docker-store").glob("*.tar"))
    assert not (
        build.output / "stock-bases/batocera-v43.1-generic/base-selection.json"
    ).exists()
    assert build.assemblies == (0 if fault in ("quota", "missing-tmp") else 1)


@pytest.mark.parametrize("shared", [True, False])
def test_base_phase_admission_groups_observed_storage_and_preserves_each_floor(
    stock_build: TinyStockBuild,
    monkeypatch: pytest.MonkeyPatch,
    *,
    shared: bool,
) -> None:
    """Aliases share one reserve, while a separate image store keeps its floor."""
    build = stock_build
    counts: list[int] = []

    def admission(
        *,
        command: object,
        state_root: Path,
        phases: dict[str, object],
        environment: object,
        cwd: Path,
    ) -> dict[str, object]:
        del command, environment, cwd
        observed = storage_observation(state_root)
        observations = {
            role: dict(observed)
            for role in ("state", "docker", "image_store", "docker_tmp")
        }
        if not shared:
            observations["image_store"]["device"] = int(str(observed["device"])) + 1
        admitted = admit_storage(observations, phases)
        if "load-save-verification" in admitted:
            phase = admitted["load-save-verification"]
            assert isinstance(phase, dict)
            counts.append(integer(phase["filesystems"]))
            if len(counts) == 1:
                # Existing per-consumer floors are independent serial checks.
                assert {
                    "minimum-state",
                    "minimum-docker",
                    "minimum-image_store",
                    "minimum-docker_tmp",
                } <= phases.keys()
                assert len(admitted) == 5
        return {"observations": observations, "admission": admitted}

    monkeypatch.setattr(storage_module, "local_storage_admission", admission)
    built = stock.stock_base(build, builder="sha256:" + "d" * 64)
    assert built.startswith("sha256:")
    assert counts == [1 if shared else 2, 1 if shared else 2]
