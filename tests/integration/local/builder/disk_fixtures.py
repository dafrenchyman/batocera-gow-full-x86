"""Model bounded external disk readers, not real filesystem acceptance.

SquashFS, GPT and libguestfs responses are synthetic. Archive, copy and
metadata operations still use host tools against disposable paths only.
"""

import json
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, Unpack

import pytest

from batocera_gow.builder.stock import assembly, geometry, process


class SpawnOptions(TypedDict, total=False):
    """Describe the subprocess options accepted by the synthetic disk reader."""

    stdout: int | None
    stderr: int | None
    stdin: int | None
    text: bool
    env: Mapping[str, str] | None


@dataclass
class DiskTools:
    """Model only external disk readers, delegating archive/copy work to host tools."""

    boot: Path
    secondary: Path
    main: Path
    share: Path
    filesystem: str = "ext4"
    listing_status: int = 0

    def read(
        self,
        command: Sequence[str],
        *,
        text: bool = False,
        env: Mapping[str, str] | None = None,
    ) -> str:
        """Return a two-partition device transcript or its selected filesystem."""
        del text, env
        if command[0] == "/usr/sbin/sfdisk":
            return json.dumps(
                {
                    "partitiontable": {
                        "label": "gpt",
                        "unit": "sectors",
                        "sectorsize": 512,
                        "firstlba": 1,
                        "lastlba": 14,
                        "partitions": [
                            {
                                "start": 2,
                                "size": 4,
                                "type": geometry.EFI_TYPE,
                                "name": "BOOT",
                            },
                            {
                                "start": 6,
                                "size": 8,
                                "type": geometry.LINUX_TYPE,
                                "name": "SHARE",
                            },
                        ],
                    }
                }
            )
        if command[0] == "/usr/sbin/blkid":
            return (
                "vfat\n"
                if command[command.index("-O") + 1] == "1024"
                else self.filesystem + "\n"
            )
        if command[0] == "/usr/bin/guestfish":
            return self.filesystem + "\n"
        if command[0] == "/usr/bin/mdir":
            return "".join(
                "::/" + path.relative_to(self.boot).as_posix() + "\n"
                for path in self.boot.rglob("*")
            )
        raise AssertionError(command)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Install bounded process transcripts, preserving real tar and rsync."""
        original_run, original_popen = process.run, subprocess.Popen

        def run(
            command: Sequence[str | Path],
            *,
            stdin_text: str | None = None,
            env: Mapping[str, str] | None = None,
        ) -> subprocess.CompletedProcess[str]:
            argv = [str(item) for item in command]
            if argv[0] == "mcopy":
                shutil.copytree(
                    self.boot, Path(argv[-1]), dirs_exist_ok=True, symlinks=True
                )
            elif argv[0] == "unsquashfs":
                source = (
                    self.secondary
                    if Path(argv[-1]).name == "rufomaculata"
                    else self.main
                )
                shutil.copytree(source, Path(argv[argv.index("-d") + 1]), symlinks=True)
            elif argv[0] == "guestfish":
                destination = Path(argv[argv.index("tar-out") + 2])
                original_run(
                    [
                        "tar",
                        "--create",
                        "--file",
                        destination,
                        "--directory",
                        self.share,
                        "--format=posix",
                        "--numeric-owner",
                        "--xattrs",
                        "--xattrs-include=*",
                        ".",
                    ]
                )
            else:
                return original_run(command, stdin_text=stdin_text, env=env)
            return subprocess.CompletedProcess(argv, 0, "", "")

        def spawn(
            command: Sequence[str],
            **options: Unpack[SpawnOptions],
        ) -> subprocess.Popen[str]:
            argv = list(command)
            if argv[0] == "/usr/bin/unsquashfs":
                argv = [
                    sys.executable,
                    str(
                        Path(__file__).parent
                        / "executable_fixtures/squashfs_listing.py"
                    ),
                    str(self.listing_status),
                ]
            return original_popen(
                argv,
                stdout=options.get("stdout"),
                stderr=options.get("stderr"),
                stdin=options.get("stdin"),
                text=True,
                env=options.get("env"),
            )

        monkeypatch.setattr(subprocess, "check_output", self.read)
        monkeypatch.setattr(subprocess, "Popen", spawn)
        monkeypatch.setattr(assembly, "run", run)
