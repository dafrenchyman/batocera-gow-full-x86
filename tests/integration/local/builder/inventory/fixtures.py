"""Small real additive TARs and deliberately distinct saved base identities."""

import hashlib
import io
import json
import tarfile
from pathlib import Path


def directory(name: str) -> tarfile.TarInfo:
    """Create independently specified parent metadata with nanosecond precision."""
    member = tarfile.TarInfo(name)
    member.type = tarfile.DIRTYPE
    member.mode = 0o755
    member.uid = 123
    member.gid = 456
    member.mtime = 17
    member.pax_headers = {"mtime": "17.123456789"}
    return member


def regular(name: str) -> tarfile.TarInfo:
    """Create a tiny regular addition."""
    member = tarfile.TarInfo(name)
    member.mode = 0o644
    member.size = 3
    return member


def link(name: str, target: str, *, hard: bool = False) -> tarfile.TarInfo:
    """Create a real TAR link header rather than an extracted filesystem link."""
    member = regular(name)
    member.type = tarfile.LNKTYPE if hard else tarfile.SYMTYPE
    member.size = 0
    member.linkname = target
    return member


def write_tar(path: Path, members: list[tarfile.TarInfo]) -> Path:
    """Write small real archives, retaining hostile header spelling."""
    with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as archive:
        for member in members:
            archive.addfile(member, io.BytesIO(b"new") if member.isfile() else None)
    return path


def project_members() -> list[tarfile.TarInfo]:
    """Supply only the necessary unchanged parents and a project file."""
    return [
        directory("."),
        directory("opt"),
        directory("opt/gow-full-x86"),
        regular("opt/gow-full-x86/runtime.py"),
    ]


def saved_image(
    path: Path, *, layers: list[bytes], config_changes: dict[str, object] | None = None
) -> tuple[str, list[str]]:
    """Build a real save whose base identity deliberately differs from its body."""
    identities = ["sha256:" + hashlib.sha256(layer).hexdigest() for layer in layers]
    identities[0] = "sha256:" + "0" * 64
    startup: dict[str, object] = {
        "User": "0",
        "WorkingDir": "/",
        "Env": [
            "GOW_FULL_X86_EXPERIMENT=1",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        ],
        "Entrypoint": [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ],
        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
    }
    startup.update(config_changes or {})
    config = json.dumps(
        {
            "architecture": "amd64",
            "os": "linux",
            "config": startup,
            "rootfs": {"type": "layers", "diff_ids": identities},
        }
    ).encode()
    manifest = json.dumps(
        [
            {
                "Config": "config.json",
                "Layers": [f"layer-{index}/layer.tar" for index in range(len(layers))],
            }
        ]
    ).encode()
    with tarfile.open(path, "w") as archive:
        for name, content in [
            ("config.json", config),
            ("manifest.json", manifest),
            *(
                (f"layer-{index}/layer.tar", layer)
                for index, layer in enumerate(layers)
            ),
        ]:
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))
    return "sha256:" + hashlib.sha256(config).hexdigest(), identities
