"""Pinned installed checks under one complete container lifetime per case."""

import base64
import io
import json
import re
import subprocess
import tarfile
import uuid
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native_request import Exchange, sample
from batocera_gow.host.qualification.admission import admit_packaged_manifest
from batocera_gow.host.qualification.commands import ProcessCleanupError
from batocera_gow.host.qualification.contracts import Processes
from batocera_gow.host.qualification.installed import (
    ROOT_CAPABILITIES,
    STARTUP_CASES,
    installed_command,
    installed_definition,
)
from batocera_gow.runtime.diagnostics.system.validation import validate_system_probe
from batocera_gow.runtime.integration_cases import (
    admit_manifest_case,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection


def _owned_container(document: str, image: str, owner: str) -> str:
    """Pin only one positively owned exact-image networkless check container."""
    rows = sequence(json.loads(document))
    if len(rows) != 1:
        message = "Packaged container inspection incomplete"
        raise NativeError(message)
    container = record(rows[0])
    config = record(container.get("Config"))
    if (
        record(config.get("Labels")).get("io.gow.qualify.owner") != owner
        or container.get("Image") != image
        or record(container.get("HostConfig")).get("NetworkMode") != "none"
        or re.fullmatch(r"[a-f0-9]{64}", str(container.get("Id"))) is None
    ):
        message = "Packaged container ownership or image differs"
        raise NativeError(message)
    return str(container["Id"])


_SYSTEM_MEMORY_BYTES = 4 * 1024**3


_SYSTEM_CPUS = 2


_SYSTEM_PIDS = 512


def _admit_packaged_system_policy(document: str) -> None:
    """Require the declared lower-adapter policy, separately from cleanup ownership."""
    container = record(sequence(json.loads(document))[0])
    config = record(container.get("Config"))
    host = record(container.get("HostConfig"))
    if (
        config.get("User") != "0:0"
        or sorted(text(value) for value in sequence(host.get("CapAdd")))
        != sorted(ROOT_CAPABILITIES)
        or sequence(host.get("CapDrop")) != ["ALL"]
        or sequence(host.get("SecurityOpt")) != ["no-new-privileges"]
        or host.get("IpcMode") != "private"
        or host.get("Memory") != _SYSTEM_MEMORY_BYTES
        or host.get("MemorySwap") != _SYSTEM_MEMORY_BYTES
        or host.get("NanoCpus") != _SYSTEM_CPUS * 1_000_000_000
        or host.get("PidsLimit") != _SYSTEM_PIDS
    ):
        message = "Packaged system execution policy differs"
        raise NativeError(message)


class PackagedChecks:
    """Own one networkless disposable container pinned to the selected image."""

    def __init__(
        self,
        image: str,
        docker: Sequence[str],
        processes: Processes,
        environment: Mapping[str, str],
        *,
        selectors: Sequence[str] = (),
    ) -> None:
        """Borrow trusted Docker argv, immutable image and the invocation snapshot."""
        self.image: str = image
        self.docker: tuple[str, ...] = tuple(docker)
        self.processes: Processes = processes
        self.environment: dict[str, str] = dict(environment)
        self.selectors: tuple[str, ...] = tuple(selectors)

    def _admit_image(self, directory: Path) -> None:
        """Inspect exact local configuration before the first Docker create."""
        observed = self.processes.run(
            [*self.docker, "image", "inspect", self.image],
            cwd=directory,
            environment=self.environment,
            timeout=30,
        )
        if observed.returncode != 0:
            message = "Selected immutable image inspection failed"
            raise NativeError(message)
        images = sequence(json.loads(observed.stdout))
        image = record(images[0]) if len(images) == 1 else {}
        if image.get("Id") != self.image:
            message = "Local Docker inspection differs from selected immutable image"
            raise NativeError(message)
        labels = record(record(image.get("Config")).get("Labels"))
        selection = ImageSelection.from_record(
            {
                "release": labels.get("org.opencontainers.image.version"),
                "cpu_variant": labels.get("io.gow.full-x86.cpu-variant"),
                "display_backend": labels.get("io.gow.full-x86.display-backend"),
            },
        )
        definitions = resolve_selectors((*STARTUP_CASES, *self.selectors))
        admit_packaged_manifest(
            labels, (case for case in definitions if case.applicable(selection))
        )

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Run each installed startup leaf in its own disposable owned container."""
        try:
            self._admit_image(artifacts.path)
        except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
            failure = "packaged-preparation-private.json"
            artifacts.put(
                failure,
                json.dumps(
                    failure_record("admit-local-image", error), sort_keys=True
                ).encode()
                + b"\n",
            )
            result: dict[str, object] = {
                "status": "failed",
                "image": self.image,
                "cases": [],
                "cleanup_complete": not isinstance(error, ProcessCleanupError),
                "failure_evidence": failure,
                "evidence": "packaged-check.json",
            }
        else:
            result = self._run_cases(artifacts)
        artifacts.put(
            "packaged-check.json", json.dumps(result, sort_keys=True).encode() + b"\n"
        )
        return result

    def _run_cases(self, artifacts: Artifacts) -> dict[str, object]:
        """Run the startup cases only after admitting the whole selected scope."""
        cases: list[dict[str, object]] = []
        for identifier in STARTUP_CASES:
            with Artifacts(
                artifacts.path, uuid.uuid4().hex, parent=artifacts, case_id=identifier
            ) as owned:
                observed = self._run_case(owned, identifier)
                cases.append(
                    {
                        **observed,
                        "evidence": str(owned.path.relative_to(artifacts.path))
                        + "/packaged-case.json",
                    }
                )
            if observed.get("cleanup_complete") is not True:
                break
        return {
            "status": "passed"
            if len(cases) == len(STARTUP_CASES)
            and all(case.get("status") == "passed" for case in cases)
            else "failed",
            "image": self.image,
            "cases": cases,
            "cleanup_complete": all(
                case.get("cleanup_complete") is True for case in cases
            ),
            "evidence": "packaged-check.json",
        }

    def _run_case(self, artifacts: Artifacts, identifier: str) -> dict[str, object]:  # noqa: C901, PLR0915 - one pinned container lifetime owns command, capture, collection and cleanup.
        """Borrow existing Docker ownership/cleanup around the installed command."""
        owner = uuid.uuid4().hex
        name = "batocera-gow-qualify-" + owner
        result: dict[str, object] = {
            "status": "failed",
            "image": self.image,
            "cleanup_complete": False,
            "case_id": identifier,
            "owner": owner,
            "container_name": name,
        }
        pinned: str | None = None
        create_completed = False
        process_cleanup_complete = True
        private_operations: list[dict[str, object]] = []

        def command(
            arguments: list[str], data: str | None = None
        ) -> subprocess.CompletedProcess[str]:
            try:
                observed = self.processes.run(
                    [*self.docker, *arguments],
                    cwd=artifacts.path,
                    environment=self.environment,
                    timeout=120,
                    data=data,
                )
                original = getattr(self.processes, "last_exchange", None)
                operation: dict[str, object] = {
                    "operation": arguments[0],
                    "returncode": observed.returncode,
                }
                if isinstance(original, Exchange):
                    operation.update(
                        stdout_base64=base64.b64encode(sample(original.stdout)).decode(
                            "ascii"
                        ),
                        stderr_base64=base64.b64encode(sample(original.stderr)).decode(
                            "ascii"
                        ),
                        settlement=original.facts,
                    )
                else:
                    operation["original_streams"] = "unavailable"
                private_operations.append(operation)
            except (NativeError, OSError, subprocess.SubprocessError) as error:
                failed = failure_record(arguments[0], error)
                original = getattr(self.processes, "last_exchange", None)
                if isinstance(original, Exchange):
                    failed.update(
                        stdout_base64=base64.b64encode(sample(original.stdout)).decode(
                            "ascii"
                        ),
                        stderr_base64=base64.b64encode(sample(original.stderr)).decode(
                            "ascii"
                        ),
                        settlement=original.facts,
                    )
                private_operations.append(failed)
                raise
            return observed

        try:
            created = command(
                [
                    "create",
                    "--name",
                    name,
                    "--label",
                    "io.gow.qualify.owner=" + owner,
                    "--network",
                    "none",
                    "--pull",
                    "never",
                    "--user",
                    "0:0",
                    "--ipc",
                    "private",
                    "--cap-drop",
                    "ALL",
                    *[
                        argument
                        for capability in ROOT_CAPABILITIES
                        for argument in ("--cap-add", capability)
                    ],
                    "--security-opt",
                    "no-new-privileges",
                    "--memory",
                    "4294967296",
                    "--memory-swap",
                    "4294967296",
                    "--cpus",
                    "2",
                    "--pids-limit",
                    "512",
                    "--env",
                    "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
                    "--env",
                    "GOW_INTEGRATION_MODE=packaged",
                    "--tmpfs",
                    "/tmp:rw,exec,nosuid,nodev,size=32m,mode=1777",  # noqa: S108 - private bounded Docker mount.
                    "--tmpfs",
                    "/run:rw,exec,nosuid,nodev,size=32m,mode=0755",
                    "--workdir",
                    "/opt/gow-full-x86",
                    "--entrypoint",
                    "/usr/bin/python3",
                    self.image,
                    *installed_command(identifier),
                ]
            )
            create_completed = created.returncode == 0
            inspected = command(["container", "inspect", name])
            if inspected.returncode:
                message = "Packaged container creation unresolved"
                raise NativeError(message)  # noqa: TRY301 - inspect before owned cleanup.
            pinned = _owned_container(inspected.stdout, self.image, owner)
            result["container_id"] = pinned
            if created.returncode:
                message = "Packaged container create failed"
                raise NativeError(message)  # noqa: TRY301 - report failed create after pin.
            _admit_packaged_system_policy(inspected.stdout)
            checked = command(["start", "--attach", pinned])
            copied = command(["cp", pinned + ":/home/retro/.native-evidence/.", "-"])
            original = getattr(self.processes, "last_exchange", None)
            if copied.returncode or not isinstance(original, Exchange):
                message = "Installed system evidence copy/original bytes unavailable"
                raise NativeError(message)  # noqa: TRY301 - retain refusal before owned cleanup.
            self._retain_archive(original.stdout, artifacts)
            observed = record(json.loads(checked.stdout))
            probe = record(
                json.loads(read_private_artifact(artifacts.path / "system-probe.json"))
            )
            if checked.returncode == 0 and observed.get("status") == "passed":
                definition = installed_definition(identifier)
                selection = ImageSelection.from_record(record(probe.get("selection")))
                admit_manifest_case(
                    value=record(
                        json.loads(
                            read_private_artifact(
                                artifacts.path / "integration-manifest.json"
                            )
                        )
                    ),
                    definition=definition,
                    selection=selection,
                )
                validate_system_probe(
                    definition=definition,
                    row={"behavior": "passed", "selection": probe.get("selection")},
                    probe=probe,
                    directory=artifacts.path,
                )
                result.update(status="passed")
        except ProcessCleanupError as error:
            process_cleanup_complete = False
            result.update(
                failure="owned-docker-process-cleanup-unresolved",
                owned_process_group=error.group,
            )
        except (
            NativeError,
            OSError,
            ValueError,
            TypeError,
            tarfile.TarError,
            subprocess.SubprocessError,
        ) as error:
            private_operations.append(failure_record("packaged-system-case", error))
            result["failure"] = "packaged-check-failed"
        finally:
            result["cleanup_complete"] = self._cleanup(
                command,
                name=name,
                owner=owner,
                creation_completed=create_completed,
                result=result,
            )
            result["cleanup_complete"] = (
                result["cleanup_complete"] is True and process_cleanup_complete
            )
            if result["cleanup_complete"] is not True:
                result["status"] = "failed"
            artifacts.put(
                "packaged-case.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
            artifacts.put(
                "packaged-private.json",
                json.dumps({"operations": private_operations}, sort_keys=True).encode()
                + b"\n",
            )
        return result

    @staticmethod
    def _retain_archive(payload: bytes, artifacts: Artifacts) -> None:
        """Publish fixed bounded regular members without extracting paths."""
        retained: set[str] = set()
        required = {
            "integration-manifest.json",
            "system-probe.json",
            "system-operations.json",
            "system-progress.jsonl",
        }
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            for member in archive:
                name = Path(member.name).as_posix().removeprefix("./")
                if name not in required:
                    continue
                if (
                    name in retained
                    or not member.isfile()
                    or member.size > 16 * 1024 * 1024
                ):
                    message = "Unsafe, duplicate or oversized installed system artifact"
                    raise NativeError(message)
                stream = archive.extractfile(member)
                if stream is None:
                    message = "Installed system artifact content unavailable"
                    raise NativeError(message)
                with stream:
                    artifacts.put_relative(name, stream.read(member.size + 1))
                retained.add(name)
        if retained != required:
            message = "Required installed system artifacts absent"
            raise NativeError(message)

    def _cleanup(
        self,
        command: Callable[[list[str]], subprocess.CompletedProcess[str]],
        *,
        name: str,
        owner: str,
        creation_completed: bool,
        result: dict[str, object],
    ) -> bool:
        """Remove only positively owned state and independently observe its absence."""
        pinned = str(result["container_id"]) if "container_id" in result else None
        try:
            if pinned is None:
                recovered = command(["container", "inspect", name])
                if recovered.returncode == 0:
                    pinned = _owned_container(recovered.stdout, self.image, owner)
                    result["container_id"] = pinned
                else:
                    absent = command(
                        [
                            "container",
                            "ls",
                            "--all",
                            "--filter",
                            "name=^/" + name + "$",
                            "--format",
                            "{{.ID}}",
                        ]
                    )
                    return (
                        creation_completed
                        and absent.returncode == 0
                        and not absent.stdout.strip()
                    )
            removed = command(["rm", "--force", pinned])
            absent = command(
                [
                    "container",
                    "ls",
                    "--all",
                    "--no-trunc",
                    "--filter",
                    "id=" + pinned,
                    "--format",
                    "{{.ID}}",
                ]
            )
        except ProcessCleanupError as error:
            result["owned_process_group"] = error.group
            return False
        except (NativeError, OSError, ValueError, subprocess.SubprocessError):
            return False
        return (
            removed.returncode == 0
            and absent.returncode == 0
            and not absent.stdout.strip()
        )
