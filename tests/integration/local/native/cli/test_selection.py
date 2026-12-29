"""Public native command selection and pre-effect refusal contracts."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.integration_cases import (
    admit_manifest_case,
    get_case,
    manifest_record,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection

V44 = ImageSelection("44", "v3", "stock-labwc")
V43 = ImageSelection("43.1", "generic", "xwayland-openbox")


def test_cli_group_union_and_unsupported_refusal_are_read_only(tmp_path: Path) -> None:
    """Actual installed host invocation lists all defined variants without settings."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native.cli",
            "list",
            "duckstation",
            "mrboom",
            "duckstation/opengl",
            "--image-profile",
            "batocera-v44-v3",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    identifiers = [case["id"] for case in report["cases"]]
    assert len(identifiers) == len(set(identifiers))
    assert "duckstation/opengl/refusal/wrong-window" in identifiers
    assert "duckstation/vulkan" in identifiers
    assert "mrboom/wayland@720p120" in identifiers
    assert "mrboom/x11/refusal/launcher-error" in identifiers
    refused = subprocess.run(
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native.cli",
            "run",
            "duckstation/opengl/refusal/launcher-error",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert refused.returncode == 2
    assert b"Unknown integration selector" in refused.stderr
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("invocation", "value", "error"),
    [
        *(
            (["cleanup", "--from-run", "origin"], value, "finite seconds")
            for value in ("0", "-1", "120.001", "inf", "nan")
        ),
        (["run", "all"], "1", "only for SSH cleanup --from-run"),
        (["collect", "--from-run", "origin"], "1", "only for SSH cleanup --from-run"),
        (
            ["cleanup", "--target", "local", "--from-run", "origin"],
            "1",
            "only for SSH cleanup --from-run",
        ),
        (["cleanup"], "1", "require exactly one --from-run"),
    ],
)
def test_cli_rejects_invalid_recovery_timeout_before_settings(
    tmp_path: Path,
    invocation: list[str],
    value: str,
    error: str,
) -> None:
    """An invalid override cannot use settings, create evidence or start a target."""
    refused = subprocess.run(  # noqa: S603 - fixed checked CLI and isolated paths.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native.cli",
            *invocation,
            f"--recovery-timeout-seconds={value}",
            "--env-file",
            "must-not-be-read",
            "--output",
            "must-not-be-created",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert refused.returncode == 2
    assert error.encode() in refused.stderr
    assert not list(tmp_path.iterdir())


def test_cli_inapplicable_release_refuses_before_preparation(tmp_path: Path) -> None:
    """A known case on the wrong release is distinct from a bad invocation."""
    refused = subprocess.run(  # noqa: S603 - fixed command and owned output path.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.native.cli",
            "run",
            "mrboom/wayland",
            "--image-profile",
            "batocera-v43.1-generic",
            "--output",
            str(tmp_path / "evidence"),
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert refused.returncode == 2
    assert b"No applicable integration cases for the selected image" in refused.stderr
    assert not list(tmp_path.iterdir())


def test_exact_leaf_excludes_refusals_and_legacy_wayland_is_inapplicable() -> None:
    """Leaf identity, group membership and selected-release support stay distinct."""
    assert [case.id for case in resolve_selectors(("mrboom/x11",))] == ["mrboom/x11"]
    rows = resolve_selectors(("mrboom", "mrboom/x11", "all"))
    assert len({case.id for case in rows}) == len(rows)
    (transport,) = resolve_selectors(("transport",))
    assert transport in rows
    assert transport == get_case("transport/lifecycle")
    assert transport.adapter == "session"
    assert any(case.adapter == "device-free-system" for case in rows)
    assert not get_case("mrboom/wayland").applicable(V43)
    assert get_case("frontend/full@720p120").applicable(V43)


def test_selected_case_contract_admission_is_not_a_global_default_pin() -> None:
    """A selected version change refuses; an unrelated case revision does not."""
    definition = replace(get_case("nes/fceumm"), contract_version=7)
    captured = manifest_record(V44)
    cases = [
        definition.record(V44) if record(case)["id"] == definition.id else record(case)
        for case in sequence(captured["cases"])
    ]
    captured["cases"] = cases
    admit_manifest_case(captured, definition, V44)
    with pytest.raises(ValueError, match="case contract differs"):
        admit_manifest_case(captured, replace(definition, contract_version=8), V44)
    captured["cases"] = [
        {**case, "contract_version": 99} if case["id"] == "duckstation/opengl" else case
        for case in cases
    ]
    admit_manifest_case(captured, definition, V44)
