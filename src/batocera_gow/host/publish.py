"""Publish verified images immutable-first, then policy-eligible release aliases."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol

from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.host.ghcr_inputs import STOCK_44
from batocera_gow.host.ghcr_resume import ResumeAttempt, ResumeError
from batocera_gow.host.ghcr_wire import RESUMABLE_ATTEMPT_SECONDS, RunClock, WireError
from batocera_gow.host.output_retention import atomic_record, evidence_directory
from batocera_gow.host.qualification_process import OwnedCommand, ProcessBoundaryError
from batocera_gow.host.registry_auth import (
    RegistryAuthenticationError,
    anonymous_credentials,
    github_credentials,
    github_login,
)
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.publication import (
    PUBLICATION_SCHEMA,
    STOCK_BASE_PUBLICATION_SCHEMA,
    STOCK_BASE_REPOSITORY,
    alias_plan,
    provenance,
    published_metadata,
    release_policy,
    validate_base_manifest,
    validate_base_receipt,
    validate_receipt,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.source_publish import base_preflight, source_preflight
from batocera_gow.host.ssh_config import SettingsError
from batocera_gow.host.stock_resume import (
    RESUMABLE_RECEIPT,
    admit_resumable,
    resumable_attempt,
    resumable_receipt_name,
    retained_binding,
)
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA
from batocera_gow.runtime.selection import ImageSelection

PUSH_TIMEOUT_SECONDS = 600
# Leave the existing two TERM and two KILL seconds, plus launcher/reaping time.
_PUSH_SETTLEMENT_SECONDS = 5


class DeliveryError(RuntimeError):
    """Report a nonsecret delivery failure without relaying external stderr."""


class _PushError(DeliveryError):
    """Preserve the local result without claiming daemon or registry settlement."""

    def __init__(self, reason: str, *, settled: bool = False) -> None:
        """Store only the fixed diagnosis and observed client-settlement flag."""
        detail = "owned clients settled" if settled else "client settlement unproved"
        super().__init__(f"{reason}; {detail}; daemon and registry effects unknown")
        self.evidence: dict[str, Json] = {
            "detail": reason,
            "client_cleanup_complete": settled,
        }


class CommandRunner(Protocol):
    """Run argv at the external process boundary, retaining captured output."""

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Return a completed command or raise a sanitized delivery failure."""
        ...


