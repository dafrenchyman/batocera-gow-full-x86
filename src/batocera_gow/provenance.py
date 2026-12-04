"""Declare contained, read-only builder inputs without content fingerprints."""

import stat
from pathlib import Path

BUILD_MANIFEST_SCHEMA = 2
PRESERVATION_SCHEMA = 2

INPUT_ROOTS = ("src", "build-assets", "tests/assets")
INPUT_FILES = (
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    ".dockerignore",
    "LICENSE",
)


def _validate_input_tree(source: Path) -> None:
    """Refuse symlinks and special files without reading maintained file bytes."""
    for child in source.rglob("*"):
        relative = child.relative_to(source)
        if "__pycache__" in relative.parts or child.suffix == ".pyc":
            continue
        mode = child.lstat().st_mode
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            message = "Build inputs must be regular files or directories"
            raise ValueError(message)


def _validate_input(source: Path, root: Path, *, directory: bool) -> None:
    """Check one declared mount's ancestors, type and representable pathname."""
    for part in (source, *source.parents):
        if part == root:
            break
        if part.is_symlink():
            message = "Build input paths must not traverse symlinks"
            raise ValueError(message)
    info = source.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or not source.resolve().is_relative_to(root):
        message = "Build input has an invalid type or escapes the project"
        raise ValueError(message)
    if directory:
        _validate_input_tree(source)
    if "," in str(source):
        message = "Build-input paths cannot contain Docker mount separators"
        raise ValueError(message)


def project_mounts(root: Path) -> list[str]:
    """Expose only real declared inputs within the independent project root.

    Missing inputs, symlinks and special files refuse mounting. Docker's comma
    separated mount interface cannot represent source paths containing commas.
    """
    root = root.resolve()
    arguments: list[str] = []
    for name in (*INPUT_ROOTS, *INPUT_FILES):
        source = root / name
        _validate_input(source, root, directory=name in INPUT_ROOTS)
        arguments.extend(
            ["--mount", f"type=bind,src={source},dst=/project/{name},readonly"]
        )
    return arguments
