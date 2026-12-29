"""Real private stream and source-file writers for runtime evidence tests."""

import ctypes
import os
import select
import signal
import sys
from contextlib import suppress
from pathlib import Path


def source_tree(source: Path, mode: str) -> None:
    """Wait as stock, while an emulator can leave a separate log writer behind."""
    pid = os.fork()
    if pid != 0:
        _, status = os.waitpid(pid, 0)
        raise SystemExit(os.waitstatus_to_exitcode(status))
    if mode == "private" and ctypes.CDLL(None).prctl(4, 0, 0, 0, 0):
        message = "Private writer dumpability setup failed"
        raise RuntimeError(message)
    with source.open("ab", buffering=0) as log:
        log.write(b"early renderer evidence\n")
        os.write(1, f"ready {os.getpid()}\n".encode("ascii"))
        os.read(0, 1)
        if mode == "crowded":
            for _ in range(5):
                if os.fork() == 0:
                    os.close(1)
                    os.close(2)
                    os.read(0, 1)
                    return
            return
        if mode in ("direct-signaled", "direct-nonzero"):
            finish_direct_orphan(mode)
            return
        if mode in {"orphan", "rotate", "signaled", "nonzero"}:
            if os.fork() != 0:
                return
            log.close()
            os.write(1, f"orphan {os.getpid()}\n".encode("ascii"))
            os.close(1)
            os.close(2)
            finish_orphan(source, mode)
        else:
            log.write(b"settled renderer evidence\n")


def finish_direct_orphan(mode: str) -> None:
    """Leave a waitable orphan before the original launcher can exit."""
    pid = os.fork()
    if pid != 0:
        with os.fdopen(os.pidfd_open(pid), "rb") as pin:
            # Observe exit without consuming it; the supervisor adopts the zombie.
            if select.select([pin], [], [], 2)[0]:
                return
        message = "Fixture orphan did not exit"
        raise RuntimeError(message)
    # Report the actual child and kernel start tick independently of the reaper.
    start = Path("/proc/self/stat").read_bytes().rsplit(b")", 1)[1].split()[19]
    os.write(1, f"orphan {os.getpid()} ".encode("ascii") + start + b"\n")
    if mode == "direct-signaled":
        signal.raise_signal(signal.SIGTERM)
    os._exit(17)


def finish_orphan(source: Path, mode: str) -> None:
    """Wait for the fixture's release, then write, rotate or exit with failure."""
    os.read(0, 1)
    if mode == "signaled":
        signal.raise_signal(signal.SIGTERM)
    if mode == "nonzero":
        raise SystemExit(17)
    if mode == "rotate":
        source.rename(source.with_suffix(".old"))
        source.write_bytes(b"rotated renderer evidence\n")
        return
    with source.open("ab") as reopened:
        reopened.write(b"settled renderer evidence\n")


def lookup_fallback() -> None:
    """Let a different child actually run, then return without a lookup refusal."""
    child = os.fork()
    if child == 0:
        os.write(1, b"Fallback game ran\n")
        os._exit(0)
    os.waitpid(child, 0)
    raise SystemExit(0)


def lookup_refusal() -> None:
    """Act as the selected launcher at the real argv, output and wait seams."""
    release, scenario, expected_rom, launcher, *arguments = sys.argv[2:]
    expected_launcher = (
        "/usr/bin/emulatorlauncher" if release == "43.1" else "/usr/bin/batocera-launch"
    )
    system = arguments[1]
    if launcher != expected_launcher or arguments != [
        "-system",
        system,
        "-rom",
        expected_rom,
        "-emulator",
        "gow-native-absent",
        "-core",
        {"nes": "fceumm", "mrboom": "mrboom"}[system],
    ]:
        message = "Launcher request changed the selected path, media or core"
        raise SystemExit(message)
    error = (
        b"configgen.exceptions.BatoceraException: No generator found for emulator "
        b"gow-native-absent"
        b"\n2026-12-11 08:34:20,003 DEBUG (emulatorlauncher.py:686):launch "
        b"Exiting configgen with status 250"
        if release == "43.1"
        else (
            b"    |     raise UnknownEmulator\n"
            b"    | batocera_launch.exceptions.UnknownEmulator\n"
            b"    +------------------------------------\n"
            b"[2026-12-11 08:11:27] [DEBUG  ] (batocera_launch.launch:launch:87): "
            b"Exiting batocera-launch with status 203"
        )
    )
    if scenario == "echo":
        error = (
            b"    |     raise UnknownEmulator\n"
            b"    +------------------------------------"
        )
    elif scenario == "clipped":
        os.write(
            1, b"unclassified stdout \x00\xff\n" + b"omitted middle bytes\n" * 4096
        )
    code = 17 if scenario == "wrong-code" else 250 if release == "43.1" else 203
    if scenario == "fallback":
        lookup_fallback()
    if scenario == "cleanup":
        signal.signal(signal.SIGTERM, lambda _signum, _frame: sys.exit(code))
    os.write(1, b"unclassified stdout \x00\xff\n")
    os.write(2, error + b"\n")
    if scenario == "unrelated":
        os.write(2, b"OSError: launcher failed at a different operation\n")
    if scenario == "cleanup":
        while True:
            signal.pause()
    if scenario == "signal":
        signal.raise_signal(signal.SIGTERM)
    raise SystemExit(0 if scenario == "zero" else code)


def main() -> None:
    """Write bytes before exit, or hold an actual source log until released."""
    action = sys.argv[1]
    if action == "overflow":
        os.write(1, b"original-head\x00\xff\n")
        for _ in range(144):
            os.write(1, b"middle bytes\n" * 8192)
        os.write(1, b"original-tail\xff\x00\n")
    elif action == "source-tree":
        source_tree(Path(sys.argv[2]), sys.argv[3])
    elif action == "source-log":
        with Path(sys.argv[2]).open("ab") as log:
            log.write(b"early renderer evidence\n")
            log.flush()
            os.write(1, b"ready\n")
            sys.stdin.buffer.readline()
    elif action == "stock-identity":
        # Use the kernel's pre-interpreter env, not Python's coerced locale.
        original = Path("/proc/self/environ").read_bytes().split(b"\0")
        entries = list(Path("/proc/self/fd").iterdir())
        channels = []
        for path in entries:
            if int(path.name) > 2:
                with suppress(FileNotFoundError):
                    channels.append(str(path.readlink()))
        identity = (
            original[:-1],
            channels,
            os.getresuid(),
            os.getresgid(),
            os.getgroups(),
            str(Path.cwd()),
            sys.argv[3:],
        )
        os.write(1, (repr(identity) + "\n").encode("ascii"))
        code = int(sys.argv[2])
        if code < 0:
            os.kill(os.getpid(), -code)
        raise SystemExit(code)
    elif action == "metadata":
        os.write(1, bytes.fromhex(sys.argv[2]))
        os.write(2, bytes.fromhex(sys.argv[3]))
        raise SystemExit(int(sys.argv[4]))
    else:
        message = "Unknown runtime evidence child action"
        raise ValueError(message)


if __name__ == "__main__":
    if sys.argv[1] == "lookup-refusal":
        lookup_refusal()
    else:
        main()
