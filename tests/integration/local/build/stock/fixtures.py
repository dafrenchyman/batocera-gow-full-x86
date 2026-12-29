"""Stock-base fixture and behavior contracts."""

import http.server
import json
import shutil
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths


class TinyStockBuild(Build):
    """Replace only official disk extraction at its expensive external boundary."""

    def __init__(
        self,
        *,
        archives: Path,
        paths: ProjectPaths,
        docker: list[str],
        environment: Mapping[str, str],
        input_image: Path,
    ) -> None:
        """Own fixture inputs and count actual assembly attempts per build."""
        super().__init__(
            paths=paths,
            docker=docker,
            environment=environment,
            working_tree=True,
            input_image=input_image,
        )
        self.archives: Path = archives
        self.assemblies: int = 0

    def assemble(self, image: Path, builder: str, closure_bytes: int) -> Path:
        """Supply actual metadata-rich archives for normal load/save verification."""
        del image, builder, closure_bytes
        self.assemblies += 1
        directory = self.output / "assembly-fixture"
        directory.mkdir()
        for name in (
            "stock-root.tar",
            "stock-share.tar",
            "stock-manifest.json",
            "share-manifest.json",
        ):
            shutil.copyfile(self.archives / name, directory / name)
        stock = json.loads(
            (directory / "stock-manifest.json").read_text(encoding="utf-8")
        )
        (directory / "assembly-manifest.json").write_text(
            json.dumps({"stock_paths": len(stock["entries"])}),
            encoding="utf-8",
        )
        return directory


class StockInputServer(http.server.BaseHTTPRequestHandler):
    """Serve tiny declared and deliberately misdeclared official-input responses."""

    payload: bytes = b"tiny complete official input"
    announced: int | None = len(payload)
    reads: int = 0
    final_requests: int = 0
    head_redirect: str | None = None
    get_redirect: str | None = None

    def do_HEAD(self) -> None:
        """Declare a finite bound without providing the input payload."""
        if self._redirect(self.head_redirect):
            return
        self.send_response(200)
        if self.announced is not None:
            self.send_header("Content-Length", str(self.announced))
        self.end_headers()

    def do_GET(self) -> None:
        """Exercise the consuming byte ceiling independently from HEAD metadata."""
        type(self).reads += 1
        if self._redirect(self.get_redirect):
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def _redirect(self, destination: str | None) -> bool:
        if self.path == "/final.img.gz":
            type(self).final_requests += 1
            return False
        if destination is None:
            return False
        self.send_response(302)
        self.send_header("Location", destination)
        self.end_headers()
        return True

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - Match the stdlib override signature.
        """Keep synthetic server diagnostics out of the test output."""
        del format, args
