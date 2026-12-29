"""Publish one selected stock base and independently verify public recovery."""

from collections.abc import Callable
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.commands import (
    CommandRunner,
    DeliveryError,
    push_failure,
)
from batocera_gow.host.publication.ghcr.inputs import STOCK_44
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt
from batocera_gow.host.publication.policy import (
    STOCK_BASE_PUBLICATION_SCHEMA,
    STOCK_BASE_REPOSITORY,
    validate_base_manifest,
    validate_base_receipt,
)
from batocera_gow.host.publication.records import atomic_json, save_receipt
from batocera_gow.host.publication.registry import (
    publish_immutable,
    require_registry_digest,
)
from batocera_gow.host.publication.source import base_preflight
from batocera_gow.host.publication.stock.grant import admit_resumable
from batocera_gow.host.publication.stock.records import (
    RESUMABLE_RECEIPT,
    resumable_receipt_name,
    retained_binding,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.runtime.selection import ImageSelection


class StockPublisher:
    """Own one stock publication's ordered stages and truthful failure receipts."""

    def __init__(
        self, paths: ProjectPaths, output: Path, runner: CommandRunner
    ) -> None:
        """Borrow configured paths and runner without taking resource ownership."""
        self.paths: ProjectPaths
        self.output: Path
        self.run: CommandRunner
        self.paths, self.output, self.run = paths, output, runner

    def publish_stock_base(
        self,
        *,
        selected: Path,
        dry_run: bool = False,
        working_tree: bool = False,
        anonymous_runner: CommandRunner | None = None,
        resumable: ResumeAttempt | None = None,
    ) -> dict[str, Json]:
        """Publish only an immutable base, then optionally verify public reuse.

        GitHub exposes no documented visibility setter. The first upload may
        remain private pending the operator's package-settings action. Success
        requires a fresh public metadata observation and isolated anonymous pull.
        """
        plan = base_preflight(
            paths=self.paths, selected=selected, working_tree=working_tree
        )
        if dry_run:
            return plan
        base = record(plan["producer"])
        selection = ImageSelection.from_record(record(base["selection"]))
        immutable = (
            STOCK_BASE_REPOSITORY
            + ":"
            + selection.immutable_tag(text(base["build_id"]))
        )
        generation = self.paths.assert_local(text(base["verification"])).parent.parent
        prior_digest, receipt = (
            retained_binding(self.paths, generation, immutable)
            if anonymous_runner is not None
            else None
        ) or (
            None,
            resumable_receipt_name(resumable.directory)
            if resumable is not None
            else RESUMABLE_RECEIPT,
        )
        if (
            prior_digest is not None
            and prior_digest
            != admit_resumable(
                paths=self.paths,
                plan=plan,
                v44=immutable == STOCK_44.reference,
            ).digest
        ):
            message = (
                "Retained resumable binding does not match the exact expected manifest"
            )
            raise DeliveryError(message)
        resumable_receipt = resumable is not None or prior_digest is not None
        canonical = generation / "base-publication-manifest.json"
        destinations = [generation / receipt if resumable_receipt else canonical]
        result: dict[str, Json] = {
            "schema": STOCK_BASE_PUBLICATION_SCHEMA,
            "role": "stock-base",
            **selection.record(),
            **{
                key: base[key]
                for key in (
                    "build_id",
                    "input_sha256",
                    "input_md5",
                    "image_id",
                    "layers",
                    "assembly_format",
                    "inventory_schema",
                )
            },
            **{
                key: base[key]
                for key in ("source_kind", "adapter_revision")
                if key in base
            },
            "producer_source_metadata": plan["producer_source_metadata"],
            "status": "in-progress",
            "immutable_reference": immutable,
            "immutable_status": "pending",
            "digest": None,
            "registry_manifest": None,
            "aliases": [],
            "failed_stage": None,
            "public_visibility": "unverified",
            "anonymous_exact_digest": None,
            "source": plan["source"],
            "consumer_route": plan["consumer_route"],
        }

        def fresh() -> None:
            if (
                base_preflight(
                    paths=self.paths, selected=selected, working_tree=working_tree
                )
                != plan
            ):
                message = "Stock-base publication inputs changed"
                raise DeliveryError(message)
            self._verify_base_pull(
                reference=text(
                    base["local_image"] if resumable is not None else base["image_id"]
                ),
                base=base,
                plan=plan,
                runner=self.run,
            )

        stage = "selected-base"
        try:
            fresh()
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
            stage = immutable
            self._bind_stock_immutable(
                result=result,
                destinations=destinations,
                resumable=resumable,
                prior_digest=prior_digest,
                fresh=fresh,
            )
            stage = "registry-binding"
            fresh()
            pinned = self._verify_base_registry(result=result, base=base, plan=plan)
            digest = text(result["digest"])
            result["status"] = "awaiting-public-verification"
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
            if anonymous_runner is None:
                return result
            stage = "public-visibility"
            fresh()
            self._require_public_base()
            result["public_visibility"] = "public"
            stage = "anonymous-exact-digest"
            require_registry_digest(
                reference=pinned, expected=digest, runner=anonymous_runner
            )
            anonymous_runner(["docker", "pull", pinned])
            self._verify_base_pull(
                reference=pinned, base=base, plan=plan, runner=anonymous_runner
            )
            result["anonymous_exact_digest"] = pinned
            result["status"] = "success"
            validate_base_receipt(result)
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
            if resumable_receipt:
                atomic_json(paths=self.paths, path=canonical, value=result)
        except (
            DeliveryError,
            ResumeError,
            WireError,
            OSError,
            TypeError,
            ValueError,
            KeyError,
        ) as error:
            raise self._base_failure(
                error=error,
                stage=stage,
                result=result,
                destinations=destinations,
                resumable=resumable,
            ) from error
        return result

    def _bind_stock_immutable(
        self,
        *,
        result: dict[str, Json],
        destinations: list[Path],
        resumable: ResumeAttempt | None,
        prior_digest: str | None,
        fresh: Callable[[], None],
    ) -> None:
        immutable = text(result["immutable_reference"])
        if resumable is not None:
            if not resumable.matches(
                reference=immutable, image=text(result["image_id"])
            ):
                message = "Resumable attempt selected a different immutable stock base"
                raise DeliveryError(message)
            binding = resumable.publish(fresh=fresh)
            result.update(
                digest=binding.digest,
                immutable_status="reused" if binding.reused else "published",
            )
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
        elif prior_digest is not None:
            require_registry_digest(
                reference=immutable, expected=prior_digest, runner=self.run
            )
            result.update(digest=prior_digest, immutable_status="reused")
        else:
            publish_immutable(
                paths=self.paths,
                runner=self.run,
                result=result,
                destinations=destinations,
            )

    def _base_failure(
        self,
        *,
        error: BaseException,
        stage: str,
        result: dict[str, Json],
        destinations: list[Path],
        resumable: ResumeAttempt | None,
    ) -> DeliveryError:
        failure_record: dict[str, Json] = {
            "operation": stage,
            "type": type(error).__name__,
            **(push_failure(error) or {}),
        }
        detail = (
            f"; {error}"
            if push_failure(error) is not None
            or isinstance(error, (ResumeError, WireError))
            else ""
        )
        if resumable is not None:
            try:
                resumable.stop(error)
            except (OSError, ValueError, ResumeError):
                detail += "; private checkpoint could not be finalized"
            if result["digest"] is None and resumable.effects_possible:
                result["immutable_status"] = "push-unknown"
            failure_record.update(
                detail=str(error)
                if isinstance(error, (ResumeError, WireError))
                else type(error).__name__,
                client_cleanup_complete=resumable.registry.settled,
                remote_cleanup=resumable.remote_cleanup,
            )
        result.update(status="failed", failed_stage=stage, failure=failure_record)
        try:
            save_receipt(paths=self.paths, destinations=destinations, receipt=result)
        except OSError as failure:
            message = (
                f"Base publication failed at {stage}; receipt write also failed{detail}"
            )
            raise DeliveryError(message) from failure
        immutable = text(result["immutable_reference"])
        return DeliveryError(
            f"Base publication incomplete at {stage}; immutable recovery {immutable}; "
            f"no rollback{detail}"
        )

    def _verify_base_registry(
        self,
        *,
        result: dict[str, Json],
        base: dict[str, Json],
        plan: dict[str, Json],
    ) -> str:
        """Bind actual registry descriptors and pulled bytes to the admitted base."""
        digest = text(result["digest"])
        pinned = STOCK_BASE_REPOSITORY + "@" + digest
        remote = record(
            decode(
                self.run(["docker", "manifest", "inspect", "--verbose", pinned]).stdout
            )
        )
        result["registry_manifest"] = remote
        validate_base_manifest(
            value=remote,
            digest=digest,
            image_id=text(base["image_id"]),
            layer_count=len(sequence(base["layers"])),
        )
        # Pull verifies compressed registry layers against this config's DiffIDs.
        self.run(["docker", "pull", pinned])
        self._verify_base_pull(reference=pinned, base=base, plan=plan, runner=self.run)
        require_registry_digest(
            reference=text(result["immutable_reference"]),
            expected=digest,
            runner=self.run,
        )
        return pinned

    def _require_public_base(self) -> None:
        """Read package visibility independently of repository association."""
        package = record(
            decode(
                self.run(
                    [
                        "gh",
                        "api",
                        "--method",
                        "GET",
                        "users/dafrenchyman/packages/container/batocera-gow-stock-base",
                    ]
                ).stdout
            )
        )
        if (
            package.get("name") != "batocera-gow-stock-base"
            or package.get("package_type") != "container"
            or package.get("visibility") != "public"
        ):
            message = "Stock-base package visibility is not explicitly public"
            raise DeliveryError(message)

    @staticmethod
    def _verify_base_pull(
        reference: str,
        base: dict[str, Json],
        plan: dict[str, Json],
        runner: CommandRunner,
    ) -> None:
        actual = record(
            sequence(decode(runner(["docker", "image", "inspect", reference]).stdout))[
                0
            ]
        )
        expected_config = record(record(plan["configuration"]).get("config"))
        observed_config = record(actual.get("Config"))
        # Id binds all original config bytes; inspect may add daemon defaults.
        # Compare every supplied key without reserializing the configuration.
        if (
            actual.get("Id") != base["image_id"]
            or record(actual.get("RootFS")).get("Layers") != base["layers"]
            or any(
                observed_config.get(key) != value
                for key, value in expected_config.items()
            )
        ):
            message = "Pulled stock-base configuration or ordered layers differ"
            raise DeliveryError(message)
