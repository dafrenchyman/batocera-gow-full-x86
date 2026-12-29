"""Actor namespace, real mapped backing and render-device observations."""

import mmap
import os
import select
import shutil
import time
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.renderer.contract import (
    ProviderError,
    record,
    rows,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.devices import (
    provider_prerequisites,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.namespace import (
    SourceView,
    namespace_path,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.observation import (
    collect_bracket,
    mapped_objects,
)

from .process_fixtures import child_files


def test_namespace_aliases_stay_inside_actor_root(tmp_path: Path) -> None:
    """Absolute/relative/parent aliases never resolve through the host namespace."""
    root = tmp_path / "actor"
    (root / "usr/nvidia").mkdir(parents=True)
    (root / "usr/lib").mkdir()
    backing = root / "usr/nvidia/implementation.so"
    backing.write_bytes(b"private object metadata fixture")
    (root / "usr/lib/relative.so").symlink_to("../nvidia/implementation.so")
    (root / "usr/lib/absolute.so").symlink_to("/usr/nvidia/implementation.so")
    (root / "usr/lib/broken.so").symlink_to("/unavailable/optional-alias.so")
    assert namespace_path(root, "/usr/lib/relative.so") == backing
    assert namespace_path(root, "/usr/lib/absolute.so") == backing
    with pytest.raises(FileNotFoundError):
        namespace_path(root, "/usr/lib/broken.so").stat()


def test_real_mapped_backing_join_and_replaced_path_refusal(
    tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    """A genuine mapped ELF joins its inode; a misleading replacement cannot."""
    candidates = [
        Path(line.split(maxsplit=5)[5])
        for line in Path("/proc/self/maps").read_text(encoding="utf-8").splitlines()
        if len(line.split(maxsplit=5)) == 6 and "/libm.so" in line
    ]
    assert candidates
    injected = tmp_path / "injected"
    injected.mkdir()
    implementation = injected / "libnvidia-misleading-version.so"
    shutil.copyfile(candidates[0], implementation)
    with child_files([implementation], mapped=True) as (_child, pin):
        source = SourceView(source=injected, destination=str(injected))
        acquisition_error: PermissionError | None = None
        observed: list[dict[str, object]] = []
        try:
            observed = mapped_objects(
                pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=(source,)
            )
        except PermissionError as error:
            # No extra observer privilege is authorized. This genuinely checks
            # acquisition refusal on kernels that restrict followed map_files.
            acquisition_error = error
        if acquisition_error is not None:
            assert acquisition_error.errno in (1, 13)
            request.node.user_properties.append(
                ("mapped_backing_acquisition", "unavailable")
            )
            return
        request.node.user_properties.append(("mapped_backing_acquisition", "complete"))
        selected = [obj for obj in observed if obj["path"] == str(implementation)]
        assert len(selected) == 1
        obj = selected[0]
        info = implementation.stat()
        assert obj["maps_identity"] == [info.st_dev, info.st_ino]
        assert obj["map_files_identity"] == obj["actor_root_identity"]
        assert record(obj["source"])["kind"] == "injected"
        replacement = injected / "replacement"
        replacement.write_bytes(b"not the mapped implementation")
        replacement.replace(implementation)
        with pytest.raises((ProviderError, FileNotFoundError)):
            mapped_objects(
                pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=(source,)
            )


def test_mapped_objects_distinguishes_unmapped_from_unreadable_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a missing range allows a new sample; a failed lookup alone does not."""
    path = tmp_path / "libGL-owned.so"
    path.write_bytes(bytes(mmap.PAGESIZE))
    with child_files([path], mapped=True) as (child, pin):
        proc = Path(f"/proc/{pin.pid}")
        maps = proc / "maps"
        line = next(
            line
            for line in maps.read_text(encoding="utf-8").splitlines()
            if line.endswith(f" {path}")
        )
        backing = proc / "map_files" / line.split()[0]
        backing.lstat()
        stdin, stdout = child.stdin, child.stdout
        assert stdin is not None
        assert stdout is not None
        original = Path.stat
        withdraw = False

        def missing(item: Path, *, follow_symlinks: bool = True) -> os.stat_result:
            if item == backing:
                if withdraw:
                    stdin.write(b"unmap\n")
                    stdin.flush()
                    assert select.select([stdout], [], [], 1)[0]
                    assert stdout.readline() == b"unmapped\n"
                else:
                    raise FileNotFoundError(2, "map_files inaccessible", str(item))
            return original(item, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(Path, "stat", missing)
        with pytest.raises(FileNotFoundError, match="map_files inaccessible"):
            mapped_objects(pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=())

        class MappedCollector:
            """Observe this child mapping without requiring a stock actor receipt."""

            def __init__(self) -> None:
                self.receipt: dict[str, object] = {}
                self.aliases: list[dict[str, object]] = []

            def sample(self) -> dict[str, object]:
                """Acquire the actual owned process's current mappings."""
                return {
                    "objects": mapped_objects(
                        pid=pin.pid, pidfd=pin.fd, start=pin.start, sources=()
                    ),
                    "devices": [],
                }

        withdraw = True
        proof = collect_bracket(
            collector=MappedCollector(),
            boundary=tmp_path / "unpublished",
            deadline=time.monotonic() + 0.2,
        )
        withdrawal = record(proof["last_withdrawn_range"])
        assert withdrawal["operation"] == "acquire-provider-sample"
        (cause,) = rows(withdrawal["causes"])
        assert record(cause)["class"] == "FileNotFoundError"
        assert pin.valid()


def test_host_node_without_actor_render_device_is_not_gpu_proof(tmp_path: Path) -> None:
    """A genuine character device does not become DRM merely by being open."""
    with Path("/dev/null").open("rb") as stream:
        assert os.fstat(stream.fileno()).st_rdev == Path("/dev/null").stat().st_rdev
        with pytest.raises(ProviderError, match="DRM"):
            provider_prerequisites(
                render_node=Path("/dev/null"),
                sources=(SourceView(source=tmp_path, destination=str(tmp_path)),),
            )
