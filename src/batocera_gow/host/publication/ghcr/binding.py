"""Exact immutable manifest write and independently observed digest binding."""

from collections.abc import Callable
from http import HTTPStatus

from batocera_gow.host.publication.ghcr.checkpoint import Checkpoint
from batocera_gow.host.publication.ghcr.inputs import MANIFEST_MEDIA_TYPE
from batocera_gow.host.publication.ghcr.protocol import Binding, ResumeError
from batocera_gow.host.publication.ghcr.registry import RegistryReader
from batocera_gow.host.publication.ghcr.responses import WireError

_SCHEMA2 = MANIFEST_MEDIA_TYPE


def bind_manifest(
    *,
    checkpoint: Checkpoint,
    registry: RegistryReader,
    tag: str,
    fresh: Callable[[], None],
) -> Binding:
    """Commit at most once and require both exact tag and digest readback."""
    reference, digest = tag, checkpoint.prepared.digest
    if not all(registry.head(blob) for blob in checkpoint.blobs.values()):
        message = "Not all exact descriptors are committed before manifest binding"
        raise ResumeError(message)
    fresh()
    existing = registry.manifest(reference)
    if not existing and checkpoint.data["binding"] is not None:
        message = "The previously bound immutable tag disappeared"
        raise ResumeError(message)
    original: ResumeError | WireError | None = None
    if not existing and checkpoint.data["manifest_pending"] is not True:
        registry.clock.request_timeout()
        checkpoint.charge(len(checkpoint.prepared.manifest))
        checkpoint.data["manifest_pending"] = True
        checkpoint.save()
        try:
            response = registry.request(
                method="PUT",
                target=registry.repository_path + "/manifests/" + reference,
                operation="manifest-put",
                headers={"Content-Type": _SCHEMA2},
                body=checkpoint.prepared.manifest,
            )
            if response.status != HTTPStatus.CREATED:
                message = f"Unconfirmed manifest PUT (HTTP {response.status})"
                original = ResumeError(message)
        except WireError as error:
            original = error
    try:
        if (
            registry.settled
            and registry.manifest(reference)
            and registry.manifest(digest)
        ):
            reused = checkpoint.data["manifest_pending"] is not True
            checkpoint.data["binding"] = {"digest": digest, "reused": reused}
            checkpoint.save()
            return Binding(digest, reused)
    except (ResumeError, WireError):
        if original is None:
            raise
    if original is not None:
        registry.operation = "manifest-put"
        raise original from None
    message = "Exact tag and digest readback is absent; the write will not be replayed"
    raise ResumeError(message)
