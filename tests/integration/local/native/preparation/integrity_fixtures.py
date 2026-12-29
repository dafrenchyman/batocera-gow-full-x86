"""Integrity fixtures."""

import json
from pathlib import Path

from batocera_gow.common.records import record


def retain_mismatched_preservation(
    build: Path, build_record: dict[str, object]
) -> None:
    """Publish the selected build with a deliberately different preservation ID."""
    preservation = record(build_record["preservation"])
    preservation["build_id"] = "0" * 32
    build_record["preservation"] = preservation
    build.write_text(json.dumps(build_record), encoding="utf-8")


def stage_integrity_runtime(runtime: Path) -> tuple[bytes, Path, Path]:
    """Stage synthetic installed files for selected runtime metadata.

    Args:
        runtime: Owned temporary runtime tree to populate.

    Returns:
        Source bytes and the wrapper/catalog paths whose mutations are tested.
    """
    runtime.mkdir()
    source = b'"""Synthetic package source, not native evidence."""\n'
    (runtime / "support.py").write_bytes(source)
    package = runtime / "batocera_gow/runtime/emulators/media"
    package.mkdir(parents=True)
    for name in ("catalog.py", "selection.py"):
        (package / name).write_bytes(source)
    for name in ("suite-gamepad.json", "suite-es-input.cfg"):
        (runtime / name).write_bytes(b"synthetic test asset")
    wrapper = runtime / "emulator-wrappers/duckstation-qt"
    wrapper.parent.mkdir()
    wrapper.write_bytes(
        b"""\
#!/bin/sh
exec /usr/bin/python3 /opt/gow-full-x86/duckstation_launcher.py "$@"
""",
    )
    catalog = runtime / "es_systems_gow_duckstation.cfg"
    catalog.write_bytes(b"<systemList/>")
    return source, wrapper, catalog
