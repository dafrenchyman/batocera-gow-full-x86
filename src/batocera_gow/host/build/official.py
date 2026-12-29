"""Official compressed input selection and bounded download admission."""

import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.storage import admit_storage, storage_observation
from batocera_gow.runtime.selection import ImageSelection

if TYPE_CHECKING:
    import http.client
from batocera_gow.host.build.contracts import (
    BuildContext,
    BuildError,
    build_record,
    build_text,
)

if TYPE_CHECKING:
    import http.client


class _StockInputProtocols(urllib.request.BaseHandler):
    """Restrict every opener dispatch, including redirects, to HTTP(S)."""

    def default_open(self, request: urllib.request.Request) -> None:
        """Refuse before urllib can dispatch to FTP, files or other handlers."""
        if request.type not in ("http", "https"):
            message = "Stock input requires an HTTP(S) official download URL"
            raise BuildError(message)


def download(
    build: BuildContext, release: dict[str, object], *, stock_base: bool = False
) -> tuple[Path, str]:
    """Reuse verified input or finish its owned partial download."""
    url = build_text(release.get("image_url"))
    name = url.rsplit("/", 1)[-1]
    path = build.paths.assert_local(build.input_image or ("cache/" + name))
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    checked = path if path.exists() else partial
    if build.input_image is not None and not path.is_file():
        message = "Explicit compressed input is missing"
        raise BuildError(message)
    if not path.exists():
        if stock_base:
            download_stock_input(build=build, url=url, partial=partial)
        else:
            build.run(
                [
                    "curl",
                    "--fail",
                    "--location",
                    "--retry",
                    "3",
                    "--continue-at",
                    "-",
                    "--output",
                    partial,
                    url,
                ]
            )
    # The publisher supplies MD5 as corruption detection, not authentication.
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    with checked.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            md5.update(block)
            sha256.update(block)
    if md5.hexdigest() != release.get("compressed_md5") or (
        release.get("compressed_sha256") is not None
        and sha256.hexdigest() != release["compressed_sha256"]
    ):
        message = "Official compressed input checksum mismatch"
        raise BuildError(message)
    if checked != path:
        checked.replace(path)
    return path, sha256.hexdigest()


def download_stock_input(build: BuildContext, *, url: str, partial: Path) -> None:
    """Admit and enforce finite new cache bytes; never truncate a prior partial."""
    # default_open runs before protocol handlers on initial and redirected
    # requests. urllib's stock redirect policy also allows FTP.
    opener = urllib.request.build_opener(_StockInputProtocols())
    request = urllib.request.Request(url, method="HEAD")  # noqa: S310 - The opener checks every protocol dispatch.
    response: http.client.HTTPResponse
    try:
        with opener.open(request, timeout=15) as response:
            raw_length = response.headers.get("Content-Length", "")
    except urllib.error.HTTPError as error:
        # HTTPError also owns the rejected response stream.
        error.close()
        raise
    if not raw_length.isdecimal() or int(raw_length) <= 0:
        message = (
            "Stock input download length is unknown; use --input-image "
            "with an existing verified input"
        )
        raise BuildError(message)
    limit = int(raw_length)
    observations = {
        "cache": storage_observation(partial.parent),
        "project": storage_observation(build.output),
    }
    phases = {
        "download": {
            "cache": {"bytes": limit, "inodes": 1},
            "project": {"bytes": 65536, "inodes": 1},
        }
    }
    admitted = admit_storage(observations, phases)
    build.save(
        "stock-input-storage-admission.json",
        {
            "observations": observations,
            "phases": phases,
            "admission": admitted,
        },
    )
    # Exclusive creation retains every prior partial for explicit recovery.
    # HTTP length is an admission input, not the write ceiling itself.
    try:
        with (
            partial.open("xb") as destination,
            opener.open(url, timeout=15) as response,
        ):
            written = 0
            while chunk := response.read(min(1024**2, limit - written + 1)):
                if len(chunk) > limit - written:
                    message = "Stock input exceeded its admitted compressed-byte bound"
                    raise BuildError(message)
                destination.write(chunk)
                written += len(chunk)
            if written != limit:
                message = "Stock input ended before its admitted compressed-byte bound"
                raise BuildError(message)
    except urllib.error.HTTPError as error:
        error.close()
        raise


def release_input(build: BuildContext) -> dict[str, object]:
    """Resolve selected input without inventing an upstream binary revision."""
    release_path = build.assets / (
        "release.json"
        if build.selection.profile == "batocera-v43.1-generic"
        else "release-v44-v3.json"
    )
    raw: object = json.loads(release_path.read_text(encoding="utf-8"))
    release = build_record(raw)
    if ImageSelection.from_record(release) != build.selection:
        message = "Official input and selected profile disagree"
        raise BuildError(message)
    return release
