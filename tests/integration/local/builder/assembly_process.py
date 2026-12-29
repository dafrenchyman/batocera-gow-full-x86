"""Publish tiny complete products as the injected Docker executable."""

import json
import sys
import tarfile
from pathlib import Path


def write_assembly_evidence(output: Path, image: Path, project: Path) -> None:
    """Publish tiny complete archive products at the external builder seam."""
    del project
    manifest: dict[str, object] = {"schema": 2, "closure_bytes": 17}
    for name in ("stock-root.tar", "stock-share.tar"):
        with tarfile.open(output / name, "w") as archive:
            archive.add(image, arcname="fixture-stock")
    for name in ("stock-manifest.json", "share-manifest.json"):
        (output / name).write_text("{}", encoding="utf-8")
    (output / "assembly-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


if __name__ == "__main__":
    # Run this maintained fixture as the injected Docker executable.
    arguments = sys.argv[3:]
    assert arguments[:4] == ["run", "--rm", "--network", "none"]
    work_mount = next(
        arg
        for arg in arguments
        if arg.startswith("type=bind,src=") and arg.endswith(",dst=/work")
    )
    work = Path(work_mount.removeprefix("type=bind,src=").removesuffix(",dst=/work"))
    assert not any(work.iterdir())
    write_assembly_evidence(work, Path(sys.argv[2]), Path(sys.argv[1]))