class SystemRunner:
    """Run commands within explicitly configured project-owned paths."""

    def __init__(self, paths: ProjectPaths, environment: Mapping[str, str]) -> None:
        """Freeze process configuration against later ambient environment edits."""
        self.paths: ProjectPaths = paths
        self.environment: dict[str, str] = isolated_environment(paths, environment)
        self.docker: list[str] = docker_command(environment)

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Capture query output and bound pushes without retaining raw progress."""
        command = [*self.docker, *args[1:]] if args[0] == "docker" else list(args)
        if args[0] == "docker" and len(args) > 1 and args[1] == "push":
            if stdin is not None:
                message = "Registry upload does not accept input"
                raise _PushError(message)
            result = self._push(command)
        else:
            result = subprocess.run(  # noqa: S603 - configured argv without a shell.
                command,
                cwd=self.paths.root,
                input=stdin,
                text=True,
                capture_output=True,
                env=self.environment,
                check=False,
            )
        if check and result.returncode:
            message = f"{args[0]} operation failed (exit {result.returncode})"
            raise DeliveryError(message)
        return result

    def bounded(self, clock: RunClock) -> CommandRunner:
        """Keep auth and immutable readback on the opted-in attempt's clock."""

        def run(
            args: Sequence[str], *, stdin: str | None = None, check: bool = True
        ) -> subprocess.CompletedProcess[str]:
            if stdin is not None or list(args[:2]) == ["docker", "push"]:
                message = "Resumable readback does not accept stdin or Docker push"
                raise ResumeError(message)
            command = [*self.docker, *args[1:]] if args[0] == "docker" else list(args)
            sudo = None
            if Path(command[0]).name == "sudo":
                if command[1] != "-n":
                    message = (
                        "Resumable readback requires direct Docker or sudo -n Docker"
                    )
                    raise ResumeError(message)
                sudo, command = command[0], command[2:]
            before = time.monotonic() + clock.request_timeout()
            owned = OwnedCommand(
                command=command,
                input_pipe=False,
                environment=self.environment,
                cwd=self.paths.root,
                sudo=sudo,
                stop_before=before,
            )
            facts: dict[str, object] = {}
            try:
                try:
                    stdout, stderr = owned.process.communicate(
                        timeout=max(0, before - time.monotonic())
                    )
                    code = owned.wait(timeout=0)
                finally:
                    try:
                        allowance = min(5, clock.request_timeout(settle=True))
                    except WireError:
                        allowance = 0
                    facts = owned.settle(timeout=allowance)
            except (subprocess.SubprocessError, OSError, KeyboardInterrupt) as error:
                message = "Bounded stock publication command failed or did not settle"
                raise WireError(
                    message, settled=facts.get("cleanup_complete") is True
                ) from error
            clock.check_settled()
            if check and code:
                message = f"Bounded {args[0]} operation failed (exit {code})"
                raise ResumeError(message)
            return subprocess.CompletedProcess(
                command, code, stdout.decode("utf-8"), stderr.decode("utf-8")
            )

        return run

    def _push(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        """Give the private subreaper the client's privilege before starting it."""
        deadline = time.monotonic() + PUSH_TIMEOUT_SECONDS
        work_deadline = deadline - _PUSH_SETTLEMENT_SECONDS
        sudo = None
        target = command
        if Path(command[0]).name == "sudo":
            match self.docker:
                case [_, "-n", executable, *_] if not executable.startswith("-"):
                    sudo = command[0]
                    target = command[2:]
                case _:
                    message = "Registry upload requires direct Docker or sudo -n Docker"
                    raise _PushError(message)
        try:
            owned = OwnedCommand(
                command=target,
                input_pipe=False,
                environment=self.environment,
                cwd=self.paths.root,
                sudo=sudo,
                capture_output=False,
                # Independent cutoff if the publisher goes away or its control
                # closes late. Keep the same deadline even through sudo startup.
                stop_before=work_deadline + 0.25,
            )
        except OSError as error:
            message = "Registry upload supervisor could not start"
            raise _PushError(message) from error
        facts: dict[str, object] = {}
        try:
            try:
                code = owned.wait(timeout=max(0, work_deadline - time.monotonic()))
            finally:
                facts = owned.settle(
                    timeout=min(
                        _PUSH_SETTLEMENT_SECONDS, max(0, deadline - time.monotonic())
                    )
                )
        except (
            subprocess.TimeoutExpired,
            KeyboardInterrupt,
            OSError,
            ProcessBoundaryError,
        ) as error:
            if isinstance(error, subprocess.TimeoutExpired):
                message = "Registry upload deadline reached"
            elif isinstance(error, KeyboardInterrupt):
                message = "Registry upload cancelled"
            elif isinstance(error, OSError):
                message = "Registry upload client could not start"
            else:
                message = "Registry upload supervisor did not report a settled client"
            raise _PushError(
                reason=message, settled=facts.get("cleanup_complete") is True
            ) from error
        return subprocess.CompletedProcess(command, code, "", "")


def read_json(path: Path) -> dict[str, Json]:
    """Read a required object artifact, reporting only its nonsecret filename."""
    try:
        return record(decode(path.read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError) as error:
        message = f"missing or invalid artifact: {path.name}"
        raise DeliveryError(message) from error


def selected_output(paths: ProjectPaths, build_manifest: Path | None) -> Path:
    """Resolve exact retained evidence without rebuilding or canonical fallback."""
    if build_manifest is None:
        return paths.root / "output/gow-full-x86"
    build_manifest = paths.assert_local(build_manifest)
    selected = read_json(build_manifest)
    output = evidence_directory(paths.root, build_manifest)
    paths.assert_local(output)
    if not output.is_relative_to(paths.root / "output/gow-full-x86"):
        message = "selected evidence is outside owned build output"
        raise DeliveryError(message)
    retained = read_json(output / "build-manifest.json")
    for key in (
        "status",
        "inventory_verified",
        "image_id",
        "local_image",
        "adapter_revision",
        "source_kind",
        "build_id",
        "release",
        "cpu_variant",
        "display_backend",
        "input_sha256",
        "input_md5",
    ):
        if selected.get(key) != retained.get(key):
            message = "selected retained build disagrees with its evidence"
            raise DeliveryError(message)
    return output


def atomic_json(paths: ProjectPaths, path: Path, value: Json) -> None:
    """Commit owner-only JSON with file/directory durability in an owned destination."""
    paths.assert_local(path)
    atomic_record(path, value)


def registry_digest(reference: str, runner: CommandRunner) -> str | None:
    """Resolve a manifest; only explicit absent-tag errors mean absence."""
    result = runner(
        ["docker", "manifest", "inspect", "--verbose", reference], check=False
    )
    if result.returncode:
        diagnostic = result.stderr.lower()
        absent = "manifest unknown" in diagnostic or "no such manifest" in diagnostic
        denied = any(
            marker in diagnostic
            for marker in (
                "unauthorized",
                "denied",
                "forbidden",
                "authentication",
                "authorization",
                "credential",
            )
        )
        if absent and not denied:
            return None
        message = (
            "cannot inspect registry manifest; check configured Docker credentials "
            "and registry access"
        )
        raise DeliveryError(message)
    try:
        digest = text(record(record(decode(result.stdout))["Descriptor"])["digest"])
    except (ValueError, KeyError, TypeError) as error:
        message = "registry returned no unambiguous manifest digest"
        raise DeliveryError(message) from error
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        message = "registry returned no unambiguous manifest digest"
        raise DeliveryError(message)
    return digest


def _require_registry_digest(
    *, reference: str, expected: str, runner: CommandRunner
) -> None:
    """Refuse changed immutable selection through the shared registry reader."""
    if registry_digest(reference, runner) != expected:
        message = "Registry immutable manifest selection changed"
        raise DeliveryError(message)


def _build_identity(manifest: dict[str, Json], *, working_tree: bool) -> str:
    """Validate the selected build record without consulting the current checkout."""
    try:
        provenance(manifest)
        selection = ImageSelection.from_record(manifest)
    except (TypeError, ValueError) as error:
        message = "build identity unavailable or inconsistent"
        raise DeliveryError(message) from error
    if manifest.get("schema") != BUILD_MANIFEST_SCHEMA or manifest.get(
        "source_kind"
    ) != ("worktree" if working_tree else "git"):
        message = "build source mode does not match the selected publication mode"
        raise DeliveryError(message)
    expected = "batocera-gow-full-experiment:" + selection.immutable_tag(
        text(manifest["build_id"])
    )
    if manifest.get("local_image") != expected:
        message = "build image does not match its immutable build tag"
        raise DeliveryError(message)
    return expected


def validate_build(
    paths: ProjectPaths,
    output: Path,
    runner: CommandRunner,
    *,
    working_tree: bool = False,
    configuration: bytes | None = None,
) -> dict[str, Json]:
    """Require verified stock evidence and the exact immutable local built image.

    Args:
        paths: Checkout containing the selected owned build evidence.
        output: Owned build-artifact directory.
        runner: Borrowed Docker command boundary.
        working_tree: Require a worktree build rather than a committed build.
        configuration: Optional retained exact config for file-only preflight.
            This validates saved identity, not current daemon availability.

    Returns:
        The verified build manifest, without changing its source identity.

    Raises:
        DeliveryError: Build evidence or the local image does not match.
    """
    for name in (
        "build-manifest.json",
        "stock-manifest.json",
        "publication-manifest.json",
    ):
        paths.assert_local(output / name)
    manifest = read_json(output / "build-manifest.json")
    if manifest.get("role", "application") != "application":
        message = "Selected build does not have the application role"
        raise DeliveryError(message)
    if (
        manifest.get("status") != "success"
        or manifest.get("inventory_verified") is not True
    ):
        message = (
            "build and stock inventory verification must succeed before publication"
        )
        raise DeliveryError(message)
    evidence = evidence_directory(paths.root, output / "build-manifest.json")
    if not (evidence / "stock-manifest.json").is_file():
        message = "stock-manifest.json is missing"
        raise DeliveryError(message)
    try:
        selection = ImageSelection.from_record(manifest)
    except ValueError as error:
        message = "unexpected Batocera release/variant/display selection"
        raise DeliveryError(message) from error
    expected = _build_identity(manifest, working_tree=working_tree)
    image_id = (
        "sha256:" + hashlib.sha256(configuration).hexdigest()
        if configuration is not None
        else runner(
            ["docker", "image", "inspect", "--format", "{{.Id}}", expected]
        ).stdout.strip()
    )
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) or image_id != manifest.get(
        "image_id"
    ):
        message = "local image does not match build manifest"
        raise DeliveryError(message)
    try:
        labels = (
            record(
                record(record(decode(configuration.decode("utf-8"))).get("config")).get(
                    "Labels"
                )
            )
            if configuration is not None
            else record(
                decode(
                    runner(
                        [
                            "docker",
                            "image",
                            "inspect",
                            "--format",
                            "{{json .Config.Labels}}",
                            expected,
                        ]
                    ).stdout
                )
            )
        )
    except (ValueError, TypeError) as error:
        message = "local image selection metadata unavailable"
        raise DeliveryError(message) from error
    if (
        labels.get("org.opencontainers.image.version") != selection.release
        or labels.get("io.gow.full-x86.cpu-variant") != selection.cpu_variant
        or labels.get("io.gow.full-x86.display-backend") != selection.display_backend
    ):
        message = "local image selection metadata disagrees with build"
        raise DeliveryError(message)
    expected_labels = {
        "org.opencontainers.image.revision": manifest["adapter_revision"],
        "io.gow.full-x86.source.kind": manifest["source_kind"],
        "io.gow.full-x86.input.sha256": manifest["input_sha256"],
        "io.gow.full-x86.input.md5": manifest["input_md5"],
        "io.gow.full-x86.build-id": manifest["build_id"],
        "io.gow.full-x86.experimental": "true",
    }
    if any(labels.get(key) != value for key, value in expected_labels.items()):
        message = "local image source/input provenance disagrees with build"
        raise DeliveryError(message)
    return manifest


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

    def _destinations(self) -> list[Path]:
        """Select exact retained evidence, not another release's canonical receipt."""
        manifest = read_json(self.output / "build-manifest.json")
        retained = evidence_directory(
            self.paths.root, self.output / "build-manifest.json"
        )
        destinations = [retained / "publication-manifest.json"]
        retained_receipt = destinations[0]
        if retained_receipt.is_file():
            previous_image = read_json(retained_receipt).get("image_id")
            if isinstance(previous_image, str) and previous_image != manifest.get(
                "image_id"
            ):
                message = "selected publication evidence belongs to a different image"
                raise DeliveryError(message)
        canonical = self.paths.root / "output/gow-full-x86"
        canonical_build = canonical / "build-manifest.json"
        if canonical_build.is_file() and read_json(canonical_build).get(
            "image_id"
        ) == manifest.get("image_id"):
            destination = canonical / "publication-manifest.json"
            previous_image = (
                read_json(destination).get("image_id")
                if destination.is_file()
                else None
            )
            if destination not in destinations and previous_image in (
                None,
                manifest.get("image_id"),
            ):
                destinations.append(destination)
        for destination in destinations:
            self.paths.assert_local(destination)
        return destinations

    def _save(self, destinations: list[Path], receipt: dict[str, Json]) -> None:
        """Never leave success in one selected destination if another write fails."""
        try:
            for destination in destinations:
                atomic_json(self.paths, destination, receipt)
        except OSError as error:
            cleanup_error: OSError | None = None
            for destination in destinations:
                try:
                    destination.unlink(missing_ok=True)
                except OSError as failure:
                    cleanup_error = failure
            if cleanup_error is not None:
                raise cleanup_error from error
            raise

    def _published_default(self, policy: dict[str, Json]) -> dict[str, Json]:
        """Inspect the config selected by latest's verified manifest before writes."""
        latest = REPOSITORY + ":latest"
        digest = registry_digest(latest, self.run)
        if digest is None:
            message = "published latest is missing; explicit verified baseline required"
            raise DeliveryError(message)
        pinned = REPOSITORY + "@" + digest
        self.run(["docker", "pull", pinned])
        image_id = self.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", pinned]
        ).stdout.strip()
        labels = decode(
            self.run(
                [
                    "docker",
                    "image",
                    "inspect",
                    "--format",
                    "{{json .Config.Labels}}",
                    pinned,
                ]
            ).stdout
        )
        published = published_metadata(
            labels={} if labels is None else record(labels),
            image_id=image_id,
            digest=digest,
            policy_value=policy,
        )
        if registry_digest(latest, self.run) != digest:
            message = (
                "published latest selection is missing or changed during inspection"
            )
            raise DeliveryError(message)
        return published

    def preflight(
        self,
        *,
        working_tree: bool = False,
        configuration: bytes | None = None,
    ) -> dict[str, Json]:
        """Validate the local application and intended strict consumer without pulls."""
        manifest = validate_build(
            paths=self.paths,
            output=self.output,
            runner=self.run,
            working_tree=working_tree,
            configuration=configuration,
        )
        stock = read_json(
            evidence_directory(self.paths.root, self.output / "build-manifest.json")
            / "stock-manifest.json"
        )
        source = source_preflight(
            paths=self.paths,
            producer=manifest,
            stock=stock,
            dependency_recipe=(
                evidence_directory(self.paths.root, self.output / "build-manifest.json")
                / "runtime/.build-inputs/build-assets/bridge.nix"
                if "composition" in manifest
                else None
            ),
        )
        if "composition" in manifest:
            preservation = record(manifest.get("preservation"))
            evidence = evidence_directory(
                self.paths.root, self.output / "build-manifest.json"
            )
            report = self.paths.assert_local(
                evidence / text(preservation.get("report"))
            )
            if not report.is_relative_to(evidence):
                message = "Application preservation report escapes selected evidence"
                raise DeliveryError(message)
            saved_bytes = (
                configuration
                if configuration is not None
                else report.with_name("image-config.json").read_bytes()
            )
            saved = record(decode(saved_bytes.decode("utf-8")))
            composition = record(manifest["composition"])
            layers = sequence(composition.get("layers"))
            base = record(manifest.get("base"))
            base_plan = base_preflight(
                paths=self.paths,
                selected=self.paths.assert_local(
                    text(base.get("verification"))
                ).parent.parent
                / "base-verification.json",
            )
            preserved = read_json(report)
            if (
                record(saved.get("rootfs")).get("diff_ids") != layers
                or layers[: len(sequence(base.get("layers")))] != base.get("layers")
                or base_plan["producer"] != base
                or preserved.get("image") != manifest["image_id"]
                or preserved.get("layers") != layers
                or "sha256:" + hashlib.sha256(saved_bytes).hexdigest()
                != manifest["image_id"]
                or preservation.get("image") != manifest["image_id"]
                or preservation.get("build_id") != manifest["build_id"]
                or preservation.get("result") != preserved
                or preserved.get("protected_content_preserved") is not True
                or preserved.get("configuration_verified") is not True
                or preserved.get("base_image") != base.get("image_id")
            ):
                message = "Saved application composition/base/preservation disagrees"
                raise DeliveryError(message)
        return {
            "role": "application",
            "producer": manifest,
            "source": source,
            "consumer_route": "committed-published-preparation"
            if manifest["source_kind"] == "git"
            else "worktree-published-preparation-refused",
            "registry": "not-contacted",
            "local_observation": "saved-configuration-only"
            if configuration is not None
            else "resident-image",
        }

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
            self._save(destinations, result)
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
            self._save(destinations, result)
            if anonymous_runner is None:
                return result
            stage = "public-visibility"
            fresh()
            self._require_public_base()
            result["public_visibility"] = "public"
            stage = "anonymous-exact-digest"
            _require_registry_digest(
                reference=pinned, expected=digest, runner=anonymous_runner
            )
            anonymous_runner(["docker", "pull", pinned])
            self._verify_base_pull(
                reference=pinned, base=base, plan=plan, runner=anonymous_runner
            )
            result["anonymous_exact_digest"] = pinned
            result["status"] = "success"
            validate_base_receipt(result)
            self._save(destinations, result)
            if resumable_receipt:
                atomic_json(self.paths, canonical, result)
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
            self._save(destinations, result)
        elif prior_digest is not None:
            _require_registry_digest(
                reference=immutable, expected=prior_digest, runner=self.run
            )
            result.update(digest=prior_digest, immutable_status="reused")
        else:
            self._publish_immutable(result, destinations)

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
            **(error.evidence if isinstance(error, _PushError) else {}),
        }
        detail = (
            f"; {error}"
            if isinstance(error, (_PushError, ResumeError, WireError))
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
                client_cleanup_complete=resumable.settled,
                remote_cleanup=resumable.remote_cleanup,
            )
        result.update(status="failed", failed_stage=stage, failure=failure_record)
        try:
            self._save(destinations, result)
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
        _require_registry_digest(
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
        plan = self.preflight(working_tree=working_tree)
        manifest = record(plan["producer"])
        destinations = self._destinations()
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

            if self.preflight(working_tree=working_tree) != plan:
                message = "Publication source directions or consumer route changed"
                raise DeliveryError(message)

        return self.publish_registry(receipt=result, verify_build=verify_build)

    def _publish_immutable(
        self, result: dict[str, Json], destinations: list[Path]
    ) -> None:
        """Reuse exact config or publish immutable, retaining uncertain stages."""
        immutable_ref, image_id = (
            text(result["immutable_reference"]),
            text(result["image_id"]),
        )
        existing = registry_digest(immutable_ref, self.run)
        if existing:
            self.run(["docker", "pull", immutable_ref])
            remote_id = self.run(
                ["docker", "image", "inspect", "--format", "{{.Id}}", immutable_ref]
            ).stdout.strip()
            if (
                remote_id != image_id
                or registry_digest(immutable_ref, self.run) != existing
            ):
                message = (
                    "immutable source tag already contains a different image or changed"
                )
                raise DeliveryError(message)
            result.update(digest=existing, immutable_status="reused")
        else:
            self.run(["docker", "tag", image_id, immutable_ref])
            result["immutable_status"] = "push-unknown"
            self._save(destinations, result)
            self.run(["docker", "push", immutable_ref])
            result["immutable_status"] = "pushed"
            self._save(destinations, result)
            digest = registry_digest(immutable_ref, self.run)
            if digest is None:
                message = "immutable push did not produce a readable registry manifest"
                raise DeliveryError(message)
            result.update(digest=digest, immutable_status="published")
        self._save(destinations, result)

    def _publish_alias(
        self,
        *,
        result: dict[str, Json],
        destinations: list[Path],
        reference: str,
        index: int,
    ) -> None:
        """Record one attempted alias and verify its digest before advancing."""
        self.run(["docker", "tag", text(result["image_id"]), reference])
        stages = sequence(result["aliases"])
        stages[index] = {"reference": reference, "status": "push-unknown"}
        result["aliases"] = stages
        if reference == REPOSITORY + ":latest":
            result["latest_disposition"] = "unknown"
        self._save(destinations, result)
        self.run(["docker", "push", reference])
        stages[index] = {"reference": reference, "status": "pushed"}
        self._save(destinations, result)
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
        self._save(destinations, result)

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
        destinations = self._destinations()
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
        self._save(destinations, result)
        try:
            result["published_default"] = self._published_default(selected_policy)
            self._save(destinations, result)
            stage = immutable_ref
            verify_build()
            self._publish_immutable(result, destinations)
            stage = "eligibility"
            result["published_default"] = self._published_default(selected_policy)
            self._save(destinations, result)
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
            self._save(destinations, result)
        except (DeliveryError, OSError, TypeError, ValueError) as error:
            result.update(status="failed", failed_stage=stage)
            if isinstance(error, _PushError):
                result["failure"] = error.evidence
            recovery = (
                f"{immutable_ref}@{result['digest']}"
                if result["digest"]
                else immutable_ref
            )
            message = (
                f"publication incomplete at {stage}; "
                f"immutable recovery {recovery}; no rollback"
            )
            if isinstance(error, _PushError):
                message += f"; {error}"
            try:
                self._save(destinations, result)
            except OSError as failure:
                message += "; selected recovery receipts could not be saved"
                raise DeliveryError(message) from failure
            raise DeliveryError(message) from error
        return result


class Arguments(argparse.Namespace):
    """Typed publication command inputs."""

    dry_run: bool = False
    working_tree: bool = False
    github_auth: bool = False
    repository: str = REPOSITORY
    project_root: Path
    env_file: Path | None = None
    build_manifest: Path | None = None
    stock_base_record: Path | None = None
    verify_public: bool = False
    resumable_43: bool = False
    resumable_44: bool = False
    resumable_grant: Path | None = None
    resumable_encoder: Path | None = None

    def __init__(self) -> None:
        """Initialize the invocation-relative root without import-time I/O."""
        super().__init__()
        self.project_root = Path.cwd()


def _publication_arguments(args: Arguments) -> None:
    """Refuse incompatible role/consumer selections before authentication."""
    if args.verify_public and args.stock_base_record is None:
        message = "--verify-public requires --stock-base-record"
        raise DeliveryError(message)
    if args.stock_base_record is not None and (
        args.build_manifest is not None
        or args.repository not in {REPOSITORY, STOCK_BASE_REPOSITORY}
    ):
        message = (
            "Stock-base publication requires its separate package and producer record"
        )
        raise DeliveryError(message)
    resumable = args.resumable_43 or args.resumable_44
    if resumable and (
        args.stock_base_record is None
        or args.verify_public
        or (not args.dry_run and (not args.github_auth or args.resumable_grant is None))
    ):
        selector = "--resumable-44" if args.resumable_44 else "--resumable-43"
        message = (
            f"{selector} requires an exact stock-base record and, outside dry run, "
            "--github-auth and a scoped --resumable-grant; verify public separately"
        )
        raise DeliveryError(message)
    if not resumable and (args.resumable_grant or args.resumable_encoder):
        message = (
            "Resumable evidence and encoder require --resumable-43 or --resumable-44"
        )
        raise DeliveryError(message)


def _base_exit(base_result: dict[str, Json]) -> int:
    sys.stdout.write(
        f"Stock-base publication {base_result['status']}: "
        f"{base_result['immutable_reference']}\n"
    )
    return 0 if base_result["status"] == "success" else 1


def _resume_base(
    args: Arguments, publisher: Publisher, runner: SystemRunner, plan: dict[str, Json]
) -> int:
    """Assemble the explicit exact route without changing default publication."""
    selected = args.stock_base_record
    if selected is None:
        message = "The resumable route requires a stock-base producer record"
        raise DeliveryError(message)
    prepared = admit_resumable(paths=publisher.paths, plan=plan, v44=args.resumable_44)
    if args.dry_run:
        plan.update(
            {"resumable_44" if args.resumable_44 else "resumable_43": True},
            upload_timeout_seconds=RESUMABLE_ATTEMPT_SECONDS,
            bulk_authority="not-checked",
        )
        if args.resumable_44:
            plan.update(
                expected_manifest_digest=prepared.digest,
                expected_manifest_bytes=len(prepared.manifest),
                expected_descriptors=[blob.record() for blob in prepared.descriptors],
            )
        sys.stdout.write(json.dumps(plan, indent=2) + "\n")
        return 0
    grant = args.resumable_grant
    if grant is None:
        message = "The resumable route requires a current scoped authorization record"
        raise DeliveryError(message)
    generation = publisher.paths.assert_local(
        text(record(plan["producer"])["verification"])
    ).parent.parent
    with (
        resumable_attempt(
            paths=publisher.paths,
            generation=generation,
            prepared=prepared,
            grant_path=grant,
            encoder=args.resumable_encoder,
            login=lambda clock: github_login(runner.bounded(clock), host="github.com"),
            v44=args.resumable_44,
        ) as (attempt, login),
        github_credentials(
            paths=publisher.paths,
            values=runner.environment,
            run=runner,
            enabled=True,
            login=login(),
        ) as environment,
    ):
        for inherited in (
            "DOCKER_AUTH_CONFIG",
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GITHUB_ENTERPRISE_TOKEN",
        ):
            environment.pop(inherited, None)
        publisher.run = SystemRunner(publisher.paths, environment).bounded(
            attempt.clock
        )
        result = publisher.publish_stock_base(
            selected=selected, working_tree=args.working_tree, resumable=attempt
        )
    return _base_exit(result)


def main() -> int:
    """Assemble explicit local dependencies; publication never needs SSH settings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help="Publish a verified working-tree build selected by its build ID.",
    )
    parser.add_argument(
        "--github-auth",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Use gh credentials in a temporary private Docker configuration.",
    )
    parser.add_argument("--repository", default=REPOSITORY)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--build-manifest",
        type=Path,
        help="Select retained exact-image build evidence instead of current output.",
    )
    args = Arguments()
    parser.add_argument(
        "--stock-base-record",
        type=Path,
        help="Select exact verified stock-base evidence.",
    )
    parser.add_argument(
        "--verify-public",
        action="store_true",
        help="Verify public visibility and isolated anonymous exact-base pull.",
    )
    resumable = parser.add_mutually_exclusive_group()
    _ = resumable.add_argument(
        "--resumable-43",
        action="store_true",
        help="Select the approved bounded route for the pinned 43.1 stock base only.",
    )
    _ = resumable.add_argument(
        "--resumable-44",
        action="store_true",
        help="Select the approved bounded route for the pinned 44/v3 stock base only.",
    )
    parser.add_argument(
        "--resumable-grant",
        type=Path,
        help="Private contemporaneous authority and live bulk-proof record.",
    )
    parser.add_argument(
        "--resumable-encoder",
        type=Path,
        help="Private offline-built exact Go gzip encoder, needed for missing layers.",
    )
    _ = parser.parse_args(namespace=args)
    try:
        _publication_arguments(args)
        settings = HostSettings.resolve(env_file=args.env_file)
        paths = ProjectPaths(args.project_root)
        runner = SystemRunner(paths, settings.values)
        output = (
            paths.assert_local(args.stock_base_record).parent
            if args.stock_base_record is not None
            else selected_output(paths, args.build_manifest)
        )
        publisher = Publisher(paths=paths, output=output, runner=runner)
        # Admission precedes authentication, including temporary credential writes.
        if args.stock_base_record is not None:
            plan = base_preflight(
                paths=paths,
                selected=args.stock_base_record,
                working_tree=args.working_tree,
            )
            if args.resumable_43 or args.resumable_44:
                return _resume_base(
                    args=args, publisher=publisher, runner=runner, plan=plan
                )
            if args.dry_run:
                sys.stdout.write(json.dumps(plan, indent=2) + "\n")
                return 0
        else:
            publisher.preflight(working_tree=args.working_tree)
        with github_credentials(
            paths=paths,
            values=settings.values,
            run=runner,
            enabled=args.github_auth and not args.dry_run,
        ) as environment:
            publisher.run = SystemRunner(paths, environment)
            if args.stock_base_record is not None:
                if args.verify_public:
                    with anonymous_credentials(paths, settings.values) as anonymous:
                        base_result = publisher.publish_stock_base(
                            selected=args.stock_base_record,
                            working_tree=args.working_tree,
                            anonymous_runner=SystemRunner(paths, anonymous),
                        )
                else:
                    base_result = publisher.publish_stock_base(
                        selected=args.stock_base_record,
                        working_tree=args.working_tree,
                    )
                return _base_exit(base_result)
            publisher.publish(
                dry_run=args.dry_run,
                repository=args.repository,
                working_tree=args.working_tree,
            )
    except (
        DeliveryError,
        RegistryAuthenticationError,
        ResumeError,
        WireError,
        SettingsError,
    ) as error:
        sys.stderr.write(f"publication refused: {error}\n")
        return 1
    except (OSError, TypeError, ValueError, KeyError):
        sys.stderr.write(
            "publication refused: check build artifacts, source "
            "and configured resources\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
