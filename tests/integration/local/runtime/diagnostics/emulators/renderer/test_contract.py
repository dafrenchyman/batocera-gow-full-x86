"""Strict retained joins preserve original actor, sources and failure operands."""

import copy
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.renderer.contract import (
    ProviderError,
    provider_failure,
    record,
    validate_actor_receipt,
    validate_provider_evidence,
)

from .retained_fixtures import actor_receipt_fixture, structured_bracket


@pytest.mark.parametrize(
    "mutation", ["helper", "media", "parent", "start", "namespace"]
)
def test_selected_actor_contract_refuses_helpers_and_replacements(
    mutation: str,
) -> None:
    """Names/version text cannot replace stock media/creator/kernel lifetime."""
    receipt = actor_receipt_fixture()
    validate_actor_receipt(receipt)
    if mutation == "helper":
        receipt["argv"] = ["/usr/bin/duckstation-qt", "-version"]
    elif mutation == "media":
        receipt["media"] = "/userdata/roms/wrong.chd"
    elif mutation == "parent":
        record(receipt["actor"])["parent"] = 11
    elif mutation == "start":
        record(receipt["actor"])["start"] = 99
    else:
        record(receipt["actor"])["pid_namespace"] = [1, 101]
    with pytest.raises(ProviderError):
        validate_actor_receipt(receipt)


def test_incomplete_bracket_cannot_be_hidden_by_a_passing_renderer() -> None:
    """Strict consumer rejects incomplete provider acquisition before pass flags."""
    receipt = actor_receipt_fixture()
    proof = {"schema": 1, "status": "failed", "coverage": "missed", "receipt": receipt}
    report = {"status": "passed", "renderer": {"active": "Vulkan"}}
    with pytest.raises(ProviderError, match="did not complete"):
        validate_provider_evidence(copy.deepcopy(proof), report)


@pytest.mark.parametrize(
    "mutation",
    [
        "map",
        "root",
        "source",
        "gpu",
        "selected-gpu",
        "source-root",
        "bracket",
        "actor",
        "clock",
        "renderer",
        "exit",
    ],
)
def test_retained_join_rejects_missing_changed_source_device_and_lifetime(  # noqa: C901 - independent retained-proof mutations stay explicit.
    tmp_path: Path,
    mutation: str,
) -> None:
    """A valid structured join cannot hide independently changed required facts."""
    proof, report = structured_bracket(tmp_path)
    validate_provider_evidence(proof, report)
    sample = record(proof["after"])
    objects = sample["objects"]
    devices = sample["devices"]
    assert isinstance(objects, list)
    assert isinstance(devices, list)
    obj = record(objects[0])
    if mutation == "map":
        obj["map_files_identity"] = [1, 999]
    elif mutation == "root":
        obj["actor_root_identity"] = [1, 999]
    elif mutation == "source":
        record(obj["source"])["identity"] = [1, 999]
    elif mutation == "gpu":
        record(record(devices[0])["sysfs"])["minor"] = 999
    elif mutation == "selected-gpu":
        proof["selected_device"] = [226, 999]
    elif mutation == "source-root":
        record(obj["source"])["root_identity"] = [1, 999]
    elif mutation == "bracket":
        sample["publication_before"] = None
    elif mutation == "actor":
        sample["actor"] = {**record(sample["actor"]), "start": 201}
    elif mutation == "clock":
        sample["clock"] = {**record(sample["clock"]), "time_namespace": [1, 999]}
    elif mutation == "renderer":
        record(report["renderer"])["active"] = "OpenGL"
    else:
        record(report["transition"])["same_emulator_exited"] = False
    with pytest.raises(ProviderError):
        validate_provider_evidence(proof, report)


def test_provider_version_like_names_are_not_identity_gates(tmp_path: Path) -> None:
    """Loaded image and injected objects stay distinct despite misleading names."""
    proof, report = structured_bracket(tmp_path)
    before, after = record(proof["before"]), record(proof["after"])
    for sample in (before, after):
        objects = sample["objects"]
        assert isinstance(objects, list)
        record(objects[0])["path"] = "/usr/nvidia/libimplementation-any-name.so"
        stock = tmp_path / "stock-570.so"
        if not stock.exists():
            stock.write_bytes(b"separate image object")
        info = stock.stat()
        objects.append(
            {
                "path": "/usr/lib/stock-570.so",
                "maps_identity": [info.st_dev, info.st_ino],
                "map_files_identity": [info.st_dev, info.st_ino],
                "actor_root_identity": [info.st_dev, info.st_ino],
                "mount": {
                    "id": 2,
                    "root": "/",
                    "point": "/",
                    "filesystem": "overlay",
                    "source": "overlay",
                },
                "source": {"kind": "image", "identity": [info.st_dev, info.st_ino]},
            }
        )
    validate_provider_evidence(proof, report)


def test_provider_failure_keeps_nested_original_errno_and_private_operands(
    tmp_path: Path,
) -> None:
    """A translated join refusal retains the actual missing backing operation."""
    missing = tmp_path / "private-mapped-source"
    with pytest.raises(FileNotFoundError) as original:
        missing.stat()
    message = "Provider mapped source acquisition failed"
    with pytest.raises(ProviderError, match=message) as translated:
        raise ProviderError(message) from original.value
    failure = provider_failure("map-files-source-join", translated.value)
    assert failure["operation"] == "map-files-source-join"
    causes = failure["causes"]
    assert isinstance(causes, list)
    assert record(causes[0])["class"] == "FileNotFoundError"
    assert record(causes[0])["errno"] == 2
    assert record(causes[0])["filename"] == str(missing)
