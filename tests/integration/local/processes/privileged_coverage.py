"""Carry existing Coverage subprocess measurement across test-only UID changes.

Run with -I -S under the explicitly granted local sudo fixture. This coordinator
executes no application code. Its child uses the normal site bootstrap and the
same serialized Coverage configuration, with only its private output relocated.
Root reclaims every shard after the child and its owned descendants have exited;
the existing pytest contribution audit remains the sole combination authority.
"""

import os
import site
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture_command(
    sudo: str, /, *command: str, application_uid: int = 1000
) -> list[str]:
    """Preserve measurement only, selecting the fixed fixture's confined UID."""
    if "COVERAGE_PROCESS_CONFIG" not in os.environ:
        return [sudo, "-n", *command]
    return [
        sudo,
        "-n",
        "--preserve-env=COVERAGE_PROCESS_CONFIG",
        sys.executable,
        "-I",
        "-S",
        str(Path(__file__).resolve()),
        str(os.getuid()),
        str(os.getgid()),
        str(application_uid),
        *command,
    ]


def run_fixture(uid: int, gid: int, application_uid: int, command: list[str]) -> int:
    """Keep contributions private without granting the app evidence access."""
    serialized = os.environ.pop("COVERAGE_PROCESS_CONFIG", None)
    if serialized is None:
        return subprocess.run(command, check=False).returncode  # noqa: S603 - explicit maintained test fixture command.
    # -S prevents this stdlib coordinator from starting an unneeded collector.
    # Resolve the selected interpreter's installed Coverage, not a production path.
    site.main()
    from coverage.config import CoverageConfig  # noqa: PLC0415 - available only after isolated interpreter site initialization.
    from coverage.data import combinable_files  # noqa: PLC0415 - same pinned Coverage subprocess/combination convention.

    config = CoverageConfig.deserialize(serialized)
    destination = Path(config.data_file)
    with tempfile.TemporaryDirectory(
        prefix="gow-fixture-coverage-", dir="/run"
    ) as root:
        directory = Path(root)
        directory.chmod(0o755)
        output = directory / "application"
        output.mkdir(mode=0o700)
        os.chown(output, application_uid, application_uid)
        config.data_file = str(output / ".coverage")
        environment = dict(os.environ, COVERAGE_PROCESS_CONFIG=config.serialize())
        result = subprocess.run(  # noqa: S603 - explicit maintained test fixture command, no shell.
            command, env=environment, check=False
        )
        fragments = combinable_files(config.data_file)
        if not fragments:
            message = "Measured privileged fixture produced no coverage contribution"
            raise RuntimeError(message)
        for name in fragments:
            source = Path(name)
            target = destination.with_name(source.name)
            with source.open("rb") as incoming:
                descriptor = os.open(
                    target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                )
                with os.fdopen(descriptor, "wb") as outgoing:
                    outgoing.write(incoming.read())
                    os.fchown(outgoing.fileno(), uid, gid)
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(
        run_fixture(
            uid=int(sys.argv[1]),
            gid=int(sys.argv[2]),
            application_uid=int(sys.argv[3]),
            command=sys.argv[4:],
        )
    )
