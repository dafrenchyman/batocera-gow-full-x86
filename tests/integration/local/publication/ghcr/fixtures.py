"""Tiny exact disk inputs and an original-clock attempt factory."""

import gzip
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.ghcr.checkpoint import checkpoint_start
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.inputs import (
    LAYER_MEDIA_TYPE,
    Blob,
    ExactBase,
    PreparedBase,
    admit_base,
)
from batocera_gow.host.publication.ghcr.protocol import UploadPolicy
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt

from .registry_fixture import Registry, SimClock
from .values import BEARER, REFERENCE, digest


@dataclass
class Case:
    """Tiny real disk inputs and an independently controlled registry."""

    registry: Registry
    clock: SimClock
    prepared: PreparedBase

    def start(
        self,
        *,
        ranged_commit: bool = False,
        status_read: bool = True,
        upload_only: str | None = None,
        expected_missing: frozenset[str] | None = None,
        authorize: Callable[[str, float], str] | None = None,
    ) -> ResumeAttempt:
        """Open a new client for the exact attempt, borrowing the original clock."""
        original = checkpoint_start(self.registry.directory, "test-boot")
        clock = RunClock(
            started=100 if original is None else original,
            now=self.clock.read,
            sleep=self.clock.wait,
        )
        return ResumeAttempt(
            directory=self.registry.directory,
            reference=REFERENCE,
            prepared=self.prepared,
            clock=clock,
            boot="test-boot",
            policy=UploadPolicy(
                range_bytes=11,
                ranged_commit=ranged_commit,
                status_read=status_read,
                cancel=True,
                upload_only=upload_only,
                expected_missing=expected_missing,
            ),
            encoder=None,
            wire=self.registry,
            authorize=authorize or (lambda _operation, _timeout: BEARER),
        )


def create_case(tmp_path: Path) -> Case:
    """Prepare an original config and the encoded descriptor for one tiny layer."""
    (tmp_path / ".git").mkdir()
    generation = tmp_path / "output/base"
    layer = generation / "layers/stock-000.tar"
    proof = generation / "verification/proof.json"
    layer.parent.mkdir(parents=True)
    proof.parent.mkdir()
    tar = b"unchanged physical layer bytes"
    layer.write_bytes(tar)
    encoded = gzip.compress(tar, mtime=0)
    config = (
        b'{"rootfs":{"type":"layers","diff_ids":["' + digest(tar).encode() + b'"]}}\n'
    )
    proof.with_name("image-config.json").write_bytes(config)
    descriptor = Blob(
        digest=digest(encoded), size=len(encoded), media_type=LAYER_MEDIA_TYPE
    )
    prepared = admit_base(
        paths=ProjectPaths(tmp_path),
        producer={
            "image_id": digest(config),
            "verification": str(proof.relative_to(tmp_path)),
            "layers": [digest(tar)],
            "physical_layer_limit_bytes": 9_000_000_000,
            "physical_layers": [
                {"path": str(layer.relative_to(tmp_path)), "bytes": len(tar)}
            ],
        },
        exact=ExactBase(
            reference=REFERENCE,
            image=digest(config),
            layers=(descriptor,),
            tar_names=(layer.name,),
        ),
    )
    scratch = generation / "private"
    scratch.mkdir(mode=0o700)
    clock = SimClock()
    return Case(
        registry=Registry(directory=scratch, prepared=prepared, clock=clock),
        clock=clock,
        prepared=prepared,
    )


def fresh() -> None:
    """Borrow an already admitted tiny input; the Publisher exercises real freshness."""
