"""Publish verified images immutable-first, then policy-eligible release aliases."""

import argparse
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol

from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.host.output_retention import atomic_record, evidence_directory
from batocera_gow.host.registry_auth import (
    RegistryAuthenticationError,
    github_credentials,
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
    alias_plan,
    provenance,
    published_metadata,
    release_policy,
    validate_receipt,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SettingsError
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA
from batocera_gow.runtime.selection import ImageSelection


class DeliveryError(RuntimeError):
    """Report a nonsecret delivery failure without relaying external stderr."""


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
        """Capture external output and refuse to expose credential-bearing stderr."""
        command = [*self.docker, *args[1:]] if args[0] == "docker" else list(args)
        # Command selection is configured once; arguments never pass through a shell.
        result = subprocess.run(  # noqa: S603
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
) -> dict[str, Json]:
    """Require verified stock evidence and the exact immutable local built image.

    Args:
        paths: Checkout containing the selected owned build evidence.
        output: Owned build-artifact directory.
        runner: Borrowed Docker command boundary.
        working_tree: Require a worktree build rather than a committed build.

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
    image_id = runner(
        ["docker", "image", "inspect", "--format", "{{.Id}}", expected]
    ).stdout.strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) or image_id != manifest.get(
        "image_id"
    ):
        message = "local image does not match build manifest"
        raise DeliveryError(message)
    try:
        labels = record(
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
        destinations = self._destinations()
        if not dry_run:
            for destination in destinations:
                destination.unlink(missing_ok=True)
        manifest = validate_build(
            paths=self.paths,
            output=self.output,
            runner=self.run,
            working_tree=working_tree,
        )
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
            self._publish_immutable(result, destinations)
            stage = "eligibility"
            result["published_default"] = self._published_default(selected_policy)
            self._save(destinations, result)
            stage = "selected-build"
            verify_build()
            for index, reference in enumerate(aliases):
                stage = reference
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
            recovery = (
                f"{immutable_ref}@{result['digest']}"
                if result["digest"]
                else immutable_ref
            )
            message = (
                f"publication incomplete at {stage}; "
                f"immutable recovery {recovery}; no rollback"
            )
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

    def __init__(self) -> None:
        """Initialize the invocation-relative root without import-time I/O."""
        super().__init__()
        self.project_root = Path.cwd()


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
    _ = parser.parse_args(namespace=args)
    try:
        settings = HostSettings.resolve(env_file=args.env_file)
        paths = ProjectPaths(args.project_root)
        runner = SystemRunner(paths, settings.values)
        with github_credentials(
            paths=paths,
            values=settings.values,
            run=runner,
            enabled=args.github_auth and not args.dry_run,
        ) as environment:
            Publisher(
                paths=paths,
                output=selected_output(paths, args.build_manifest),
                runner=SystemRunner(paths, environment),
            ).publish(
                dry_run=args.dry_run,
                repository=args.repository,
                working_tree=args.working_tree,
            )
    except (DeliveryError, RegistryAuthenticationError, SettingsError) as error:
        sys.stderr.write(f"publication refused: {error}\n")
        return 1
    except (OSError, TypeError, ValueError):
        sys.stderr.write(
            "publication refused: check build artifacts, source "
            "and configured resources\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
