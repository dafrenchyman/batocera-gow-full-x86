"""Build complete pinned userspace with fresh attempts and immutable images."""

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from batocera_gow.builder.assemble import (
    STOCK_BASE_FORMAT,
    STOCK_EXTRACTION_SCHEMA,
    assemble_in_builder,
    stock_base_layers,
)
from batocera_gow.builder.inventory import (
    INVENTORY_SCHEMA,
    STOCK_LAYER_BYTES,
    admit_additive_layers,
    integer,
    read_object,
    read_snapshot,
    validate_tar,
)
from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.host.image import ImagePackager, LoadedImage
from batocera_gow.host.native_delivery import local_storage_admission
from batocera_gow.host.native_remote import admit_storage, storage_observation
from batocera_gow.host.output_retention import (
    CommittedPromotionError,
    OutputRetention,
    atomic_record,
)
from batocera_gow.host.remote_payload.contracts import SOURCE_URL
from batocera_gow.host.runtime_inputs import (
    RuntimeInput,
    compiled_inputs,
    read_input,
    runtime_inputs,
    stage_project_inputs,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.windows_support import (
    admit_windows_support_export,
    stage_windows_support,
)
from batocera_gow.provenance import (
    BUILD_MANIFEST_SCHEMA,
    PRESERVATION_SCHEMA,
    project_mounts,
)
from batocera_gow.runtime.integration_cases import INTEGRATION_MANIFEST_LABEL
from batocera_gow.runtime.selection import ImageSelection, profile_selection

if TYPE_CHECKING:
    import http.client

_FAILURE_MESSAGE_LIMIT = 65536


class BuildError(RuntimeError):
    """An operator-actionable refusal whose message contains no private inputs."""


class _StockInputProtocols(urllib.request.BaseHandler):
    """Restrict every opener dispatch, including redirects, to HTTP(S)."""

    def default_open(self, request: urllib.request.Request) -> None:
        """Refuse before urllib can dispatch to FTP, files or other handlers."""
        if request.type not in ("http", "https"):
            message = "Stock input requires an HTTP(S) official download URL"
            raise BuildError(message)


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


@dataclass(frozen=True)
class _VerifiedImage:
    """Bind a loaded intrinsic identity to its successful daemon inspection."""

    loaded: LoadedImage
    actual: dict[str, object]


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

    def download(
        self, release: dict[str, object], *, stock_base: bool = False
    ) -> tuple[Path, str]:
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
            if stock_base:
                self._download_stock_input(url=url, partial=partial)
            else:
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

    def _download_stock_input(self, *, url: str, partial: Path) -> None:
        """Admit and enforce finite new cache bytes; never truncate a prior partial."""
        # default_open runs before protocol handlers on initial and redirected
        # requests. urllib's stock redirect policy also allows FTP.
        opener = urllib.request.build_opener(_StockInputProtocols())
        request = urllib.request.Request(url, method="HEAD")  # noqa: S310 - The opener checks every protocol dispatch.
        response: http.client.HTTPResponse
        try:
            with opener.open(request, timeout=15) as response:
                raw_length = response.headers.get("Content-Length", "")
        except urllib.error.HTTPError as error:
            # HTTPError also owns the rejected response stream.
            error.close()
            raise
        if not raw_length.isdecimal() or int(raw_length) <= 0:
            message = (
                "Stock input download length is unknown; use --input-image "
                "with an existing verified input"
            )
            raise BuildError(message)
        limit = int(raw_length)
        observations = {
            "cache": storage_observation(partial.parent),
            "project": storage_observation(self.output),
        }
        phases = {
            "download": {
                "cache": {"bytes": limit, "inodes": 1},
                "project": {"bytes": 65536, "inodes": 1},
            }
        }
        admitted = admit_storage(observations, phases)
        self.save(
            "stock-input-storage-admission.json",
            {
                "observations": observations,
                "phases": phases,
                "admission": admitted,
            },
        )
        # Exclusive creation retains every prior partial for explicit recovery.
        # HTTP length is an admission input, not the write ceiling itself.
        try:
            with (
                partial.open("xb") as destination,
                opener.open(url, timeout=15) as response,
            ):
                written = 0
                while chunk := response.read(min(1024**2, limit - written + 1)):
                    if len(chunk) > limit - written:
                        message = (
                            "Stock input exceeded its admitted compressed-byte bound"
                        )
                        raise BuildError(message)
                    destination.write(chunk)
                    written += len(chunk)
                if written != limit:
                    message = (
                        "Stock input ended before its admitted compressed-byte bound"
                    )
                    raise BuildError(message)
        except urllib.error.HTTPError as error:
            error.close()
            raise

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
        # Nix output/requisite paths are actual producer identities. A project
        # edit cannot invalidate this closure, and no project fingerprint exists.
        previous = self.dependency_selection()
        reusable = (
            previous.get("outputs") == outputs
            and previous.get("requisites") == requisites
        )
        dependency = previous.get("dependency_layer")
        closure_inodes = previous.get("closure_inodes") if reusable else None
        if type(closure_inodes) is not int or closure_inodes < 0:
            closure_inodes = self._closure_inodes(requisites)
        allocation = (closure_bytes + closure_inodes * 8192) * 6 + 1024**3
        self._base_storage_admission(
            {
                "dependency-export": {
                    "state": {
                        "bytes": 1024**3 if reusable else allocation,
                        "inodes": closure_inodes * 4 + 10000,
                    },
                }
            },
            name="dependency-storage-admission.json",
        )
        if reusable and isinstance(dependency, str):
            layer = self.paths.assert_local(dependency)
            if layer.is_symlink() or not layer.is_file():
                message = "Selected dependency archive is unavailable"
                raise BuildError(message)
            self.save("dependency-reuse.json", {"dependency_layer": dependency})
        else:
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
                "requisites": requisites,
                "closure_inodes": closure_inodes,
                "selection": self.selection.record(),
            },
        )
        return closure_bytes

    @staticmethod
    def _closure_inodes(requisites: Sequence[str]) -> int:
        """Count selected dependency nodes only when prior facts cannot apply."""

        def failed_walk(error: OSError) -> None:
            raise error

        inodes = 0
        for requisite in requisites:
            path = Path(requisite)
            path.lstat()
            inodes += 1
            if path.is_dir() and not path.is_symlink():
                for _directory, directories, files in os.walk(
                    path, onerror=failed_walk
                ):
                    inodes += len(directories) + len(files)
        return inodes

    def builder(self) -> tuple[str, str]:
        """Provision the stock-aligned project interpreter before networkless work."""
        if self.provisioned_builder is not None:
            builder = self.provisioned_builder
            if re.fullmatch(r"sha256:[0-9a-f]{64}", builder) is None:
                message = "Provisioned builder must be an exact local image ID"
                raise BuildError(message)
            raw: object = json.loads(
                self.run(
                    [*self.docker, "image", "inspect", builder],
                    capture=True,
                )
            )
            if (
                not isinstance(raw, list)
                or len(raw) != 1
                or _record(raw[0]).get("Id") != builder
            ):
                message = "Provisioned builder image is unavailable"
                raise BuildError(message)
            base = builder
        else:
            self.run([*self.docker, "pull", "debian:trixie"])
            raw = json.loads(
                self.run(
                    [*self.docker, "image", "inspect", "debian:trixie"],
                    capture=True,
                )
            )
            if not isinstance(raw, list) or len(raw) != 1:
                message = "Cannot identify the builder base image"
                raise BuildError(message)
            digests = _record(raw[0]).get("RepoDigests")
            if not isinstance(digests, list) or not digests:
                message = "Builder base lacks immutable provenance"
                raise BuildError(message)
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
                environment=self.env,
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
                        "--env",
                        "PYTHONPATH=/project/src",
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
        stage_project_inputs(
            root=self.root, destination=runtime, selection=self.selection
        )
        shutil.copyfile(self.output / "bridge.env", runtime / "bridge.env")
        self.save("image-selection.json", self.selection.record())
        shutil.copyfile(
            self.output / "image-selection.json", runtime / "image-selection.json"
        )
        # This public immutable selection is also consumed after privilege drop.
        (runtime / "image-selection.json").chmod(0o644)
        sys.stdout.write(
            "Project source capture complete: " + self.selection.profile + "\n"
        )
        sys.stdout.flush()
        return runtime

    def dependency_selection(self) -> dict[str, object]:
        """Read the selected producer outputs, never search for a newest cache."""
        path = self.paths.assert_local(
            "output/gow-full-x86/dependencies/" + self.selection.profile + ".json"
        )
        if not path.exists():
            return {}
        record = read_object(path)
        if (
            record.get("selection") != self.selection.record()
            or record.get("schema") != 1
        ):
            message = "Dependency selection is incompatible"
            raise BuildError(message)
        return record

    def stable_inputs(self) -> tuple[RuntimeInput, ...]:
        """Derive complete stable-layer inputs from the shared source manifest."""
        entries = {
            entry.destination: entry
            for entry in compiled_inputs(self.root, self.selection)
        }
        for entry in runtime_inputs(self.root, self.selection):
            if entry.destination.parts[0] in ("native-parent-input", "parent-input"):
                entries[entry.destination] = entry
        return tuple(entries[key] for key in sorted(entries))

    def reusable_compiled(self) -> Path | None:
        """Reuse support only for unchanged declared compiler inputs and toolchain."""
        previous = self.dependency_selection()
        toolchain = read_object(self.output / "builder-manifest.json")
        if previous.get("toolchain") != toolchain:
            return None
        inputs = self.stable_inputs()
        expected = [entry.destination.as_posix() for entry in inputs]
        if previous.get("compiled_inputs") != expected:
            return None
        stage = previous.get("runtime")
        layer = previous.get("compiled_layer")
        if not isinstance(stage, str) or not isinstance(layer, str):
            message = "Compiled producer selection is incomplete"
            raise BuildError(message)
        prior_runtime = self.paths.assert_local(stage)
        for entry in inputs:
            prior = prior_runtime / entry.destination
            if read_input(entry.source) != read_input(prior):
                return None
        archive = self.paths.assert_local(layer)
        if archive.is_symlink() or not archive.is_file():
            message = "Selected compiled support archive is unavailable"
            raise BuildError(message)
        return archive

    def package(
        self, base_share_layer: Path, runtime: Path, builder: str, source: BuildSource
    ) -> Path:
        """Construct only dependency, compiled support and changing project layers."""
        compiled = self.reusable_compiled()
        if compiled is not None:
            previous = self.dependency_selection()
            prior_runtime = self.paths.assert_local(_text(previous.get("runtime")))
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
            "batocera_gow.builder.assemble",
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
                    self.paths.assert_local(_text(reuse.get("dependency_layer"))),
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
            lifecycle.preserve_previous()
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

    def verified_stock_base(
        self, release: dict[str, object]
    ) -> dict[str, object] | None:
        """Reuse proof only for this exact official input, format and resident OCI.

        Derived builds call this without reading/extracting official image bytes.
        Missing or changed selection/format requires explicit base creation.
        Corrupt evidence or an unavailable exact image refuses, never retries.
        """
        directory = self.paths.assert_local(
            "output/gow-full-x86/stock-bases/" + self.selection.profile
        )
        selected = directory / "base-selection.json"
        if not selected.exists():
            return None
        record = _record(json.loads(selected.read_text(encoding="utf-8")))
        expected = {
            "schema": 1,
            "role": "stock-base",
            "assembly_format": STOCK_BASE_FORMAT,
            "inventory_schema": INVENTORY_SCHEMA,
            "selection": self.selection.record(),
            "input_md5": release["compressed_md5"],
            "input_sha256": release["compressed_sha256"],
        }
        if any(record.get(key) != value for key, value in expected.items()):
            return None
        image = _text(record.get("image_id"))
        proof_path = self.paths.assert_local(_text(record.get("verification")))
        proof = _record(json.loads(proof_path.read_text(encoding="utf-8")))
        if (
            proof.get("image") != image
            or proof.get("layers") != record.get("layers")
            or proof.get("share_verified") is not True
        ):
            message = "Stock base verification does not identify the selected base"
            raise BuildError(message)
        raw: object = json.loads(
            self.run(
                [*self.docker, "image", "inspect", image],
                capture=True,
            )
        )
        if not isinstance(raw, list) or len(raw) != 1:
            message = "Exact verified stock base is unavailable"
            raise BuildError(message)
        actual = _record(raw[0])
        labels = _record(_record(actual.get("Config")).get("Labels"))
        if (
            actual.get("Id") != image
            or _record(actual.get("RootFS")).get("Layers") != record.get("layers")
            or labels.get("io.gow.full-x86.role") != "stock-base"
            or labels.get("io.gow.full-x86.base-format") != str(STOCK_BASE_FORMAT)
            or labels.get("io.gow.full-x86.input.sha256")
            != release["compressed_sha256"]
        ):
            message = (
                "Resident stock base differs from exact verified configuration/layers"
            )
            raise BuildError(message)
        return record

    def _retained_stock_owner(self, assembly: Path) -> Path:
        """Restrict recovery to canonical owned generations and regular references."""
        candidate = assembly if assembly.is_absolute() else self.root / assembly
        if candidate != candidate.resolve(strict=True) or not candidate.is_dir():
            message = "Retained stock assembly must be a canonical directory"
            raise BuildError(message)
        relative = candidate.relative_to(self.output)
        parts = relative.parts
        owned = False
        match parts:
            case ("stock-bases", profile, generation, _) if (
                profile == self.selection.profile
                and re.fullmatch(r"build-[0-9a-f]{32}", generation)
            ):
                owned = True
            case (generation, _) if re.fullmatch(r"attempt-[0-9a-f]{32}", generation):
                marker = candidate.parent / ".build-owner.json"
                if marker.is_file() and not marker.is_symlink():
                    owned = _record(json.loads(marker.read_text(encoding="utf-8"))) == {
                        "schema": 1,
                        "owner": "batocera-gow-build",
                        "attempt": generation,
                    }
        if (
            not owned
            or re.fullmatch(r"assembly-[0-9a-f]{32}", candidate.name) is None
            or candidate.stat().st_uid != os.getuid()
        ):
            message = "Retained stock assembly has no supported output owner"
            raise BuildError(message)
        inputs = [
            candidate.parent / "image-selection.json",
            *(
                candidate / name
                for name in (
                    "assembly-manifest.json",
                    "stock-manifest.json",
                    "share-manifest.json",
                    "stock-root.tar",
                    "stock-share.tar",
                )
            ),
        ]
        if any(
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_uid not in (0, os.getuid())
            for path in inputs
        ):
            message = "Retained stock assembly references are incomplete"
            raise BuildError(message)
        return candidate

    def _retained_stock_assembly(
        self, assembly: Path, release: dict[str, object]
    ) -> Path:
        """Admit explicit complete extraction references, never prior base proof."""
        candidate = self._retained_stock_owner(assembly)
        selection = _record(
            json.loads(
                (candidate.parent / "image-selection.json").read_text(encoding="utf-8")
            )
        )
        manifest = _record(
            json.loads(
                (candidate / "assembly-manifest.json").read_text(encoding="utf-8")
            )
        )
        expected = {
            "input_md5": release["compressed_md5"],
            "input_sha256": release["compressed_sha256"],
            "upstream_revision": release.get("upstream_revision"),
            **{
                key: self.selection.record()[key]
                for key in ("release", "cpu_variant", "display_backend")
            },
        }
        if selection != self.selection.record() or any(
            manifest.get(key) != value for key, value in expected.items()
        ):
            message = "Retained stock assembly differs from the official input"
            raise BuildError(message)
        squashfs = _record(manifest.get("squashfs"))
        if manifest.get("schema") != STOCK_EXTRACTION_SCHEMA or set(squashfs) != {
            "batocera",
            "rufomaculata",
        }:
            message = "Retained stock extraction contract is incompatible"
            raise BuildError(message)
        for layer in squashfs.values():
            geometry = _record(layer)
            for field in ("bytes_used", "inode_count", "estimated_expanded_bytes"):
                value = geometry.get(field)
                if type(value) is not int or value <= 0:
                    message = "Retained stock extraction geometry is incomplete"
                    raise BuildError(message)
        self._retained_stock_archives(candidate, manifest)
        return candidate

    @staticmethod
    def _retained_stock_archives(candidate: Path, manifest: dict[str, object]) -> None:
        """Require complete compatible inventories and canonical archive members."""
        if any(
            (candidate / name).exists() or (candidate / name).is_symlink()
            for name in (
                "release.img",
                "fat",
                "root",
                "batocera",
                "rufomaculata",
                "share-inventory-root",
                "guestfs-cache",
                "tmp",
            )
        ):
            message = "Retained stock extraction is unfinished"
            raise BuildError(message)
        for stem in ("stock", "share"):
            snapshot = read_snapshot(candidate / (stem + "-manifest.json"))
            if snapshot["schema"] != INVENTORY_SCHEMA or "/" not in snapshot["entries"]:
                message = "Retained stock inventory is incompatible"
                raise BuildError(message)
            if stem == "stock" and manifest.get("stock_paths") != len(
                snapshot["entries"]
            ):
                message = "Retained stock inventory is incomplete"
                raise BuildError(message)
            archive = candidate / (
                "stock-root.tar" if stem == "stock" else "stock-share.tar"
            )
            try:
                validate_tar(archive)
                with tarfile.open(archive, "r:") as stream:
                    names = {
                        (
                            "/"
                            if member.name in (".", "./")
                            else "/"
                            + str(PurePosixPath(member.name)).removeprefix("./")
                        )
                        for member in stream
                    }
            except tarfile.TarError as error:
                message = "Retained stock archive is incomplete"
                raise BuildError(message) from error
            if names != snapshot["entries"].keys():
                message = "Retained stock archive and inventory disagree"
                raise BuildError(message)

    def stock_base(self, *, builder: str, assembly: Path | None = None) -> str:
        """Create or reuse a local verified base without Nix, registry or app effects.

        The explicitly provisioned builder must be an immutable local image ID.
        Existing conservative assembly and verification storage guards still
        apply. Failures retain owned artifacts and never change the selection.
        """
        if re.fullmatch(r"sha256:[0-9a-f]{64}", builder) is None:
            message = (
                "Stock base creation requires an exact provisioned local builder ID"
            )
            raise BuildError(message)
        lifecycle = OutputRetention(self.root, self.docker, self.env)
        with lifecycle.locked():
            release = self.release_input()
            image, sha256 = self.download(release, stock_base=True)
            retained = (
                self._retained_stock_assembly(assembly, release)
                if assembly is not None
                else None
            )
            reused = self.verified_stock_base(release)
            if reused is not None:
                return _text(reused.get("image_id"))
            directory = self.paths.assert_local(
                "output/gow-full-x86/stock-bases/" + self.selection.profile
            )
            directory.mkdir(parents=True, exist_ok=True)
            source = self.source_identity()
            build_id = source.build_id
            attempt = directory / ("build-" + build_id)
            attempt.mkdir()
            previous = self.output
            self.output = attempt
            try:
                self.save("image-selection.json", self.selection.record())
                self._base_storage_admission(
                    {
                        "assembly-preflight": {
                            role: {"bytes": 0, "inodes": 0}
                            for role in ("state", "docker", "image_store", "docker_tmp")
                        },
                    },
                    name="assembly-storage-admission.json",
                )
                if retained is None:
                    assembly = self.assemble(
                        image=image, builder=builder, closure_bytes=0
                    )
                else:
                    assembly = retained
                    self.save(
                        "assembly-recovery.json",
                        {
                            "assembly": assembly.relative_to(self.root).as_posix(),
                            "extraction_schema": STOCK_EXTRACTION_SCHEMA,
                            "input_sha256": sha256,
                            "assembly_format": STOCK_BASE_FORMAT,
                        },
                    )
                layers_directory = attempt / "layers"
                layers_directory.mkdir()
                layers = stock_base_layers(
                    stock_root=assembly / "stock-root.tar",
                    seed=assembly / "stock-share.tar",
                    output=layers_directory,
                )
                self._admit_base_storage(layers=layers, assembly=assembly)
                tag = "batocera-gow-stock-base:" + self.selection.immutable_tag(
                    build_id
                )
                labels = {
                    "org.opencontainers.image.source": SOURCE_URL,
                    "org.opencontainers.image.version": self.selection.release,
                    "io.gow.full-x86.role": "stock-base",
                    "io.gow.full-x86.base-format": str(STOCK_BASE_FORMAT),
                    "io.gow.full-x86.build-id": build_id,
                    "org.opencontainers.image.revision": source.revision,
                    "io.gow.full-x86.source.kind": source.kind,
                    "io.gow.full-x86.input.sha256": sha256,
                    "io.gow.full-x86.input.md5": _text(release.get("compressed_md5")),
                }
                loaded = ImagePackager(
                    docker=self.docker,
                    root=self.root,
                    env=self.env,
                ).load_layers(layers=layers, tag=tag, labels=labels, stock_base=True)
                verification = self._verify_stock_base(
                    loaded=loaded,
                    assembly=assembly,
                    builder=builder,
                    layers=layers,
                )
                record = {
                    "schema": 1,
                    "role": "stock-base",
                    "build_id": build_id,
                    "adapter_revision": source.revision,
                    "source_kind": source.kind,
                    "assembly_format": STOCK_BASE_FORMAT,
                    "inventory_schema": INVENTORY_SCHEMA,
                    "selection": self.selection.record(),
                    "input_md5": release["compressed_md5"],
                    "input_sha256": sha256,
                    "image_id": loaded.image_id,
                    "layers": list(loaded.layers),
                    "local_image": tag,
                    "builder": builder,
                    "verification": (verification / "inventory-verification.json")
                    .relative_to(self.root)
                    .as_posix(),
                    "assembly": (assembly / "assembly-manifest.json")
                    .relative_to(self.root)
                    .as_posix(),
                    "stock": (assembly / "stock-manifest.json")
                    .relative_to(self.root)
                    .as_posix(),
                    "share": (assembly / "share-manifest.json")
                    .relative_to(self.root)
                    .as_posix(),
                    "physical_layers": [
                        {
                            "path": layer.relative_to(self.root).as_posix(),
                            "bytes": layer.stat().st_size,
                        }
                        for layer in layers
                    ],
                    "physical_layer_limit_bytes": STOCK_LAYER_BYTES,
                }
                self.save("base-verification.json", record)
                atomic_record(directory / "base-selection.json", record)
                return loaded.image_id
            finally:
                self.output = previous

    def _base_storage_admission(
        self, phases: Mapping[str, object], *, name: str
    ) -> None:
        """Discover actual daemon consumers through the shared admission owner."""
        admitted = local_storage_admission(
            command=self.docker,
            state_root=self.output,
            phases=phases,
            environment=self.env,
            cwd=self.root,
        )
        self.save(name, {"phases": dict(phases), **admitted})

    def _admit_base_storage(
        self, *, layers: Sequence[Path], assembly: Path, loaded: bool = False
    ) -> None:
        """Admit coexistence and retain the prior floor on every real consumer."""
        payload = sum(layer.stat().st_size for layer in layers)
        stock_paths = _record(
            json.loads(
                (assembly / "assembly-manifest.json").read_text(encoding="utf-8")
            )
        ).get("stock_paths")
        if type(stock_paths) is not int or stock_paths <= 0:
            message = "Stock inode admission requires the complete assembly inventory"
            raise BuildError(message)
        share = _record(
            json.loads((assembly / "share-manifest.json").read_text(encoding="utf-8"))
        )
        share_paths = len(_record(share.get("entries")))
        if share_paths == 0 or not layers:
            message = "Complete SHARE and physical-layer inventory is unavailable"
            raise BuildError(message)
        copied_paths = stock_paths + share_paths
        # Snapshotters may retain a directory inode per physical layer.
        store_paths = stock_paths * len(layers) + share_paths
        # Match assembly's allowance for block rounding, directories and xattrs.
        unpacked_bytes = payload + copied_paths * 8192
        store_bytes = payload + store_paths * 8192
        # Saved archive, copied physical layers and unpacked stock coexist with
        # the loaded image and daemon import temporary. Existing allocations
        # and recovery images already reduce the observed available allowance.
        phases: dict[str, object] = {
            "load-save-verification": {
                "state": {
                    "bytes": payload * 2 + unpacked_bytes,
                    "inodes": copied_paths * 3 + len(layers),
                },
                "image_store": {
                    "bytes": 0 if loaded else store_bytes,
                    "inodes": 0 if loaded else store_paths,
                },
                "docker_tmp": {
                    "bytes": 0 if loaded else store_bytes,
                    "inodes": 0 if loaded else store_paths,
                },
                "docker": {"bytes": 1024**3, "inodes": 10000},
            },
        }
        # Keep the earlier five-payload + 1GiB and inode floor independently on
        # distinct filesystems without counting that floor four times on aliases.
        if not loaded:
            for role in ("state", "docker", "image_store", "docker_tmp"):
                phases["minimum-" + role] = {
                    role: {
                        "bytes": payload * 5 + 1024**3,
                        "inodes": stock_paths * 5 + 10000,
                    },
                }
        self._base_storage_admission(
            phases,
            name="verification-storage-admission.json"
            if loaded
            else "storage-admission.json",
        )

    def _verify_stock_base(
        self,
        *,
        loaded: LoadedImage,
        assembly: Path,
        builder: str,
        layers: Sequence[Path],
    ) -> Path:
        """Compare the actual loaded configuration/layers with original stock."""
        self._admit_base_storage(layers=layers, assembly=assembly, loaded=True)
        verification = self.output / "verification"
        verification.mkdir()
        saved = self.output / "image-save.tar"
        with saved.open("xb") as stream:
            subprocess.run(  # noqa: S603
                [*self.docker, "image", "save", loaded.image_id],
                cwd=self.root,
                env=self.env,
                stdout=stream,
                check=True,
            )
        command = [
            *self.docker,
            "run",
            "--rm",
            "--network=none",
            *project_mounts(self.root),
            "--mount",
            f"type=bind,src={self.output},dst=/base",
            "--mount",
            f"type=bind,src={assembly},dst=/assembly,readonly",
            "--env",
            "PYTHONPATH=/project/src",
            "--entrypoint",
            "/opt/batocera-gow/bin/python",
            builder,
            "-m",
            "batocera_gow.builder.inventory",
            "verify-base",
            "--archive",
            "/base/image-save.tar",
            "--stock-root",
            "/assembly/stock-root.tar",
            "--stock-share",
            "/assembly/stock-share.tar",
            "--reference",
            "/assembly/stock-manifest.json",
            "--share-reference",
            "/assembly/share-manifest.json",
            "--output",
            "/base/verification",
            "--expected-image",
            loaded.image_id,
            "--expected-layers",
            json.dumps(loaded.layers),
        ]
        self.run(command)
        proof = _record(
            json.loads(
                (verification / "inventory-verification.json").read_text(
                    encoding="utf-8"
                )
            )
        )
        if (
            proof.get("image") != loaded.image_id
            or proof.get("layers") != list(loaded.layers)
            or proof.get("share_verified") is not True
        ):
            message = "Loaded stock base verification is incomplete"
            raise BuildError(message)
        saved.unlink()
        return verification

    def _package_additions(
        self,
        *,
        base_share_layer: Path,
        source: BuildSource,
        lifecycle: OutputRetention,
    ) -> tuple[str, Path, list[Path]]:
        """Admit and construct dependencies, compiled support and project archives."""
        self.stage = "dependencies"
        closure_bytes = self.bridge()
        closure_nodes = read_object(self.output / "bridge-manifest.json").get(
            "closure_inodes"
        )
        if type(closure_nodes) is not int or closure_nodes < 0:
            message = "Dependency inode allocation is unavailable"
            raise BuildError(message)
        self._base_storage_admission(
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
        builder, base = self.builder()
        lifecycle.builder = builder
        self.stage = "runtime-staging"
        runtime = self.stage_runtime()
        self.stage = "packaging"
        packaging = self.package(
            base_share_layer=base_share_layer,
            runtime=runtime,
            builder=builder,
            source=source,
        )
        package = read_object(packaging / "package-manifest.json")
        added_layers = [
            self.paths.assert_local(packaging / _text(package.get(name)))
            for name in ("dependency_layer", "compiled_layer", "project_layer")
        ]
        return base, runtime, added_layers

    def _integration_manifest_label(self, runtime: Path) -> str:
        """Read revisions from the staged declarations shipped in this image."""
        # Ignore PYTHONPATH and site packages so another host install can't win.
        result = subprocess.run(  # noqa: S603 - trusted staged build inputs.
            [
                sys.executable,
                "-BES",
                "-m",
                "batocera_gow.runtime.integration_cases",
                self.selection.profile,
            ],
            cwd=runtime,
            env=self.env,
            capture_output=True,
            check=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()

    def _execute(self, lifecycle: OutputRetention) -> str:
        """Compose a normal image without extracting or exporting protected stock."""
        self.stage = "inputs"
        source = self.source_identity()
        release = self.release_input()
        stock_base = self.verified_stock_base(release)
        if stock_base is None:
            message = "Create the exact selected verified stock base before building"
            raise BuildError(message)
        base_layers, base_ids = self._selected_base_layers(stock_base)
        stock = self.paths.assert_local(_text(stock_base.get("stock")))
        shutil.copyfile(stock, self.output / "stock-manifest.json")
        self.save("base-selection.json", stock_base)
        self._base_storage_admission(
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
        self._admit_derived_storage(
            layers=[*base_layers, *added_layers],
            additions=added_layers,
            stock_paths=len(read_snapshot(stock)["entries"]),
            added_paths=integer(admitted.get("added_paths")),
        )
        candidate = "batocera-gow-full-experiment-candidate:" + source.tag
        local = "batocera-gow-full-experiment:" + source.tag
        sha256 = _text(stock_base.get("input_sha256"))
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
            INTEGRATION_MANIFEST_LABEL: self._integration_manifest_label(runtime),
        }
        self.stage = "image-load"
        packager = ImagePackager(docker=self.docker, root=self.root, env=self.env)
        prefix = list(base_ids)
        previous = self.dependency_selection()
        if (
            previous.get("dependency_layer")
            == added_layers[0].relative_to(self.root).as_posix()
        ):
            prefix.append(_text(previous.get("dependency_diff_id")))
            if (
                previous.get("compiled_layer")
                == added_layers[1].relative_to(self.root).as_posix()
            ):
                prefix.append(_text(previous.get("compiled_diff_id")))
        loaded = packager.load_layers(
            layers=[*base_layers, *added_layers],
            tag=candidate,
            labels=labels,
            verified_prefix=prefix,
        )
        self.stage = "verification"
        actual = packager.verify_loaded(loaded, labels)
        preservation = self._verify_composition(
            verified=_VerifiedImage(loaded=loaded, actual=actual),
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
                entry.destination.as_posix() for entry in self.stable_inputs()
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
            lifecycle.promote(self.output, manifest)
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

    def _selected_base_layers(
        self, base: dict[str, object]
    ) -> tuple[list[Path], tuple[str, ...]]:
        """Check retained physical bounds and saved base configuration metadata."""
        identities = base.get("layers")
        physical = base.get("physical_layers")
        if (
            not isinstance(identities, list)
            or not identities
            or not all(isinstance(item, str) for item in identities)
            or not isinstance(physical, list)
            or len(physical) != len(identities)
            or base.get("physical_layer_limit_bytes") != STOCK_LAYER_BYTES
        ):
            message = "Verified base physical-layer contract is incomplete"
            raise BuildError(message)
        paths: list[Path] = []
        for raw in physical:
            item = _record(raw)
            path = self.paths.assert_local(_text(item.get("path")))
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_size != item.get("bytes")
                or not 0 < path.stat().st_size <= STOCK_LAYER_BYTES
            ):
                message = "Verified base physical layer is unavailable or changed"
                raise BuildError(message)
            paths.append(path)
        proof = self.paths.assert_local(_text(base.get("verification")))
        encoded = (proof.parent / "image-config.json").read_bytes()
        if "sha256:" + hashlib.sha256(encoded).hexdigest() != base.get("image_id"):
            message = "Retained base configuration identity differs"
            raise BuildError(message)
        config = _record(json.loads(encoded))
        if _record(config.get("rootfs")).get("diff_ids") != identities:
            message = "Retained base configuration ordered layers differ"
            raise BuildError(message)
        return paths, tuple(_text(item) for item in identities)

    def _admit_derived_storage(
        self,
        *,
        layers: Sequence[Path],
        additions: Sequence[Path],
        stock_paths: int,
        added_paths: int,
    ) -> None:
        """Admit daemon import and temporary peaks, not merely TAR wire bytes."""
        payload = sum(layer.stat().st_size for layer in layers)
        added = sum(layer.stat().st_size for layer in additions)
        import_paths = (stock_paths + added_paths) * len(layers)
        directory_allowance = import_paths * 8192
        phases: dict[str, object] = {
            "load": {
                # Layer TARs and prior recovery allocations already reduce
                # observed free space. This phase creates only compact reports.
                "state": {"bytes": 16 * 1024**2, "inodes": 4096},
                "image_store": {
                    "bytes": added + directory_allowance,
                    "inodes": import_paths,
                },
                "docker_tmp": {
                    "bytes": payload * 2 + directory_allowance,
                    "inodes": import_paths,
                },
                "docker": {"bytes": 1024**3, "inodes": 10000},
            },
        }
        for role in ("state", "docker", "image_store", "docker_tmp"):
            phases["minimum-" + role] = {
                role: {
                    "bytes": payload * 5 + 1024**3,
                    "inodes": stock_paths * 5 + 10000,
                },
            }
        self._base_storage_admission(phases, name="storage-admission.json")

    def _verify_composition(
        self,
        *,
        verified: _VerifiedImage,
        source: BuildSource,
        base: dict[str, object],
        added_layers: Sequence[Path],
        base_share_layer: Path,
    ) -> dict[str, object]:
        """Bind protected-base proof and admitted additions to the loaded image."""
        loaded = verified.loaded
        prefix = base.get("layers")
        if (
            not isinstance(prefix, list)
            or list(loaded.layers[: len(prefix)]) != prefix
            or len(loaded.layers) != len(prefix) + len(added_layers)
        ):
            message = "Derived image does not preserve the exact base prefix"
            raise BuildError(message)
        verification = Path(tempfile.mkdtemp(prefix="verification-", dir=self.output))
        if (
            not loaded.configuration
            or "sha256:" + hashlib.sha256(loaded.configuration).hexdigest()
            != loaded.image_id
        ):
            message = "Derived configuration bytes do not identify the loaded image"
            raise BuildError(message)
        (verification / "image-config.json").write_bytes(loaded.configuration)
        result = admit_additive_layers(
            layers=added_layers,
            stock=self.output / "stock-manifest.json",
            base_share_layer=base_share_layer,
        )
        metadata = _record(result["archive_metadata"])
        metadata.update(
            image=loaded.image_id,
            build_id=source.build_id,
            diff_ids=list(loaded.layers[len(prefix) :]),
        )
        result["archive_metadata"] = metadata
        result.update(
            verified.actual,
            share_verified=True,
            stock_proof_reused=True,
            base_image=base["image_id"],
            base_verification=base["verification"],
        )
        report = verification / "inventory-verification.json"
        atomic_record(report, result)
        return {
            "schema": PRESERVATION_SCHEMA,
            "image": loaded.image_id,
            "build_id": source.build_id,
            "stock": "stock-manifest.json",
            "report": report.relative_to(self.output).as_posix(),
            "result": result,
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


class BuildArguments(argparse.Namespace):
    """Typed host command inputs, independent of build orchestration."""

    project_root: Path | None = None
    env_file: Path | None = None
    profile: str = "batocera-v43.1-generic"
    input_image: Path | None = None
    windows_support: Path | None = None
    parent_support: Path | None = None
    stock_base: bool = False
    builder_image: str | None = None
    stock_base_assembly: Path | None = None
    working_tree: bool = False


def main(argv: Sequence[str] | None = None) -> int:
    """Resolve command settings once and report nonsecret build failures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--profile",
        choices=("batocera-v43.1-generic", "batocera-v44-v3"),
    )
    parser.add_argument("--input-image", type=Path)
    parser.add_argument(
        "--windows-support",
        type=Path,
        help="Reuse a declared compiler export after PE/source/legal admission",
    )
    parser.add_argument(
        "--parent-support",
        type=Path,
        help="Reuse a declared native receiver compiler export after admission",
    )
    parser.add_argument(
        "--stock-base",
        action="store_true",
        help="Create/reuse only the selected complete verified stock base",
    )
    parser.add_argument(
        "--builder-image",
        help="Exact provisioned local toolchain image ID; required for --stock-base",
    )
    parser.add_argument(
        "--stock-base-assembly",
        type=Path,
        help="Explicit owned complete same-input extraction for stock-base recovery",
    )
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help=(
            "Build current declared inputs locally, without Git mutation or publication"
        ),
    )
    arguments = BuildArguments()
    parser.parse_args(argv, namespace=arguments)
    try:
        settings = HostSettings.resolve(env_file=arguments.env_file)
        paths = ProjectPaths(arguments.project_root or Path.cwd())
        environment = isolated_environment(paths, settings.values)
        Path(environment["TMPDIR"]).mkdir(parents=True, exist_ok=True)
        Path(environment["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)
        build = Build(
            paths=paths,
            docker=docker_command(settings.values),
            environment=environment,
            working_tree=arguments.working_tree,
            profile=arguments.profile,
            input_image=arguments.input_image,
            provisioned_builder=arguments.builder_image,
            windows_support=arguments.windows_support,
            parent_support=arguments.parent_support,
        )
        if arguments.stock_base:
            if not arguments.builder_image:
                parser.error("--stock-base requires --builder-image")
            local = build.stock_base(
                builder=arguments.builder_image,
                assembly=arguments.stock_base_assembly,
            )
        else:
            if arguments.input_image is not None:
                parser.error("--input-image requires --stock-base")
            if arguments.stock_base_assembly is not None:
                parser.error("--stock-base-assembly requires --stock-base")
            local = build.execute()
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
    message = (
        "Verified stock base selected. Built "
        if arguments.stock_base
        else "Reused verified stock-base preservation proof. Built "
    )
    sys.stdout.write(message + local + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
