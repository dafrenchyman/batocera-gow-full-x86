"""Exact missing-descriptor admission and the original byte budget."""

from batocera_gow.host.publication.ghcr.checkpoint import Checkpoint
from batocera_gow.host.publication.ghcr.inputs import Blob
from batocera_gow.host.publication.ghcr.protocol import ResumeError, UploadPolicy
from batocera_gow.host.publication.ghcr.registry import RegistryReader
from batocera_gow.host.remote_payload.json_data import sequence

ABSENCE_CHANGED = "The exact blob or manifest is no longer absent; no upload allowed"


class MissingDescriptors:
    """Read original absence and bind its admitted body budget to one checkpoint."""

    def __init__(
        self,
        *,
        checkpoint: Checkpoint,
        registry: RegistryReader,
        policy: UploadPolicy,
        tag: str,
    ) -> None:
        """Borrow immutable selection and the single authoritative progress record."""
        self.checkpoint = checkpoint
        self.registry = registry
        self.policy = policy
        self.tag = tag

    def missing(self) -> list[Blob]:
        """Require original absent descriptors and retain the first exact budget."""
        absent = [
            blob
            for blob in self.checkpoint.blobs.values()
            if not self.registry.head(blob)
        ]
        if self.policy.upload_only is not None and any(
            blob.digest != self.policy.upload_only for blob in absent
        ):
            message = (
                "Previously committed stock descriptor is missing; no upload allowed"
            )
            raise ResumeError(message)
        prior = self.checkpoint.data["missing"]
        if prior is None:
            if (
                self.policy.expected_missing is not None
                and self.policy.expected_missing != {blob.digest for blob in absent}
            ):
                message = "Fresh missing descriptors differ from the timing proof"
                raise ResumeError(message)
            self.checkpoint.data["missing"] = [blob.digest for blob in absent]
            self.checkpoint.data["budget"] = sum(blob.size for blob in absent) + len(
                self.checkpoint.prepared.manifest
            )
            self.checkpoint.save()
        elif any(
            blob.digest not in sequence(prior)
            or blob.digest in sequence(self.checkpoint.data["verified_commits"])
            for blob in absent
        ):
            message = "A previously reused or verified GHCR blob no longer matches"
            raise ResumeError(message)
        return absent

    def recheck(self, absent: list[Blob]) -> None:
        """Refuse a fresh write after any projected absence or binding changed."""
        if self.policy.expected_missing is not None and (
            self.registry.manifest(self.tag)
            or self.registry.manifest(self.checkpoint.prepared.digest)
            or self.missing() != absent
        ):
            raise ResumeError(ABSENCE_CHANGED)
