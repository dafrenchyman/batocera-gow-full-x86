"""Effective runner mount/security admission and bounded runtime observations."""

import re
from pathlib import Path

from batocera_gow.host.remote_payload.deployment.process import capture, docker, fail
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.runtime.selection import ImageSelection


def check_content_mounts(
    mounts: list[dict[str, Json]], request: dict[str, Json]
) -> None:
    """Require unique read-only content binds from configured host roots."""
    for destination, field in (
        ("/home/retro/userdata/roms", "roms_root"),
        ("/home/retro/userdata/bios", "bios_root"),
    ):
        source = Path(text(request.get(field)))
        if not source.is_absolute():
            fail("invalid configured content root")
        matches = [mount for mount in mounts if mount["Destination"] == destination]
        if (
            len(matches) != 1
            or matches[0].get("RW")
            or Path(text(matches[0]["Source"])).resolve() != source.resolve()
        ):
            fail("ROM/BIOS mount contract mismatch")


def validate_security(host: dict[str, Json], mounts: list[dict[str, Json]]) -> None:
    """Require effective private namespaces, input capabilities and Wolf mounts."""
    if (
        host.get("IpcMode") != "private"
        or host.get("Privileged")
        or host.get("PidMode") == "host"
    ):
        fail("unsafe effective app namespace/privilege settings")
    caps = {
        text(item).upper().removeprefix("CAP_")
        for item in sequence(host.get("CapAdd") or [])
    }
    if not {"NET_ADMIN", "SYS_NICE"}.issubset(caps) or "SYS_ADMIN" in caps:
        fail("effective app capabilities do not match experiment contract")
    if not any(
        record(item).get("PathInContainer") == "/dev/uinput"
        for item in sequence(host.get("Devices") or [])
    ):
        fail("uinput is not exposed")
    destinations = [text(mount["Destination"]) for mount in mounts]
    if any(
        destination not in destinations
        for destination in ("/usr/nvidia", "/usr/bin/fake-udev", "/run/udev")
    ):
        fail("missing Wolf automatic mount")
    if not next(mount for mount in mounts if mount["Destination"] == "/usr/nvidia").get(
        "RW"
    ):
        fail("unexpected NVIDIA injection mode")


def _graphics_diagnostics(
    identifier: str, uid: str, gid: str, auth: str
) -> dict[str, Json]:
    """Run GLX inspection as the actual session identity and Xauthority owner."""
    graphics = capture(
        [
            "sudo",
            "-n",
            "docker",
            "exec",
            "--user",
            uid + ":" + gid,
            "--env",
            "DISPLAY=:0",
            "--env",
            "XAUTHORITY=" + auth,
            "--env",
            "LD_LIBRARY_PATH=/usr/nvidia/lib:/usr/nvidia/lib32",
            identifier,
            "glxinfo",
            "-B",
        ]
    )
    return {
        "graphics": graphics.stdout + graphics.stderr,
        "nvidia_renderer_verified": (
            graphics.returncode == 0
            and "nvidia" in graphics.stdout.lower()
            and "llvmpipe" not in graphics.stdout.lower()
        ),
    }


def runtime_diagnostics(
    identifier: str, env: dict[str, str], selection: ImageSelection
) -> dict[str, Json]:
    """Verify runtime/persistent identities before inspecting session processes."""
    contract = record(
        decode(docker("exec", identifier, "/bin/cat", "/run/gow-full-x86-session.json"))
    )
    uid, gid = str(contract["puid"]), str(contract["pgid"])
    if not uid.isdigit() or not gid.isdigit() or contract.get("display") != ":0":
        fail("invalid runtime identity/display contract")
    auth = text(contract.get("xauthority"))
    # This is validation of the runtime's private Xauthority contract, not creation.
    if not re.fullmatch(r"/tmp/gow-full-x86-[A-Za-z0-9_-]+/Xauthority", auth):  # noqa: S108
        fail("unexpected private Xauthority location")
    link = docker("exec", identifier, "/usr/bin/readlink", "/userdata").strip()
    if link != "/home/retro/userdata":
        fail("userdata does not resolve through native home")
    marker = record(
        decode(
            docker(
                "exec", identifier, "/bin/cat", "/home/retro/.gow-full-x86-state.json"
            )
        )
    )
    if (
        marker != {"release": selection.release, "puid": int(uid), "pgid": int(gid)}
        or env.get("PUID", "1000") != uid
        or env.get("PGID", "1000") != gid
    ):
        fail("persistent/runtime identity differs from Wolf injection")
    return {
        "session_contract": contract,
        "userdata_link": link,
        "state_marker": marker,
        "processes": docker("exec", identifier, "/bin/ps", "-eo", "pid,ppid,comm"),
        **_graphics_diagnostics(identifier, uid, gid, auth),
    }
