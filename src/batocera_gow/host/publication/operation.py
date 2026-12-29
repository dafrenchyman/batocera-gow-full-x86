"""Sequence immutable application publication and policy-eligible aliases."""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.admission import (
    application_preflight,
    validate_build,
)
from batocera_gow.host.publication.commands import (
    CommandRunner,
    DeliveryError,
    push_failure,
)
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.publication.policy import (
    PUBLICATION_SCHEMA,
    alias_plan,
    provenance,
    release_policy,
    validate_receipt,
)
from batocera_gow.host.publication.records import (
    read_json,
    receipt_destinations,
    save_receipt,
)
from batocera_gow.host.publication.registry import (
    publish_immutable,
    published_default,
    registry_digest,
)
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record, sequence, text
from batocera_gow.runtime.selection import ImageSelection

if TYPE_CHECKING:
    from batocera_gow.host.publication.application_chunks import ApplicationChunks


class Publisher:
    """Sequence non-atomic registry stages and durable, truthful recovery receipts."""

    def __init__(
        self, paths: ProjectPaths, output: Path, runner: CommandRunner
    ) -> None:
        """Borrow configured paths and runner without taking resource ownership."""
        self.paths: ProjectPaths
        self.output: Path
        self.run: CommandRunner
        self.paths, self.output, self.run = paths, output, runner
        self.chunks: ApplicationChunks | None = None

    def publish(
        self,
        *,
        dry_run: bool = False,
        repository: str = REPOSITORY,
        working_tree: bool = False,
    ) -> dict[str, Json] | None:
        """Publish immutable, eligible aliases, then latest; stop on any failure.

        Dry runs validate only local evidence and policy. They do not establish
        current registry eligibility. Actual attempts replace only selected
        receipts with in-progress/failed stages, without claiming rollback.
        """
        if repository != REPOSITORY:
            message = "only the dedicated project repository is allowed"
            raise DeliveryError(message)
        plan = application_preflight(
            paths=self.paths,
            output=self.output,
            runner=self.run,
            working_tree=working_tree,
        )
        manifest = record(plan["producer"])
        destinations = receipt_destinations(self.paths, self.output)
        if not dry_run:
            for destination in destinations:
                destination.unlink(missing_ok=True)
        selected_policy = release_policy(
            read_json(self.paths.root / "build-assets/publication-policy.json")
        )
        aliases = alias_plan(manifest, selected_policy)
        selection = ImageSelection.from_record(manifest)
        tag = selection.immutable_tag(text(manifest["build_id"]))
        immutable_ref = f"{repository}:{tag}"
        sys.stdout.write("\n".join([immutable_ref, *aliases]) + "\n")
        if dry_run:
            return None
        result: dict[str, Json] = {
            "schema": PUBLICATION_SCHEMA,
            "status": "in-progress",
            **selection.record(),
            "adapter_revision": manifest["adapter_revision"],
            "source_kind": manifest["source_kind"],
            "build_id": manifest["build_id"],
            "input_sha256": manifest["input_sha256"],
            "input_md5": manifest["input_md5"],
            "image_id": manifest["image_id"],
            "immutable_reference": immutable_ref,
            "digest": None,
            "immutable_status": "pending",
            "policy": selected_policy,
            "published_default": None,
            "aliases": [
                {"reference": reference, "status": "pending"} for reference in aliases
            ],
            "latest_disposition": "untouched",
            "failed_stage": None,
        }

        def verify_build() -> None:
            selected = validate_build(
                paths=self.paths,
                output=self.output,
                runner=self.run,
                working_tree=working_tree,
            )
            if selected != manifest:
                message = "selected build changed during publication"
                raise DeliveryError(message)

            if (
                application_preflight(
                    paths=self.paths,
                    output=self.output,
                    runner=self.run,
                    working_tree=working_tree,
                )
                != plan
            ):
                message = "Publication source directions or consumer route changed"
                raise DeliveryError(message)

        return self.publish_registry(receipt=result, verify_build=verify_build)

    def _publish_alias(
        self,
        *,
        result: dict[str, Json],
        destinations: list[Path],
        reference: str,
        index: int,
    ) -> None:
        """Record one attempted alias and verify its digest before advancing."""
        chunks = self.chunks
        if chunks is None:
            self.run(["docker", "tag", text(result["image_id"]), reference])
        stages = sequence(result["aliases"])
        stages[index] = {"reference": reference, "status": "push-unknown"}
        result["aliases"] = stages
        if reference == REPOSITORY + ":latest":
            result["latest_disposition"] = "unknown"
        save_receipt(paths=self.paths, destinations=destinations, receipt=result)
        if chunks is None:
            self.run(["docker", "push", reference])
        else:
            chunks.alias(reference)
        stages[index] = {"reference": reference, "status": "pushed"}
        save_receipt(paths=self.paths, destinations=destinations, receipt=result)
        if (
            registry_digest(text(result["immutable_reference"]), self.run)
            != result["digest"]
            or registry_digest(reference, self.run) != result["digest"]
        ):
            message = "published tags do not resolve to the immutable manifest digest"
            raise DeliveryError(message)
        stages[index] = {
            "reference": reference,
            "status": "verified",
            "digest": result["digest"],
        }
        if reference == REPOSITORY + ":latest":
            result["latest_disposition"] = "updated"
        save_receipt(paths=self.paths, destinations=destinations, receipt=result)

    def _publish_immutable(
        self,
        *,
        result: dict[str, Json],
        destinations: list[Path],
        verify_build: Callable[[], object],
    ) -> None:
        chunks = self.chunks
        if chunks is None:
            publish_immutable(
                paths=self.paths,
                runner=self.run,
                result=result,
                destinations=destinations,
            )
            return
        producer = read_json(self.output / "build-manifest.json")
        if producer.get("image_id") != result["image_id"]:
            message = "Chunked producer no longer matches the selected image"
            raise DeliveryError(message)
        result["immutable_status"] = "push-unknown"
        save_receipt(paths=self.paths, destinations=destinations, receipt=result)

        def fresh() -> None:
            verify_build()

        bound = chunks.publish(
            reference=text(result["immutable_reference"]),
            producer=producer,
            fresh=fresh,
        )
        result.update(
            digest=bound.digest,
            immutable_status="reused" if bound.reused else "published",
        )
        save_receipt(paths=self.paths, destinations=destinations, receipt=result)

    def publish_registry(
        self, *, receipt: dict[str, Json], verify_build: Callable[[], object]
    ) -> dict[str, Json]:
        """Publish a verified-image receipt through the registry process boundary.

        The local CLI admits only supported stock selections before this stage.
        This boundary also permits policy simulations without enabling runtimes.
        Policy must still equal the source-bound project file; callers cannot
        supply an alternate attestation or an unchecked latest decision.
        """
        result = receipt
        provenance(result)
        selected_policy = release_policy(
            read_json(self.paths.root / "build-assets/publication-policy.json")
        )
        if result["policy"] != selected_policy:
            message = "publication policy changed after local verification"
            raise DeliveryError(message)
        aliases = alias_plan(result, selected_policy)
        immutable_ref = (
            f"{REPOSITORY}:batocera-v{result['release']}-"
            f"{result['cpu_variant']}-build-{result['build_id']}"
        )
        if result["immutable_reference"] != immutable_ref:
            message = "immutable publication reference disagrees with verified source"
            raise DeliveryError(message)
        destinations = receipt_destinations(self.paths, self.output)
        result.update(
            schema=PUBLICATION_SCHEMA,
            status="in-progress",
            digest=None,
            immutable_status="pending",
            published_default=None,
            failed_stage=None,
            aliases=[
                {"reference": reference, "status": "pending"} for reference in aliases
            ],
            latest_disposition="untouched",
        )
        stage = "eligibility"
        save_receipt(paths=self.paths, destinations=destinations, receipt=result)
        try:
            result["published_default"] = published_default(selected_policy, self.run)
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
            stage = immutable_ref
            verify_build()
            self._publish_immutable(
                result=result, destinations=destinations, verify_build=verify_build
            )
            stage = "eligibility"
            result["published_default"] = published_default(selected_policy, self.run)
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
            stage = "selected-build"
            verify_build()
            for index, reference in enumerate(aliases):
                stage = reference
                verify_build()
                self._publish_alias(
                    result=result,
                    destinations=destinations,
                    reference=reference,
                    index=index,
                )
            stage = "receipt"
            result["status"] = "success"
            validate_receipt(result)
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
        except (
            DeliveryError,
            OSError,
            ResumeError,
            TypeError,
            ValueError,
            WireError,
        ) as error:
            result.update(status="failed", failed_stage=stage)
            push_evidence = push_failure(error)
            if push_evidence is not None:
                result["failure"] = push_evidence
            recovery = (
                f"{immutable_ref}@{result['digest']}"
                if result["digest"]
                else immutable_ref
            )
            message = (
                f"publication incomplete at {stage}; "
                f"immutable recovery {recovery}; no rollback"
            )
            if push_evidence is not None or isinstance(error, (ResumeError, WireError)):
                message += f"; {error}"
            try:
                save_receipt(
                    paths=self.paths, destinations=destinations, receipt=result
                )
            except OSError as failure:
                message += "; selected recovery receipts could not be saved"
                raise DeliveryError(message) from failure
            raise DeliveryError(message) from error
        return result
