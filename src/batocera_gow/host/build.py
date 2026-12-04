"""Build complete pinned userspace with fresh attempts and immutable images."""

import argparse
import hashlib
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.builder.assemble import assemble_in_builder
from batocera_gow.builder.inventory import verify_image
from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.host.image import ImagePackager
from batocera_gow.host.output_retention import OutputRetention, atomic_record
from batocera_gow.host.remote_payload.contracts import SOURCE_URL
from batocera_gow.host.settings import HostSettings
from batocera_gow.provenance import (
    BUILD_MANIFEST_SCHEMA,
    PRESERVATION_SCHEMA,
    project_mounts,
)
from batocera_gow.runtime.selection import ImageSelection, profile_selection


class BuildError(RuntimeError):
    """An operator-actionable refusal whose message contains no private inputs."""


class PromotedBuildError(BuildError):
    """A usable image was selected, but output retention could not finish."""

    def __init__(self, local: str) -> None:
        """Retain the usable image reference without exposing filesystem errors."""
        super().__init__(
            "Image verified and promoted as " + local + "; "
            "output retention/reporting incomplete. "
            "The durable build selection remains usable; "
            "retention-report.json and availability records may be stale."
        )


def _record(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "Expected a JSON object with text keys"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def _text(value: object) -> str:
    if not isinstance(value, str) or not value:
        message = "Required build resource metadata is missing or invalid"
        raise ValueError(message)
    return value


@dataclass(frozen=True)
class BuildSource:
    """Describe the source mode separately from one unique build attempt."""

    kind: str
    revision: str
    tag: str
    build_id: str


class Build:
    """Own a local build attempt, borrowing explicitly configured process settings."""

    def __init__(  # noqa: PLR0913 - Source authorization, profile and cached input are independent.
        self,
        paths: ProjectPaths,
        docker: list[str],
        environment: Mapping[str, str],
        *,
        working_tree: bool = False,
        profile: str = "batocera-v43.1-generic",
        input_image: Path | None = None,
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

    def download(self, release: dict[str, object]) -> tuple[Path, str]:
        """Reuse verified input or finish its owned partial download."""
        url = _text(release.get("image_url"))
        name = url.rsplit("/", 1)[-1]
        path = self.paths.assert_local(self.input_image or ("cache/" + name))
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(path.suffix + ".partial")
        checked = path if path.exists() else partial
        if self.input_image is not None and not path.is_file():
            message = "Explicit compressed input is missing"
            raise BuildError(message)
        if not path.exists():
            self.run(
                [
                    "curl",
                    "--fail",
                    "--location",
                    "--retry",
                    "3",
                    "--continue-at",
                    "-",
                    "--output",
                    partial,
                    url,
                ]
            )
        # The publisher supplies MD5 as corruption detection, not authentication.
        md5 = hashlib.md5(usedforsecurity=False)
        sha256 = hashlib.sha256()
        with checked.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                md5.update(block)
                sha256.update(block)
        if md5.hexdigest() != release.get("compressed_md5") or (
            release.get("compressed_sha256") is not None
            and sha256.hexdigest() != release["compressed_sha256"]
        ):
            message = "Official compressed input checksum mismatch"
            raise BuildError(message)
        if checked != path:
            checked.replace(path)
        return path, sha256.hexdigest()

    def bridge(self) -> int:
        """Build and inventory the selected pinned x86_64 Nix runtime closure."""
        expression = (
            "{ bridgePath, displayBackend }: "
            "let b = import (builtins.toPath bridgePath) "
            "{ inherit displayBackend; }; "
            "in builtins.mapAttrs (_: p: p.outPath) b"
        )
        raw: object = json.loads(
            self.run(
                [
                    "nix-instantiate",
                    "--eval",
                    "--strict",
                    "--json",
                    "--expr",
                    expression,
                    "--argstr",
                    "bridgePath",
                    self.assets / "bridge.nix",
                    "--argstr",
                    "displayBackend",
                    self.selection.display_backend,
                ],
                capture=True,
            )
        )
        outputs = {name: _text(value) for name, value in _record(raw).items()}
        for attribute in outputs:
            self.run(
                [
                    "nix-build",
                    self.assets / "bridge.nix",
                    "-A",
                    attribute,
                    "--no-out-link",
                    "--argstr",
                    "displayBackend",
                    self.selection.display_backend,
                ]
            )
        requisites = sorted(
            set(
                self.run(
                    ["nix-store", "--query", "--requisites", *outputs.values()],
                    capture=True,
                ).splitlines()
            )
        )
        sizes: object = json.loads(
            self.run(
                [
                    "nix",
                    "--extra-experimental-features",
                    "nix-command",
                    "path-info",
                    "--json",
                    *requisites,
                ],
                capture=True,
            )
        )
        values = list(_record(sizes).values()) if isinstance(sizes, dict) else sizes
        if not isinstance(values, list):
            message = "Nix closure size inventory is invalid"
            raise BuildError(message)
        closure_bytes = 0
        for value in values:
            size = _record(value).get("narSize")
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                message = "Nix closure size is invalid"
                raise ValueError(message)
            closure_bytes += size
        archive = self.output / "bridge.tar"
        self.run(
            [
                "tar",
                "--numeric-owner",
                "--acls",
                "--xattrs",
                "-cpf",
                archive,
                "-C",
                "/",
                *[path.lstrip("/") for path in requisites],
            ]
        )
        bridge_env = {
            "GOW_SETPRIV": _text(outputs.get("util-linux")) + "/bin/setpriv",
        }
        if self.selection.display_backend == "xwayland-openbox":
            bridge_env.update(
                GOW_XWAYLAND=_text(outputs.get("xwayland")) + "/bin/Xwayland",
                GOW_XAUTH=_text(outputs.get("xauth")) + "/bin/xauth",
                GOW_MESA_DRIVERS=_text(outputs.get("mesa")) + "/lib/dri",
            )
        self.save("image-selection.json", self.selection.record())
        (self.output / "bridge.env").write_text(
            "".join(
                f"export {key}={shlex.quote(value)}\n"
                for key, value in bridge_env.items()
            ),
            encoding="utf-8",
        )
        self.save(
            "bridge-manifest.json",
            {
                "outputs": outputs,
                "closure_bytes": closure_bytes,
                "selection": self.selection.record(),
            },
        )
        return closure_bytes

    def builder(self) -> tuple[str, str]:
        """Provision the stock-aligned project interpreter before networkless work."""
        self.run([*self.docker, "pull", "debian:trixie"])
        raw: object = json.loads(
            self.run([*self.docker, "image", "inspect", "debian:trixie"], capture=True)
        )
        if not isinstance(raw, list) or len(raw) != 1:
            message = "Cannot identify the builder base image"
            raise ValueError(message)
        digests = _record(raw[0]).get("RepoDigests")
        if not isinstance(digests, list) or not digests:
            message = "Builder base lacks immutable provenance"
            raise ValueError(message)
        base = _text(digests[0])
        builder = "batocera-gow-full-experiment-builder:trixie"
        self.run(
            [
                *self.docker,
                "build",
                "--build-arg",
                "DEBIAN_BASE=" + base,
                "-t",
                builder,
                "-f",
                self.assets / "builder.Dockerfile",
                self.root,
            ]
        )
        packages = self.run(
            [
                *self.docker,
                "run",
                "--rm",
                "--network=none",
                "--entrypoint",
                "dpkg-query",
                builder,
                "-W",
                "-f=${Package}\t${Version}\n",
            ],
            capture=True,
        )
        interpreter = self.run(
            [
                *self.docker,
                "run",
                "--rm",
                "--network=none",
                "--entrypoint",
                "/opt/batocera-gow/bin/python",
                builder,
                "-I",
                "-c",
                "import sys; print(sys.version)",
            ],
            capture=True,
        ).strip()
        self.save(
            "builder-manifest.json",
            {"base": base, "packages": packages, "project_python": interpreter},
        )
        return builder, base

    def assemble(self, image: Path, builder: str, closure_bytes: int) -> Path:
        """Assemble complete stock input, cleaning only fresh failed owned staging."""
        assembly = self.paths.assert_local(
            self.output / ("assembly-" + uuid.uuid4().hex)
        )
        assembly.mkdir()
        try:
            assemble_in_builder(
                image,
                assembly,
                builder,
                closure_bytes,
                project_root=self.root,
                docker=self.docker,
                profile=self.selection.profile,
            )
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError):
            if not (
                assembly / "assembly-manifest.json"
            ).exists() and not OutputRetention(
                self.root, self.docker, self.env
            ).references.protected([assembly]):
                self.run(
                    [
                        *self.docker,
                        "run",
                        "--rm",
                        "--network=none",
                        *project_mounts(self.root),
                        "--mount",
                        f"type=bind,src={assembly},dst=/work",
                        builder,
                        "--project-root",
                        "/project",
                        "cleanup",
                        "--output",
                        "/work",
                        "--inside",
                    ]
                )
            raise
        return assembly

    def stage_runtime(self) -> Path:
        """Stage runtime modules, assets and license, never host dependencies."""
        runtime = self.paths.assert_local(self.output / "runtime")
        if runtime.exists():
            shutil.rmtree(runtime)
        shutil.copytree(self.assets / "runtime", runtime)
        package = runtime / "batocera_gow"
        package.mkdir()
        shutil.copyfile(
            self.root / "src/batocera_gow/__init__.py", package / "__init__.py"
        )
        shutil.copytree(
            self.root / "src/batocera_gow/runtime",
            package / "runtime",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        for path in (self.root / "tests/assets/input").iterdir():
            if path.is_file():
                shutil.copyfile(path, runtime / path.name)
        shutil.copyfile(self.root / "LICENSE", runtime / "LICENSE")
        if self.selection.display_backend == "stock-labwc":
            shutil.copytree(
                self.assets / "native-parent-input",
                runtime / "native-parent-input",
            )
        shutil.copyfile(self.output / "bridge.env", runtime / "bridge.env")
        self.save("image-selection.json", self.selection.record())
        shutil.copyfile(
            self.output / "image-selection.json", runtime / "image-selection.json"
        )
        # This public immutable selection is also consumed after privilege drop.
        (runtime / "image-selection.json").chmod(0o644)
        return runtime

    def package(
        self, assembly: Path, runtime: Path, builder: str, source: BuildSource
    ) -> Path:
        """Run installed packaging with explicitly declared read-only input binds."""
        packaging = self.paths.assert_local(self.output / ("packaging-" + source.tag))
        self.run(
            [
                sys.executable,
                "-m",
                "batocera_gow.builder.assemble",
                "--project-root",
                self.root,
                "--docker",
                shlex.join(self.docker),
                "package",
                "--stock-root",
                assembly / "stock-root.tar",
                "--reference",
                self.output / "stock-manifest.json",
                "--bridge",
                self.output / "bridge.tar",
                "--runtime",
                runtime,
                "--seed",
                assembly / "stock-share.tar",
                "--output",
                packaging,
                "--builder",
                builder,
            ]
        )
        return packaging

    def execute(self) -> str:
        """Preserve last-good evidence through every replacement failure."""
        lifecycle = OutputRetention(self.root, self.docker, self.env)
        with lifecycle.locked():
            lifecycle.preserve_previous()
            canonical = self.output
            attempt = lifecycle.attempt()
            self.output = attempt
            try:
                local = self._execute(lifecycle)
            except BaseException as error:
                # Diagnostics intentionally omit raw argv and environment.
                try:
                    self.save(
                        "failure.json",
                        {
                            "status": "failed",
                            "stage": self.stage,
                            "error": type(error).__name__,
                        },
                    )
                    staged_record = attempt / "build-manifest.json"
                    if staged_record.exists():
                        failed = _record(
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

    def release_input(self) -> dict[str, object]:
        """Resolve selected input without inventing an upstream binary revision."""
        release_path = self.assets / (
            "release.json"
            if self.selection.profile == "batocera-v43.1-generic"
            else "release-v44-v3.json"
        )
        raw: object = json.loads(release_path.read_text(encoding="utf-8"))
        release = _record(raw)
        if ImageSelection.from_record(release) != self.selection:
            message = "Official input and selected profile disagree"
            raise BuildError(message)
        return release

    def _execute(self, lifecycle: OutputRetention) -> str:
        """Run one fresh attempt; only the final atomic record changes selection."""
        self.stage = "inputs"
        source = self.source_identity()
        release = self.release_input()
        image, sha256 = self.download(release)
        closure_bytes = self.bridge()
        builder, base = self.builder()
        lifecycle.builder = builder
        self.stage = "assembly"
        assembly = self.assemble(image, builder, closure_bytes)
        shutil.copyfile(
            assembly / "stock-manifest.json", self.output / "stock-manifest.json"
        )
        runtime = self.stage_runtime()
        # Each attempt stages current source once. The immutable image, not a
        # later checkout state, identifies its eventual verification result.
        self.stage = "packaging"
        packaging = self.package(assembly, runtime, builder, source)
        candidate = "batocera-gow-full-experiment-candidate:" + source.tag
        local = "batocera-gow-full-experiment:" + source.tag
        labels = {
            "org.opencontainers.image.source": SOURCE_URL,
            "org.opencontainers.image.revision": source.revision,
            "org.opencontainers.image.version": self.selection.release,
            "io.gow.full-x86.cpu-variant": self.selection.cpu_variant,
            "io.gow.full-x86.display-backend": self.selection.display_backend,
            "io.gow.full-x86.input.sha256": sha256,
            "io.gow.full-x86.input.md5": _text(release.get("compressed_md5")),
            "io.gow.full-x86.experimental": "true",
            "io.gow.full-x86.source.kind": source.kind,
            "io.gow.full-x86.build-id": source.build_id,
        }
        self.stage = "image-load"
        loaded = ImagePackager(self.docker, self.root, self.env).load(
            packaging / "final-root.tar", candidate, labels
        )
        loaded_image = loaded.image_id
        self.stage = "verification"
        preservation = self._verify_image(
            loaded_image, builder, source, stock_root=assembly / "stock-root.tar"
        )
        lifecycle.retire_intermediates(self.output)
        artifact = packaging / "final-root.tar"
        self.stage = "promotion"
        image_id = self._tag_image(
            loaded_image,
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
                "format": "rootfs-layer-tar",
            },
        }
        lifecycle.promote(self.output, manifest)
        self.stage = "complete"
        return local

    def _verify_image(
        self,
        loaded_image: str,
        builder: str,
        source: BuildSource,
        *,
        stock_root: Path,
    ) -> dict[str, object]:
        """Bind saved-image byte and metadata comparison to this immutable image."""
        verification = Path(tempfile.mkdtemp(prefix="verification-", dir=self.output))
        preservation = verify_image(
            self.output / "stock-manifest.json",
            loaded_image,
            builder,
            verification,
            project_root=self.root,
            docker=self.docker,
            stock_root=stock_root,
            stock_share=stock_root.with_name("stock-share.tar"),
        )
        inventory_report = verification / "inventory-verification.json"
        inventory_result = _record(
            json.loads(inventory_report.read_text(encoding="utf-8"))
        )
        if preservation.get("image") != loaded_image or inventory_result != {
            key: value for key, value in preservation.items() if key != "image"
        }:
            message = "Saved-image preservation report changed before promotion"
            raise BuildError(message)
        return {
            "schema": PRESERVATION_SCHEMA,
            "image": loaded_image,
            "build_id": source.build_id,
            "stock": "stock-manifest.json",
            "report": inventory_report.relative_to(self.output).as_posix(),
            "result": inventory_result,
        }

    def _tag_image(self, image: str, local: str, previous: Path) -> str:
        """Protect an existing immutable attempt tag before changing selection."""
        if previous.exists():
            old = _record(json.loads(previous.read_text(encoding="utf-8")))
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


def main(argv: Sequence[str] | None = None) -> int:
    """Resolve command settings once and report nonsecret build failures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--profile",
        choices=("batocera-v43.1-generic", "batocera-v44-v3"),
        default="batocera-v43.1-generic",
    )
    parser.add_argument("--input-image", type=Path)
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help=(
            "Build current declared inputs locally, without Git mutation or publication"
        ),
    )
    arguments = parser.parse_args(argv)
    try:
        settings = HostSettings.resolve(env_file=arguments.env_file)
        paths = ProjectPaths(arguments.project_root)
        environment = isolated_environment(paths, settings.values)
        Path(environment["TMPDIR"]).mkdir(parents=True, exist_ok=True)
        Path(environment["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)
        local = Build(
            paths,
            docker_command(settings.values),
            environment,
            working_tree=arguments.working_tree,
            profile=arguments.profile,
            input_image=arguments.input_image,
        ).execute()
    except PromotedBuildError as error:
        sys.stderr.write(str(error) + "\n")
        return 1
    except BuildError as error:
        sys.stderr.write(f"Build refused: {error}\n")
        return 1
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError):
        sys.stderr.write(
            "Build refused: check declared inputs, configured resources "
            "and local build prerequisites\n"
        )
        return 1
    sys.stdout.write("Complete stock inventory verified. Built " + local + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
