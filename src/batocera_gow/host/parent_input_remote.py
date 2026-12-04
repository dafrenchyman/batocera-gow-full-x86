"""Stdlib SSH adapter for the maintained parent-input pytest suite."""

import base64
import json
import os
import re
import select
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import IO

MAX_BYTES = 64 * 1024**2
MAX_FILES = 10000
PARENT_PRODUCER_IMAGE = (
    "sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5"
)
RESOURCE_GATE = (
    'printf "gow-parent-gate-ready\\n" && '
    'IFS= read -r gate && [ "$gate" = "gow-parent-resources" ] && exec "$@"'
)


def await_resource_gate(stream: IO[str], *, deadline: float) -> None:
    """Wait for the held child shell before inspecting its Docker identity.

    Read only the fixed readiness marker. The caller retains its original
    startup deadline and subsequent application output.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
        msg = "Parent resource gate readiness deadline expired"
        raise RuntimeError(msg)
    if stream.readline() != "gow-parent-gate-ready\n":
        msg = "Parent resource gate readiness differs"
        raise RuntimeError(msg)


def resource_arguments(role: str) -> list[str]:
    """Bound only the maintained parent driver and its owned fixture containers."""
    if role not in ("driver", "producer", "consumer"):
        msg = "Invalid parent resource role"
        raise ValueError(msg)
    return [
        "--memory=4g",
        "--memory-swap=4g",
        "--cpus=" + ("2" if role == "driver" else "4"),
        "--pids-limit=512",
    ]


def validate_resources(
    proof: dict[str, object], *, role: str, name: str, image: str
) -> None:
    """Require matching Docker and effective kernel limits in retained parent proof."""
    prefixes = {"driver": "pytest", "producer": "source", "consumer": "consumer"}
    if role not in prefixes:
        msg = "Invalid parent resource role"
        raise RuntimeError(msg)
    prefix = "gow-parent-" + prefixes[role] + "-"
    owner = name.removeprefix(prefix) if role == "driver" else name
    docker = record(proof.get("docker"))
    kernel = record(proof.get("kernel"))
    expected = {
        "Memory": 4294967296,
        "MemorySwap": 4294967296,
        "NanoCpus": 2000000000 if role == "driver" else 4000000000,
        "PidsLimit": 512,
    }
    try:
        quota, period = str(kernel.get("cpu.max")).split()
        cpu_complete = int(period) > 0 and int(quota) == (
            2 if role == "driver" else 4
        ) * int(period)
    except ValueError:
        cpu_complete = False
    if (
        re.fullmatch(re.escape(prefix) + r"[0-9a-f]{32}", name) is None
        or proof.get("name") != name
        or proof.get("image") != image
        or proof.get("owner") != owner
        or proof.get("role") != role
        or re.fullmatch(r"[0-9a-f]{64}", str(proof.get("container"))) is None
        or type(proof.get("pid")) is not int
        or int(str(proof.get("pid"))) <= 0
        or any(
            type(docker.get(key)) is not int or docker[key] != value
            for key, value in expected.items()
        )
        or kernel.get("cgroup") != "0::/"
        or kernel.get("memory.max") != "4294967296"
        or kernel.get("memory.swap.max") != "0"
        or kernel.get("pids.max") != "512"
        or not cpu_complete
    ):
        msg = "Parent resource admission differs"
        raise RuntimeError(msg)


def _resource_inspection(output: str) -> dict[str, object]:
    """Require one Docker inspection row before borrowing its identity or limits."""
    rows = json.loads(output)
    if not isinstance(rows, list) or len(rows) != 1:
        msg = "Parent resource identity ambiguous"
        raise RuntimeError(msg)
    return record(rows[0])


def admit_resources(
    docker: list[str],
    name: str,
    image: str,
    *,
    deadline: float,
    gate: IO[str] | None = None,
) -> dict[str, object]:
    """Admit the exact named role before releasing any fixture input work.

    Role and owner derive from the already required owned-name convention.
    Docker/kernel checks still validate both against the observed container.
    """
    roles = {"pytest": "driver", "source": "producer", "consumer": "consumer"}
    role = roles.get(name.removeprefix("gow-parent-").split("-", 1)[0])
    if role is None:
        msg = "Invalid parent resource role"
        raise RuntimeError(msg)
    owner = name.removeprefix("gow-parent-pytest-")
    if gate is None and role != "driver":
        msg = "Parent resource gate unavailable"
        raise RuntimeError(msg)

    def query(arguments: list[str]) -> str:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            msg = "Parent resource admission deadline expired"
            raise RuntimeError(msg)
        return command(docker, arguments, timeout=min(30, remaining))

    def inspect(identifier: str) -> dict[str, object]:
        return _resource_inspection(query(["inspect", identifier]))

    before = inspect(name)
    identifier = str(before.get("Id"))
    state = record(before.get("State"))
    configuration = record(before.get("Config"))
    if (
        before.get("Name") != "/" + name
        or before.get("Image") != image
        or state.get("Running") is not True
        or record(configuration.get("Labels")).get("io.gow.parent-input.owner") != owner
        or re.fullmatch(r"[0-9a-f]{64}", identifier) is None
    ):
        msg = "Parent resource container ownership differs"
        raise RuntimeError(msg)
    observed = query(
        [
            "exec",
            identifier,
            "/bin/sh",
            "-c",
            (
                "cat /proc/self/cgroup /sys/fs/cgroup/memory.max "
                "/sys/fs/cgroup/memory.swap.max /sys/fs/cgroup/cpu.max "
                "/sys/fs/cgroup/pids.max"
            ),
        ]
    ).splitlines()
    kernel_fields = ("cgroup", "memory.max", "memory.swap.max", "cpu.max", "pids.max")
    if len(observed) != len(kernel_fields):
        msg = "Parent resource kernel observation incomplete"
        raise RuntimeError(msg)
    host = record(before.get("HostConfig"))
    proof: dict[str, object] = {
        "name": name,
        "image": image,
        "container": identifier,
        "owner": owner,
        "role": role,
        "pid": state.get("Pid"),
        "docker": {
            key: host.get(key)
            for key in ("Memory", "MemorySwap", "NanoCpus", "PidsLimit")
        },
        "kernel": dict(zip(kernel_fields, observed, strict=True)),
    }
    validate_resources(proof, role=role, name=name, image=image)
    after = inspect(identifier)
    if (
        after.get("Id") != identifier
        or after.get("Image") != image
        or after.get("Config") != configuration
        or after.get("HostConfig") != before.get("HostConfig")
        or record(after.get("State")).get("Pid") != state.get("Pid")
        or record(after.get("State")).get("Running") is not True
        or time.monotonic() >= deadline
    ):
        msg = "Parent resource identity changed before admission"
        raise RuntimeError(msg)
    if gate is not None:
        gate.write("gow-parent-resources\n")
        gate.flush()
    proof["gate_released"] = True
    return proof


def record(value: object) -> dict[str, object]:
    """Require a JSON object at the ephemeral request boundary."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Object required"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def strings(value: object) -> list[str]:
    """Require explicit string arguments without shell interpretation."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        message = "String sequence required"
        raise ValueError(message)
    return [str(item) for item in value]


def relative_path(name: str) -> Path:
    """Reject traversal and noncanonical paths before extracting trusted files."""
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not path.parts or str(path) != name:
        message = "Invalid relative file"
        raise ValueError(message)
    return path


def install_files(root: Path, files: dict[str, object]) -> None:
    """Install bounded regular driver/dependency files into the exclusive root."""
    if not files or len(files) > MAX_FILES:
        message = "Invalid driver file count"
        raise ValueError(message)
    total = 0
    for name, encoded in files.items():
        relative = relative_path(name)
        if relative.parts[0] not in ("src", "deps", "tests") or not isinstance(
            encoded, str
        ):
            message = "Invalid driver file"
            raise ValueError(message)
        data = base64.b64decode(encoded, validate=True)
        total += len(data)
        if total > MAX_BYTES:
            message = "Driver bundle exceeds bound"
            raise ValueError(message)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        parent = target.parent
        while parent != root:
            parent.chmod(0o755)
            parent = parent.parent
        with target.open("xb") as stream:
            stream.write(data)
        # The enclosing root remains private; the explicitly mounted diagnostic
        # source files must also be readable after the receiver drops to UID 1000.
        target.chmod(0o644)


def command(docker: list[str], arguments: list[str], *, timeout: float = 30) -> str:
    """Bound one existing Docker operation and keep arbitrary diagnostics private."""
    result = subprocess.run(  # noqa: S603 - trusted Docker prefix and separate arguments.
        [*docker, *arguments],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        message = "Docker operation failed"
        raise RuntimeError(message)
    return result.stdout


def installed_driver(docker: list[str], wolf_name: str) -> Path:
    """Resolve the one live Wolf-selected installed driver volume."""
    inspected = json.loads(command(docker, ["inspect", wolf_name]))
    if not isinstance(inspected, list) or len(inspected) != 1:
        message = "Ambiguous native Wolf"
        raise ValueError(message)
    wolf = record(inspected[0])
    if record(wolf.get("State")).get("Running") is not True:
        message = "Native Wolf is not running"
        raise ValueError(message)
    environment = dict(
        value.split("=", 1)
        for value in strings(record(wolf.get("Config")).get("Env"))
        if "=" in value
    )
    volume_name = environment.get("NVIDIA_DRIVER_VOLUME_NAME", "")
    if re.fullmatch(r"[A-Za-z0-9_.-]+", volume_name) is None:
        message = "Installed NVIDIA driver volume missing"
        raise ValueError(message)
    volumes = json.loads(command(docker, ["volume", "inspect", volume_name]))
    if not isinstance(volumes, list) or len(volumes) != 1:
        message = "Ambiguous installed NVIDIA driver volume"
        raise ValueError(message)
    driver_source = Path(str(record(volumes[0]).get("Mountpoint", "")))
    if not driver_source.is_absolute() or not driver_source.is_dir():
        message = "Installed NVIDIA driver source missing"
        raise ValueError(message)
    return driver_source


def native_arguments(docker: list[str], request: dict[str, object]) -> list[str]:
    """Derive only the selected GPU pair, installed driver and normal fake-udev bind."""
    render = Path(str(request.get("render_node", "")))
    host_root = Path(str(request.get("host_root", "")))
    wolf_name = str(request.get("wolf_container", ""))
    if (
        re.fullmatch(r"/dev/dri/renderD[0-9]+", str(render)) is None
        or not host_root.is_absolute()
        or ".." in host_root.parts
        or re.fullmatch(r"[A-Za-z0-9_.-]+", wolf_name) is None
        or not stat.S_ISCHR(render.stat().st_mode)
    ):
        message = "Invalid selected native target"
        raise ValueError(message)
    device = (Path("/sys/class/drm") / render.name / "device").resolve(strict=True)
    cards = [
        Path("/dev/dri") / path.name
        for path in Path("/sys/class/drm").glob("card[0-9]*")
        if re.fullmatch(r"card[0-9]+", path.name)
        and (path / "device").resolve(strict=True) == device
    ]
    if len(cards) != 1 or not stat.S_ISCHR(cards[0].stat().st_mode):
        message = "Selected primary/render GPU pair missing"
        raise ValueError(message)
    driver_source = installed_driver(docker, wolf_name)
    fake_udev = host_root / "fake-udev"
    if not fake_udev.is_file():
        message = "Installed fake-udev missing"
        raise ValueError(message)
    arguments: list[str] = []
    nodes = [*cards, render, *sorted(Path("/dev").glob("nvidia*"))]
    for node in nodes:
        if (
            node in cards
            or node == render
            or re.fullmatch(r"nvidia(?:[0-9]+|ctl|-modeset|-uvm(?:-tools)?)", node.name)
        ):
            if not stat.S_ISCHR(node.stat().st_mode):
                message = "Native GPU node is not a character device"
                raise ValueError(message)
            arguments.extend(["--device", str(node)])
    arguments.extend(
        [
            "--mount",
            f"type=bind,src={driver_source},dst=/usr/nvidia,readonly",
            "--mount",
            f"type=bind,src={fake_udev},dst=/usr/bin/fake-udev,readonly",
        ]
    )
    return arguments


def collect_files(root: Path) -> dict[str, str]:
    """Return bounded regular observations, never sockets, binaries or dependencies."""
    result: dict[str, str] = {}
    total = 0
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix not in (".json", ".xml", ".png", ".log", ".stdout", ".stderr"):
            continue
        data = path.read_bytes()
        total += len(data)
        if total > MAX_BYTES or len(result) >= MAX_FILES:
            message = "Parent-input evidence exceeds bound"
            raise ValueError(message)
        result[path.relative_to(root).as_posix()] = base64.b64encode(data).decode()
    return result


def children_absent(docker: list[str], evidence: Path, required: int) -> bool:
    """Independently query every recorded exact producer/consumer identity."""
    candidates = list((evidence / "cases").rglob("candidate.json"))
    if len(candidates) != required:
        return False
    for candidate in candidates:
        for kind in ("producer", "consumer"):
            path = candidate.with_name(kind + "-cleanup.json")
            if path.is_symlink() or not path.is_file():
                return False
            receipt = record(json.loads(path.read_bytes()))
            name = str(receipt.get("name", ""))
            if (
                re.fullmatch(r"gow-parent-[a-z0-9-]+", name) is None
                or receipt.get("absent") is not True
                or type(receipt.get("returncode")) is not int
                or command(
                    docker, ["ps", "-aq", "--filter", "name=^/" + name + "$"]
                ).strip()
            ):
                return False
    return True


def driver_docker() -> str:
    """Pin the existing native root daemon and an absolute Nix CLI closure.

    Other endpoints/closures are unsupported, not silently redirected to the
    default socket or a different image. The driver alone binds /nix/store.
    """
    if any(
        os.environ.get(key)
        for key in (
            "DOCKER_HOST",
            "DOCKER_CONTEXT",
            "DOCKER_TLS_VERIFY",
            "DOCKER_CERT_PATH",
        )
    ):
        message = "Native parent-input Docker endpoint override unsupported"
        raise ValueError(message)
    configured = shlex.split(os.environ.get("DOCKER", "docker"))
    prefix = configured[2:] if configured[:2] == ["sudo", "-n"] else configured
    found = shutil.which("docker")
    if len(prefix) != 1 or found is None:
        message = "Native default Docker prefix unavailable"
        raise ValueError(message)
    executable = Path(found).resolve(strict=True)
    selected = shutil.which(prefix[0])
    if (
        selected is None
        or Path(selected).resolve(strict=True) != executable
        or not executable.is_relative_to("/nix/store")
    ):
        message = "Native parent-input Docker CLI closure unsupported"
        raise ValueError(message)
    command([str(executable)], ["--version"])
    return str(executable)


def candidate_identity(request: dict[str, object]) -> tuple[str, str, str, int]:
    """Reject malformed identity before opening any Docker resource."""
    owner = str(request.get("owner", ""))
    image = str(request.get("image", ""))
    build_id = str(request.get("build_id", ""))
    required = request.get("required_cases")
    if (
        re.fullmatch(r"[a-f0-9]{32}", owner) is None
        or re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        or re.fullmatch(r"[a-f0-9]{32}", build_id) is None
        or type(required) is not int
        or not isinstance(required, int)
        or required <= 0
    ):
        message = "Invalid parent-input identity"
        raise ValueError(message)
    return owner, image, build_id, required


def require_candidate(docker: list[str], image: str, build_id: str) -> None:
    """Check the exact immutable candidate and its normal selected runtime labels."""
    inspection = json.loads(command(docker, ["image", "inspect", image]))
    if not isinstance(inspection, list) or len(inspection) != 1:
        message = "Exact native candidate missing"
        raise ValueError(message)
    observed = record(inspection[0])
    labels = record(record(observed.get("Config")).get("Labels"))
    expected = {
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.cpu-variant": "v3",
        "io.gow.full-x86.display-backend": "stock-labwc",
        "io.gow.full-x86.build-id": build_id,
    }
    if observed.get("Id") != image or any(
        labels.get(key) != value for key, value in expected.items()
    ):
        message = "Wrong native parent-input candidate"
        raise ValueError(message)


def run(request: dict[str, object]) -> dict[str, object]:
    """Execute the maintained suite in an exact-image networkless driver container."""
    owner, image, build_id, required = candidate_identity(request)
    executable = driver_docker()
    docker = [executable]
    require_candidate(docker, image, build_id)
    arguments = native_arguments(docker, request)
    root = Path(
        tempfile.mkdtemp(prefix="gow-parent-input-" + owner + "-", dir="/var/tmp")
    )
    identity = root.stat()
    name = "gow-parent-pytest-" + owner
    evidence = root / "evidence"
    evidence.mkdir(mode=0o700)
    cleanup = False
    returncode = 125
    try:
        install_files(root, record(request.get("files")))
        deadline = time.monotonic() + 600
        argv = [
            *docker,
            "run",
            *resource_arguments("driver"),
            "--rm",
            "--pull",
            "never",
            "--name",
            name,
            "--label",
            "io.gow.parent-input.owner=" + owner,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            # Retain private UID1000 evidence before restoring root ownership.
            "--cap-add",
            "CHOWN",
            "--cap-add",
            "DAC_OVERRIDE",
            "--security-opt",
            "no-new-privileges",
            "--workdir",
            str(root),
            "--mount",
            f"type=bind,src={root},dst={root}",
            "--mount",
            "type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock",
            "--mount",
            "type=bind,src=/nix/store,dst=/nix/store,readonly",
            "-e",
            f"PYTHONPATH={root}/src:{root}/deps",
            "-e",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
            "-e",
            "DOCKER=" + executable,
            "-e",
            "GOW_AUTHORIZE_PARENT_INPUT=1",
            "-e",
            "GOW_PARENT_INPUT_IMAGE=" + image,
            "-e",
            "GOW_PARENT_INPUT_BUILD_ID=" + build_id,
            "-e",
            "GOW_PARENT_INPUT_RENDER_NODE=" + str(request["render_node"]),
            "-e",
            "GOW_PARENT_INPUT_NATIVE_ARGS=" + json.dumps(arguments),
            "--entrypoint",
            "/usr/bin/python3",
            image,
            "-c",
            (
                "import json,os,sys,time;from pathlib import Path;"
                "from batocera_gow.host.parent_input_remote import admit_resources;"
                f"proof=admit_resources({docker!r},{name!r},{image!r},"
                "deadline=float(sys.argv[1]));"
                f"Path({str(evidence / 'driver-resources.json')!r})"
                ".write_text(json.dumps(proof));"
                "os.execv(sys.executable,[sys.executable,*sys.argv[2:]])"
            ),
            str(deadline),
            "-m",
            "pytest",
            "-c",
            "/dev/null",
            "--rootdir=" + str(root),
            "-q",
            "-o",
            "markers=runtime: owned runtime regression",
            "--junitxml=" + str(evidence / "parent-input.xml"),
            "--basetemp=" + str(evidence / "cases"),
            "tests/integration/runtime/test_parent_input.py",
        ]
        try:
            process = subprocess.run(  # noqa: S603 - fixed owned exact-image driver argv.
                argv,
                capture_output=True,
                timeout=max(0.001, deadline - time.monotonic()),
                check=False,
            )
            returncode = process.returncode
            (evidence / "pytest.stdout").write_bytes(process.stdout)
            (evidence / "pytest.stderr").write_bytes(process.stderr)
        except subprocess.TimeoutExpired:
            # Only this driver may be stopped. Unresolved nested consumers retain
            # their owned root for deliberate recovery, never prefix-wide cleanup.
            inspected = json.loads(command(docker, ["inspect", name]))
            if not isinstance(inspected, list) or len(inspected) != 1:
                message = "Driver cleanup identity unresolved"
                raise RuntimeError(message) from None
            driver = record(inspected[0])
            if (
                driver.get("Image") != image
                or record(record(driver.get("Config")).get("Labels")).get(
                    "io.gow.parent-input.owner"
                )
                != owner
            ):
                message = "Driver cleanup ownership changed"
                raise RuntimeError(message) from None
            command(docker, ["stop", "--time", "2", name])
            returncode = 124
        absent = not command(
            docker, ["ps", "-aq", "--filter", "name=^/" + name + "$"]
        ).strip()
        cleanup = absent and children_absent(docker, evidence, required)
        files = collect_files(evidence)
        return {
            "exit_code": returncode,
            "files": files,
            "cleanup_complete": cleanup,
            "retained_remote_root": None if cleanup else str(root),
            "runner": {
                "image": image,
                "build_id": build_id,
                "name": name,
                "absent": absent,
            },
        }
    finally:
        if cleanup:
            current = root.stat()
            if (current.st_dev, current.st_ino) != (identity.st_dev, identity.st_ino):
                message = "Owned parent-input root identity changed"
                raise RuntimeError(message)
            shutil.rmtree(root)


def main() -> int:
    """Use the existing SSHTransport JSON envelope without persisting requests."""
    try:
        result = run(record(json.load(sys.stdin)))
        json.dump({"ok": True, "result": result}, sys.stdout)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        json.dump({"ok": False}, sys.stdout)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
