"""Stock-base fixture and behavior contracts."""

import hashlib
import urllib.error

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.common.storage import storage_observation
from batocera_gow.host.build import official
from batocera_gow.host.build.contracts import BuildError
from tests.integration.local.build.stock.fixtures import (
    StockInputServer,
    TinyStockBuild,
)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "unknown-length",
        "overflow",
        "short",
        "quota",
        "inodes",
        "bytes",
        "prior-partial",
    ],
)
def test_base_download_admits_actual_cache_and_enforces_compressed_write_ceiling(
    stock_build: TinyStockBuild,
    stock_input_server: tuple[str, type[StockInputServer]],
    monkeypatch: pytest.MonkeyPatch,
    fault: str | None,
) -> None:
    """HEAD metadata cannot authorize unbounded or unadmitted new cache writes."""
    build = stock_build
    build.input_image = None
    url, response = stock_input_server
    image = build.root / "cache/official.img.gz"
    partial = image.with_suffix(".gz.partial")
    release: dict[str, object] = {
        "image_url": url,
        "compressed_md5": hashlib.md5(
            response.payload, usedforsecurity=False
        ).hexdigest(),
        "compressed_sha256": hashlib.sha256(response.payload).hexdigest(),
    }
    if fault == "unknown-length":
        response.announced = None
    elif fault == "overflow":
        response.announced = 8
    elif fault == "short":
        response.announced = len(response.payload) + 1
    elif fault in ("quota", "inodes", "bytes"):
        observed = storage_observation(image.parent)
        observed[
            {
                "quota": "quota",
                "inodes": "available_inodes",
                "bytes": "available_bytes",
            }[fault]
        ] = "unknown" if fault == "quota" else 0
        monkeypatch.setattr(official, "storage_observation", lambda _path: observed)
    elif fault == "prior-partial":
        partial.write_bytes(b"preserve prior partial")
    if fault is None:
        actual, _digest = official.download(
            build=build, release=release, stock_base=True
        )
        assert actual == image
        assert image.read_bytes() == response.payload
        assert not partial.exists()
        assert response.reads == 1
    else:
        with pytest.raises((BuildError, NativeError, FileExistsError)):
            official.download(build=build, release=release, stock_base=True)
        assert not image.exists()
        assert response.reads == (1 if fault in ("overflow", "short") else 0)
        if fault == "overflow":
            assert partial.stat().st_size <= 8
        elif fault == "short":
            assert partial.read_bytes() == response.payload
        elif fault == "prior-partial":
            assert partial.read_bytes() == b"preserve prior partial"
        else:
            assert not partial.exists()
    assert (
        build.output / "build-manifest.json"
    ).read_bytes() == b"protected application selection"


@pytest.mark.parametrize("phase", ["HEAD", "GET"])
@pytest.mark.parametrize("scheme", ["ftp", "file", "data"])
def test_base_download_rejects_redirects_outside_http_before_payload(
    stock_build: TinyStockBuild,
    stock_input_server: tuple[str, type[StockInputServer]],
    phase: str,
    scheme: str,
) -> None:
    """Both length discovery and payload fetching retain the protocol allowlist."""
    build = stock_build
    build.input_image = None
    url, response = stock_input_server
    protected = build.root / "protected-input"
    protected.write_bytes(b"never fetch this local input")
    redirect = {
        "ftp": "ftp://127.0.0.1:1/forbidden.img.gz",
        "file": protected.as_uri(),
        "data": "data:application/octet-stream;base64,Zm9yYmlkZGVu",
    }[scheme]
    if phase == "HEAD":
        response.head_redirect = redirect
    else:
        response.get_redirect = redirect
    release: dict[str, object] = {"image_url": url}
    partial = build.root / "cache/official.img.gz.partial"
    with pytest.raises(
        (BuildError, urllib.error.HTTPError), match=r"HTTP\(S\)|not allowed"
    ):
        official.download(build=build, release=release, stock_base=True)
    assert not partial.with_suffix("").exists()
    assert (partial.read_bytes() if partial.exists() else b"") == b""
    assert partial.exists() is (phase == "GET")
    assert response.reads == (1 if phase == "GET" else 0)
    assert protected.read_bytes() == b"never fetch this local input"
    assert (
        build.output / "build-manifest.json"
    ).read_bytes() == b"protected application selection"


@pytest.mark.parametrize("phase", ["HEAD", "GET"])
@pytest.mark.parametrize("relative", [True, False])
def test_base_download_follows_http_redirects_through_the_bounded_writer(
    stock_build: TinyStockBuild,
    stock_input_server: tuple[str, type[StockInputServer]],
    phase: str,
    *,
    relative: bool,
) -> None:
    """An allowed relative redirect still produces checksum-verified cache bytes."""
    build = stock_build
    build.input_image = None
    url, response = stock_input_server
    redirect = "/final.img.gz" if relative else url.replace("official", "final")
    if phase == "HEAD":
        response.head_redirect = redirect
    else:
        response.get_redirect = redirect
    release: dict[str, object] = {
        "image_url": url,
        "compressed_md5": hashlib.md5(
            response.payload, usedforsecurity=False
        ).hexdigest(),
        "compressed_sha256": hashlib.sha256(response.payload).hexdigest(),
    }
    actual, _digest = official.download(build=build, release=release, stock_base=True)
    assert actual.read_bytes() == response.payload
    assert response.final_requests == 1


@pytest.mark.parametrize("scheme", ["ftp", "file", "data"])
def test_base_download_rejects_non_http_input_without_creating_partial(
    stock_build: TinyStockBuild,
    scheme: str,
) -> None:
    """The same opener refuses forbidden initial protocols before allocation."""
    build = stock_build
    build.input_image = None
    protected = build.root / "protected-input"
    protected.write_bytes(b"unchanged local input")
    url = {
        "ftp": "ftp://127.0.0.1:1/forbidden.img.gz",
        "file": protected.as_uri(),
        "data": "data:application/octet-stream;base64,Zm9yYmlkZGVu",
    }[scheme]
    with pytest.raises(BuildError, match=r"HTTP\(S\)"):
        official.download(build=build, release={"image_url": url}, stock_base=True)
    assert not list((build.root / "cache").glob("*.partial"))
    assert protected.read_bytes() == b"unchanged local input"
