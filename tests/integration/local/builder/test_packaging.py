"""Preserve complete stock while admitting only isolated immutable additions."""

import json
import subprocess
import tarfile
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.builder.additions import archives as additive_archives
from batocera_gow.builder.additions import compiler
from batocera_gow.builder.inventory import records, snapshot
from batocera_gow.builder.stock import process
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.builder.archive_fixtures import PackageCase, write_members


def test_legacy_packaging_never_requires_native_compiler_or_source(
    tmp_path: Path,
) -> None:
    """The43.1 branch returns before any compiler or native source requirement."""
    (tmp_path / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v43.1-generic").record()),
        encoding="utf-8",
    )
    compiler.compile_parent_pointer(tmp_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["image-selection.json"]
    (tmp_path / "native-parent-input").mkdir()
    with pytest.raises(ValueError, match="Legacy runtime"):
        compiler.compile_parent_pointer(tmp_path)


@pytest.mark.parametrize(
    "missing",
    [
        "parent-pointer.c",
        "build.sh",
        "NOTICE",
        "BUILDING",
        "COPYING.LGPL-2.1",
        "COPYING.GPL-2.0",
        "COPYING.wlroots",
    ],
)
def test_native_packaging_refuses_incomplete_source_and_legal_inputs(
    tmp_path: Path,
    missing: str,
) -> None:
    """No compiled-only or missing-license artifact can reach packaging success."""
    (tmp_path / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v44-v3").record()),
        encoding="utf-8",
    )
    library = tmp_path / "native-parent-input"
    library.mkdir()
    for name in (
        "parent-pointer.c",
        "build.sh",
        "NOTICE",
        "BUILDING",
        "COPYING.LGPL-2.1",
        "COPYING.GPL-2.0",
        "COPYING.wlroots",
    ):
        if name != missing:
            (library / name).write_text("fixture " + name, encoding="utf-8")
    with pytest.raises(ValueError, match="missing: " + missing):
        compiler.compile_parent_pointer(tmp_path)
    assert not (library / "parent-pointer.so").exists()


def test_package_preserves_stock_and_embeds_only_isolated_additions(
    package_case: PackageCase,
) -> None:
    """Ordered real archives retain stock and add normalized runtime content."""
    case = package_case
    before = snapshot.Inventory(case.source).capture()
    result = case.package()
    restored = case.project / "restored"
    restored.mkdir()
    case.restore(restored)
    captured = snapshot.Inventory(restored).capture()
    for name, entry in before["entries"].items():
        assert captured["entries"][name] == entry
    assert (restored / "nix/store/fixture/bin/tool").read_bytes() == b"isolated closure"
    assert (
        restored / "opt/gow-full-x86/launcher"
    ).read_bytes() == b"runtime entrypoint\n"
    assert (restored / "opt/gow-full-x86/launcher").stat().st_mode & 0o777 == 0o755
    assert (restored / "opt/gow-full-x86/launcher-link").readlink() == Path("launcher")
    assert (
        restored / "opt/gow-full-x86/stock-share.tar"
    ).read_bytes() == case.seed.read_bytes()
    assert snapshot.Inventory(case.source).capture() == before
    assert sorted(path.name for path in case.output.iterdir()) == [
        "compiled.tar",
        "dependency.tar",
        "package-manifest.json",
        "project.tar",
    ]
    assert records.read_object(case.output / "package-manifest.json") == result


def test_public_runtime_permissions_survive_restrictive_staging(
    package_case: PackageCase,
) -> None:
    """Real rsync makes public code/resources readable without granting writes."""
    case = package_case
    case.runtime.chmod(0o700)
    (case.runtime / "launcher").chmod(0o700)
    package = case.runtime / "batocera_gow"
    package.mkdir(mode=0o700)
    module = package / "__init__.py"
    module.write_bytes(b'"""Packaged application module."""\n')
    module.chmod(0o600)
    config = case.runtime / "image-selection.json"
    config.chmod(0o600)
    case.package()
    restored = case.project / "restored"
    restored.mkdir()
    case.restore(restored)
    installed = restored / "opt/gow-full-x86"
    assert installed.stat().st_mode & 0o777 == 0o755
    assert (installed / "batocera_gow").stat().st_mode & 0o777 == 0o755
    assert (installed / "batocera_gow/__init__.py").stat().st_mode & 0o777 == 0o644
    assert (installed / "image-selection.json").stat().st_mode & 0o777 == 0o644
    assert (installed / "launcher").stat().st_mode & 0o777 == 0o755


@pytest.mark.parametrize(
    "name", ["usr", "opt/gow-full-x86/injected", "./nix//store/tool"]
)
def test_package_refuses_closure_outside_exact_store_namespace(
    package_case: PackageCase,
    name: str,
) -> None:
    """A closure cannot overwrite stock metadata or smuggle a runtime addition."""
    case = package_case
    write_members(case.bridge, [(name, b"untrusted closure")])
    with pytest.raises(ValueError, match="closure path outside /nix/store"):
        case.package()
    assert not (case.output / "package-manifest.json").exists()
    assert not (case.output / "final-root.tar").exists()
    assert (case.source / "usr/lib/core.so").read_bytes() == b"stock core\x00\xff"
    assert not (case.output / "root/opt/gow-full-x86").exists()


def test_package_refuses_missing_retained_parent_metadata(
    package_case: PackageCase,
) -> None:
    """No synthetic parent metadata can replace a missing retained base header."""
    case = package_case
    write_members(case.project / "base-share.tar", [("seed", b"not parents")])
    with pytest.raises(ValueError, match="required stock parent metadata"):
        case.package()
    assert not (case.output / "package-manifest.json").exists()


def test_package_refuses_nonfresh_output_without_touching_operator_content(
    package_case: PackageCase,
) -> None:
    """Freshness refusal happens before any extraction or deletion."""
    sentinel = package_case.output / "operator-save"
    sentinel.write_bytes(b"retain")
    with pytest.raises(ValueError, match="packaging output must be fresh"):
        package_case.package()
    assert list(package_case.output.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b"retain"


def test_later_runtime_edit_does_not_rewrite_packaged_payload(
    package_case: PackageCase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A post-archive worktree edit does not change the already packaged image."""
    original = process.run

    def mutate_after_tar(
        command: Sequence[str | Path],
        *,
        stdin_text: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        result = original(command, stdin_text=stdin_text, env=env)
        if package_case.output / "project.payload.tar" in command:
            (package_case.runtime / "launcher").write_bytes(b"changed during packaging")
        return result

    monkeypatch.setattr(additive_archives, "run", mutate_after_tar)
    result = package_case.package()
    assert result["project_layer"] == "project.tar"
    with tarfile.open(package_case.output / "project.tar") as archive:
        launcher = archive.extractfile("opt/gow-full-x86/launcher")
        assert launcher is not None
        with launcher:
            assert launcher.read() == b"runtime entrypoint\n"
    assert (
        package_case.runtime / "launcher"
    ).read_bytes() == b"changed during packaging"
