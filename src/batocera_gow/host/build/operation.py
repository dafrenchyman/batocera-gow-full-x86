"""Serialize one normal build through verification, promotion and cleanup."""

import json
import shlex
import shutil
import subprocess
import sys
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.builder.inventory.additive import admit_additive_layers
from batocera_gow.builder.inventory.records import integer, read_object, read_snapshot
from batocera_gow.host.build import dependencies as dependency_build
from batocera_gow.host.build import official, staging, storage, toolchain, verification
from batocera_gow.host.build import stock as stock_base_owner
from batocera_gow.host.build.contracts import (
    BuildError,
    BuildSource,
    PromotedBuildError,
    VerifiedImage,
    build_record,
    build_text,
)
from batocera_gow.host.build.image import ImagePackager
from batocera_gow.host.build.windows_support import (
    admit_windows_support_export,
    stage_windows_support,
)
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.native.delivery.admission import local_storage_admission
from batocera_gow.host.output.promotion import CommittedPromotionError
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.remote_payload.contracts import SOURCE_URL
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA, project_mounts
from batocera_gow.runtime.integration_cases import INTEGRATION_MANIFEST_LABEL
from batocera_gow.runtime.selection import ImageSelection, profile_selection

_FAILURE_MESSAGE_LIMIT = 65536


