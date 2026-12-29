"""Construct real bounded TAR records independently of archive admission."""

import io
import json
import tarfile


def image_archive_bytes(layer: bytes) -> bytes:
    """Wrap independently supplied bytes in the maintained legacy save layout."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        info = tarfile.TarInfo("layer/layer.tar")
        info.size = len(layer)
        archive.addfile(info, io.BytesIO(layer))
        config = tarfile.TarInfo("config.json")
        config.size = 2
        archive.addfile(config, io.BytesIO(b"{}"))
        manifest = json.dumps(
            [
                {
                    "Config": "config.json",
                    "RepoTags": [],
                    "Layers": ["layer/layer.tar"],
                }
            ]
        ).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
    return output.getvalue()


def tar_record(name: str, data: bytes, kind: bytes = tarfile.REGTYPE) -> bytes:
    """Produce a complete actual GNU TAR record, including extended long names."""
    member = tarfile.TarInfo(name)
    member.size, member.type = len(data), kind
    return member.tobuf(format=tarfile.GNU_FORMAT) + data + b"\0" * (-len(data) % 512)


def pax_record(key: str, value: str) -> bytes:
    """Frame one real local PAX field independently of the admission parser."""
    payload = (key + "=" + value + "\n").encode()
    length = len(payload) + 2
    while len(str(length)) + 1 + len(payload) != length:
        length = len(str(length)) + 1 + len(payload)
    body = str(length).encode() + b" " + payload
    return tar_record("extended", body, tarfile.XHDTYPE)


def plain_layer(*names: str) -> bytes:
    """Write real zero-length files whose parents TAR extraction must materialize."""
    return b"".join(tar_record(name, b"") for name in names) + b"\0" * 1024


def saved_records(layer: bytes, extra: bytes = b"") -> bytes:
    """Keep a valid immutable manifest before adversarial replacement records."""
    manifest = json.dumps(
        [
            {
                "Config": "config.json",
                "Layers": ["layer/layer.tar"],
                "RepoTags": [],
            }
        ]
    ).encode()
    return (
        tar_record("config.json", b"{}")
        + tar_record("layer/layer.tar", layer)
        + tar_record("manifest.json", manifest)
        + extra
        + b"\0" * 1024
    )