class Build:
    """Own one build selection, attempt, failure, promotion and settlement lifetime."""

    def __init__(  # noqa: PLR0913 - Source authorization, profile and cached input are independent.
        self,
        paths: ProjectPaths,
        docker: list[str],
        environment: Mapping[str, str],
        *,
        working_tree: bool = False,
        profile: str = "batocera-v43.1-generic",
        input_image: Path | None = None,
        windows_support: Path | None = None,
        parent_support: Path | None = None,
        provisioned_builder: str | None = None,
    ) -> None:
        """Configure a build without starting processes or creating output."""
        self.paths: ProjectPaths = paths
        self.root: Path = paths.root
        self.assets: Path = self.root / "build-assets"
        self.output: Path = paths.assert_local("output/gow-full-x86")
        self.env: dict[str, str] = dict(environment)
        self.docker: list[str] = list(docker)
        self.working_tree: bool = working_tree
        self.selection: ImageSelection = profile_selection(profile)
        self.input_image: Path | None = input_image
        self.windows_support: Path | None = windows_support
        self.parent_support: Path | None = parent_support
        self.provisioned_builder: str | None = provisioned_builder
        self.stage: str = "not-started"

    def run(self, arguments: Sequence[str | Path], *, capture: bool = False) -> str:
        """Run argument-vector commands from the explicit root, failing on errors."""
        # Only this build's explicit argv reaches the configured process boundary.
        result = subprocess.run(  # noqa: S603
            [str(argument) for argument in arguments],
            cwd=self.root,
            env=self.env,
            check=True,
            text=True,
            stdout=subprocess.PIPE if capture else None,
        )
        return result.stdout if capture else ""

    def save(self, name: str, value: object) -> None:
        """Atomically replace an owned record without exposing private settings."""
        path = self.paths.assert_local(self.output / name)
        atomic_record(path, value)

    def source_identity(self) -> BuildSource:
        """Allocate a build identity; publication still requires committed source."""
        # Refuse incomplete or escaping inputs before Docker consumes the context.
        project_mounts(self.root)
        build_id = uuid.uuid4().hex
        tag = self.selection.immutable_tag(build_id)
        if self.working_tree:
            return BuildSource(
                kind="worktree", revision="worktree", tag=tag, build_id=build_id
            )
        if self.run(["git", "status", "--porcelain"], capture=True).strip():
            message = (
                "Commit project source before building a publishable image; "
                "use --working-tree for local builds"
            )
            raise BuildError(message)
        revision = self.run(["git", "rev-parse", "HEAD"], capture=True).strip()
        return BuildSource(kind="git", revision=revision, tag=tag, build_id=build_id)

    def package(
        self, base_share_layer: Path, runtime: Path, builder: str, source: BuildSource
    ) -> Path:
        """Construct only dependency, compiled support and changing project layers."""
        compiled = staging.reusable_compiled(self)
        if compiled is not None:
            previous = dependency_build.dependency_selection(self)
            prior_runtime = self.paths.assert_local(build_text(previous.get("runtime")))
            shutil.copytree(
                prior_runtime / "windows-support", runtime / "windows-support"
            )
        if compiled is None:
            if self.windows_support is None:
                support = stage_windows_support(
                    project_root=self.root,
                    runtime_root=runtime,
                    export_root=self.output / ("windows-support-" + source.build_id),
                    docker=self.docker,
                    run=self.run,
                )
            else:
                support = admit_windows_support_export(self.root, self.windows_support)
                destination = runtime / "windows-support"
                shutil.copytree(self.windows_support, destination)
                destination.chmod(0o755)
                for path in destination.iterdir():
                    path.chmod(0o644)
            self.save("windows-support.json", support)
        packaging = self.paths.assert_local(self.output / ("packaging-" + source.tag))
        arguments: list[str | Path] = [
            sys.executable,
            "-m",
            "batocera_gow.builder.stock.commands",
            "--project-root",
            self.root,
            "--docker",
            shlex.join(self.docker),
            "package",
            "--base-share-layer",
            base_share_layer,
            "--runtime",
            runtime,
            "--output",
            packaging,
            "--builder",
            builder,
        ]
        reuse_path = self.output / "dependency-reuse.json"
        if reuse_path.exists():
            reuse = read_object(reuse_path)
            arguments.extend(
                [
                    "--dependency-layer",
                    self.paths.assert_local(build_text(reuse.get("dependency_layer"))),
                ]
            )
        else:
            arguments.extend(["--bridge", self.output / "bridge.tar"])
        if compiled is not None:
            arguments.extend(["--compiled-layer", compiled])
        elif (
            self.parent_support is not None
            and self.selection.display_backend == "stock-labwc"
        ):
            staged_support = self.output / ("parent-support-" + source.build_id)
            shutil.copytree(self.parent_support, staged_support, symlinks=True)
            arguments.extend(["--parent-support", staged_support])
        self.run(arguments)
        return packaging

    def execute(self) -> str:
        """Preserve last-good evidence through every replacement failure."""
        lifecycle = OutputRetention(self.root, self.docker, self.env)
        with lifecycle.locked():
            lifecycle.promotion.preserve_previous()
            canonical = self.output
            attempt = lifecycle.attempt()
            self.output = attempt
            try:
                local = self._execute(lifecycle)
            except PromotedBuildError:
                raise
            except BaseException as error:
                # Diagnostics intentionally omit raw argv and environment.
                try:
                    failure: dict[str, object] = {
                        "status": "failed",
                        "stage": self.stage,
                        "error": type(error).__name__,
                    }
                    if isinstance(error, subprocess.CalledProcessError):
                        failure["returncode"] = error.returncode
                    else:
                        message = str(error)
                        failure["message"] = message[:_FAILURE_MESSAGE_LIMIT]
                        failure["message_truncated"] = (
                            len(message) > _FAILURE_MESSAGE_LIMIT
                        )
                    if isinstance(error, OSError):
                        failure["errno"] = error.errno
                    self.save("failure.json", failure)
                    staged_record = attempt / "build-manifest.json"
                    if staged_record.exists():
                        failed = build_record(
                            json.loads(staged_record.read_text(encoding="utf-8"))
                        )
                        failed["status"] = "not-promoted"
                        self.save("build-manifest.json", failed)
                except OSError:
                    sys.stderr.write(
                        "Failure evidence could not be saved; "
                        "partial output may remain.\n"
                    )
                try:
                    lifecycle.settle(failed_attempt=attempt)
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                    sys.stderr.write(
                        "Failed build output cleanup unresolved; "
                        "last-good selection preserved.\n"
                    )
                raise
            finally:
                self.output = canonical
            try:
                retention = lifecycle.settle()
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                raise PromotedBuildError(local) from error
            if retention["status"] != "complete":
                sys.stderr.write(
                    "Image verified and promoted; output retention deferred. "
                    "See retention-report.json.\n"
                )
            return local

    def storage_admission(self, phases: Mapping[str, object], *, name: str) -> None:
        """Discover actual daemon consumers through the shared admission owner."""
        admitted = local_storage_admission(
            command=self.docker,
            state_root=self.output,
            phases=phases,
            environment=self.env,
            cwd=self.root,
        )
        self.save(name, {"phases": dict(phases), **admitted})

    def _package_additions(
        self,
        *,
        base_share_layer: Path,
        source: BuildSource,
        lifecycle: OutputRetention,
    ) -> tuple[str, Path, list[Path]]:
        """Admit and construct dependencies, compiled support and project archives."""
        self.stage = "dependencies"
        closure_bytes = dependency_build.bridge(self)
        closure_nodes = read_object(self.output / "bridge-manifest.json").get(
            "closure_inodes"
        )
        if type(closure_nodes) is not int or closure_nodes < 0:
            message = "Dependency inode allocation is unavailable"
            raise BuildError(message)
        self.storage_admission(
            {
                "package-additions": {
                    "state": {
                        "bytes": (closure_bytes + closure_nodes * 8192) * 6 + 1024**3,
                        "inodes": closure_nodes * 4 + 10000,
                    },
                    "image_store": {"bytes": 1024**3, "inodes": 100000},
                    "docker_tmp": {"bytes": 1024**3, "inodes": 100000},
                    "docker": {"bytes": 1024**3, "inodes": 100000},
                }
            },
            name="packaging-storage-admission.json",
        )
        self.stage = "toolchain"
        builder, base = toolchain.builder(self)
        lifecycle.builder = builder
        self.stage = "runtime-staging"
        runtime = staging.stage_runtime(self)
        self.stage = "packaging"
        packaging = self.package(
            base_share_layer=base_share_layer,
            runtime=runtime,
            builder=builder,
            source=source,
        )
        package = read_object(packaging / "package-manifest.json")
        added_layers = [
            self.paths.assert_local(packaging / build_text(package.get(name)))
            for name in ("dependency_layer", "compiled_layer", "project_layer")
        ]
        return base, runtime, added_layers

    def _execute(self, lifecycle: OutputRetention) -> str:
        """Compose a normal image without extracting or exporting protected stock."""
        self.stage = "inputs"
        source = self.source_identity()
        release = official.release_input(self)
        stock_base = stock_base_owner.verified_stock_base(self, release)
        if stock_base is None:
            message = "Create the exact selected verified stock base before building"
            raise BuildError(message)
        base_layers, base_ids = verification.selected_base_layers(self, stock_base)
        stock = self.paths.assert_local(build_text(stock_base.get("stock")))
        shutil.copyfile(stock, self.output / "stock-manifest.json")
        self.save("base-selection.json", stock_base)
        self.storage_admission(
            {
                "project-preflight": {
                    role: {"bytes": 1024**3, "inodes": 10000}
                    for role in ("state", "docker", "image_store", "docker_tmp")
                }
            },
            name="project-preflight-storage.json",
        )
        base, runtime, added_layers = self._package_additions(
            base_share_layer=base_layers[-1], source=source, lifecycle=lifecycle
        )
        self.stage = "layer-admission"
        admitted = admit_additive_layers(
            layers=added_layers,
            stock=stock,
            base_share_layer=base_layers[-1],
        )
        self.save("layer-admission.json", admitted)
        self.stage = "image-load-admission"
        storage.admit_derived_storage(
            build=self,
            layers=[*base_layers, *added_layers],
            additions=added_layers,
            stock_paths=len(read_snapshot(stock)["entries"]),
            added_paths=integer(admitted.get("added_paths")),
        )
        candidate = "batocera-gow-full-experiment-candidate:" + source.tag
        local = "batocera-gow-full-experiment:" + source.tag
        sha256 = build_text(stock_base.get("input_sha256"))
        labels = {
            "org.opencontainers.image.source": SOURCE_URL,
            "org.opencontainers.image.revision": source.revision,
            "org.opencontainers.image.version": self.selection.release,
            "io.gow.full-x86.cpu-variant": self.selection.cpu_variant,
            "io.gow.full-x86.display-backend": self.selection.display_backend,
            "io.gow.full-x86.input.sha256": sha256,
            "io.gow.full-x86.input.md5": build_text(release.get("compressed_md5")),
            "io.gow.full-x86.experimental": "true",
            "io.gow.full-x86.source.kind": source.kind,
            "io.gow.full-x86.build-id": source.build_id,
            INTEGRATION_MANIFEST_LABEL: staging.integration_manifest_label(
                self, runtime
            ),
        }
        self.stage = "image-load"
        packager = ImagePackager(docker=self.docker, root=self.root, env=self.env)
        prefix = list(base_ids)
        previous = dependency_build.dependency_selection(self)
        if (
            previous.get("dependency_layer")
            == added_layers[0].relative_to(self.root).as_posix()
        ):
            prefix.append(build_text(previous.get("dependency_diff_id")))
            if (
                previous.get("compiled_layer")
                == added_layers[1].relative_to(self.root).as_posix()
            ):
                prefix.append(build_text(previous.get("compiled_diff_id")))
        loaded = packager.load_layers(
            layers=[*base_layers, *added_layers],
            tag=candidate,
            labels=labels,
            verified_prefix=prefix,
        )
        self.stage = "verification"
        actual = packager.verify_loaded(loaded, labels)
        preservation = verification.verify_composition(
            build=self,
            verified=VerifiedImage(loaded=loaded, actual=actual),
            source=source,
            base=stock_base,
            added_layers=added_layers,
            base_share_layer=base_layers[-1],
        )
        artifact = added_layers[-1]
        self.stage = "promotion"
        image_id = self._tag_image(
            loaded.image_id,
            local,
            lifecycle.output / "build-manifest.json",
        )
        manifest: dict[str, object] = {
            "schema": BUILD_MANIFEST_SCHEMA,
            "build_id": source.build_id,
            "status": "success",
            "adapter_revision": source.revision,
            **self.selection.record(),
            "upstream_revision": release.get("upstream_revision"),
            "input_md5": release["compressed_md5"],
            "input_sha256": sha256,
            "local_image": local,
            "image_id": image_id,
            "inventory_verified": True,
            "builder_base": base,
            "source_kind": source.kind,
            "preservation": preservation,
            "artifact": {
                "path": artifact.relative_to(self.root).as_posix(),
                "format": "additive-project-layer-tar",
            },
            "base": stock_base,
            "composition": {
                "layers": list(loaded.layers),
                "archives": [
                    path.relative_to(self.root).as_posix()
                    for path in [*base_layers, *added_layers]
                ],
                "dependency_layer": added_layers[0].relative_to(self.root).as_posix(),
                "compiled_layer": added_layers[1].relative_to(self.root).as_posix(),
            },
        }
        dependencies = {
            "schema": 1,
            "selection": self.selection.record(),
            "toolchain": read_object(self.output / "builder-manifest.json"),
            **read_object(self.output / "bridge-manifest.json"),
            "runtime": runtime.relative_to(self.root).as_posix(),
            "dependency_layer": added_layers[0].relative_to(self.root).as_posix(),
            "compiled_layer": added_layers[1].relative_to(self.root).as_posix(),
            "dependency_diff_id": loaded.layers[-3],
            "compiled_diff_id": loaded.layers[-2],
            "compiled_inputs": [
                entry.destination.as_posix() for entry in staging.stable_inputs(self)
            ],
        }
        self._promote(
            lifecycle=lifecycle,
            manifest=manifest,
            dependencies=dependencies,
            local=local,
        )
        self.stage = "complete"
        return local

    def _promote(
        self,
        *,
        lifecycle: OutputRetention,
        manifest: dict[str, object],
        dependencies: dict[str, object],
        local: str,
    ) -> None:
        """Publish dependent metadata without relabeling a durable selection."""
        self.save("dependency-selection.json", dependencies)
        try:
            lifecycle.promotion.promote(self.output, manifest)
        except CommittedPromotionError as error:
            raise PromotedBuildError(local) from error
        try:
            selected_dependencies = self.paths.assert_local(
                "output/gow-full-x86/dependencies/" + self.selection.profile + ".json"
            )
            selected_dependencies.parent.mkdir(mode=0o700, exist_ok=True)
            atomic_record(selected_dependencies, dependencies)
        except (OSError, ValueError) as error:
            raise PromotedBuildError(local) from error

    def _tag_image(self, image: str, local: str, previous: Path) -> str:
        """Protect an existing immutable attempt tag before changing selection."""
        if previous.exists():
            old = build_record(json.loads(previous.read_text(encoding="utf-8")))
            if old.get("local_image") == local and old.get("image_id") != image:
                message = "Immutable local build tag already identifies another image"
                raise BuildError(message)
        existing = self.run(
            [
                *self.docker,
                "image",
                "ls",
                "--quiet",
                "--no-trunc",
                "--filter",
                "reference=" + local,
            ],
            capture=True,
        ).strip()
        if existing:
            identity = self.run(
                [*self.docker, "image", "inspect", "--format", "{{.Id}}", local],
                capture=True,
            ).strip()
            if identity != image:
                message = "Immutable local build tag already identifies another image"
                raise BuildError(message)
        self.run([*self.docker, "tag", image, local])
        promoted = self.run(
            [*self.docker, "image", "inspect", "--format", "{{.Id}}", local],
            capture=True,
        ).strip()
        if promoted != image:
            message = "Promoted image differs from stock-verified immutable image"
            raise BuildError(message)
        return promoted
