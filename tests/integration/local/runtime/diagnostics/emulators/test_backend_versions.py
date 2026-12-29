"""Test backend versions."""

import json
import subprocess
import sys

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import FAILURE_EXIT, HELPERS


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        (
            (
                "RetroArch - Frontend for libretro\n"
                "Version: 1.22.2 May 29 2026\n"
                "Compiler: GCC (13.3.0) 64-bit\n"
            ),
            "1.22.2",
        ),
        ("Version: 1.23.0 Jun 1 2027\n", "1.23.0"),
        ("Compiler: GCC (13.3.0) 64-bit\nMay 29 2026\n", None),
        ("RetroArch v1.22.2\n", None),
        ("Version: \n", None),
        ("Version: 1.22 May 29 2026\n", None),
        ("Version: 1.22.2junk May 29 2026\n", None),
        ("Version: 1.22.2 May 29 2026 unexpected\n", None),
        ("diagnostic Version: 1.22.2 May 29 2026\n", None),
        (
            "Version: 1.22.2 May 29 2026\nVersion: 1.23.0 Jun 1 2027\n",
            None,
        ),
        (
            "Version: 1.22.2 May 29 2026\nVersion: 1.22.2 May 29 2026\n",
            None,
        ),
        ("Version: 1.22.2 May 29 2026\nVersion: malformed\n", None),
        ("", None),
    ],
)
def test_stock_version_metadata_is_explicit_unique_and_not_compiler_or_date(
    metadata: str, expected: str | None
) -> None:
    """Parse observed stock output without invoking RetroArch or loading a core."""
    completed = subprocess.run(  # noqa: S603  # Fixed parser; metadata is argv data.
        [sys.executable, "-I", str(HELPERS / "parse_retroarch_version.py"), metadata],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    if expected is None:
        assert completed.returncode == FAILURE_EXIT, completed.stderr
        assert json.loads(completed.stdout) == {"status": "nonpassing"}
    else:
        assert completed.returncode == 0, completed.stderr
        assert json.loads(completed.stdout) == {"version": expected}


DUCKSTATION_RETAINED_STDERR = (
    'Detected locale "C" with character encoding "ANSI_X3.4-1968", '
    "which is not UTF-8.\n"
    "Qt depends on a UTF-8 locale, but has failed to switch to one.\n"
    "If this causes problems, reconfigure your locale. See the locale(1) manual\n"
    "for more information.\n"
    "DuckStation Version  ()\n"
    "https://github.com/stenzek/duckstation\n\n"
)


@pytest.mark.parametrize(
    ("metadata", "code", "expected"),
    [
        ("DuckStation Version  ()\n", 1, ("DuckStation Version  ()", "", "")),
        (
            DUCKSTATION_RETAINED_STDERR,
            1,
            ("DuckStation Version  ()", "", ""),
        ),
        (
            (
                "diagnostic before\nDuckStation Version v0.1-7294 (synthetic)\n"
                "https://github.com/stenzek/duckstation\n"
            ),
            1,
            ("DuckStation Version v0.1-7294 (synthetic)", "v0.1-7294", "synthetic"),
        ),
        ("DuckStation Version  ()\n", 0, None),
        ("DuckStation Version  ()\n", 2, None),
        ("", 1, None),
        ("Qt diagnostic\nhttps://github.com/stenzek/duckstation\n", 1, None),
        ("DuckStation Version v0.1-7294\n", 1, None),
        ("DuckStation Version  () unexpected\n", 1, None),
        ("diagnostic DuckStation Version  ()\n", 1, None),
        ("DuckStation Version  ()\nDuckStation Version  ()\n", 1, None),
        (
            "DuckStation Version  ()\nDuckStation Version v0.1-7294 (synthetic)\n",
            1,
            None,
        ),
        ("DuckStation Version  ()\nDuckStation Version malformed\n", 1, None),
        ("DuckStation Version malformed\nDuckStation Version  ()\n", 1, None),
        (" DuckStation Version  ()\n", 1, None),
        ("DuckStation Version  ()\n DuckStation Version malformed\n", 1, None),
    ],
)
def test_duckstation_reports_real_blank_scm_without_package_version_fallback(
    metadata: str, code: int, expected: tuple[str, str, str] | None
) -> None:
    """Exercise parser truth without running Qt or mistaking informational exit1."""
    completed = subprocess.run(  # noqa: S603  # Fixed parser; metadata is argv data.
        [
            sys.executable,
            "-I",
            str(HELPERS / "parse_duckstation_version.py"),
            metadata,
            str(code),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    expected_exit = 0 if expected is not None else FAILURE_EXIT
    assert completed.returncode == expected_exit, completed.stderr
    observed = record(json.loads(completed.stdout))
    if expected is not None:
        output, tag, branch = expected
        assert observed == {
            "argument": "-version",
            "exit_code": 1,
            "output": output,
            "tag": tag,
            "branch": branch,
        }
    else:
        assert observed == {"status": "nonpassing"}


@pytest.mark.parametrize(
    ("stdout", "stderr", "valid"),
    [
        ("", DUCKSTATION_RETAINED_STDERR, True),
        ("DuckStation Version  ()", "Qt diagnostic", True),
        ("DuckStation Version ", " ()\n", False),
        ("DuckStation Version  (", ")\n", False),
        ("DuckStation Version  ()", "DuckStation Version malformed\n", False),
        ("DuckStation Version  ()", "DuckStation Version  ()\n", False),
    ],
)
def test_duckstation_identity_keeps_stream_boundaries_and_only_safe_metadata(
    stdout: str, stderr: str, *, valid: bool
) -> None:
    """Preserve stream boundaries and safe metadata through the identity caller."""
    completed = subprocess.run(  # noqa: S603  # Fixed identity-observation fixture.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_duckstation_identity.py"),
            stdout,
            stderr,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == (0 if valid else FAILURE_EXIT), completed.stderr
    observed = record(json.loads(completed.stdout))
    if valid:
        assert observed["variant"] == "duckstation-qt"
        assert observed["executable"] == "/usr/bin/duckstation-qt"
        assert observed["reported_version"] == {
            "argument": "-version",
            "exit_code": 1,
            "output": "DuckStation Version  ()",
            "tag": "",
            "branch": "",
        }
        assert isinstance(observed["package_source"], dict)
        assert "Qt" not in completed.stdout
        assert "ANSI_X3.4" not in completed.stdout
    else:
        assert observed == {"status": "nonpassing"}


XEMU_METADATA = (
    "xemu_version: 0.8.134\n"
    "xemu_commit: fc9980d2962cbec656253106ea2e121fab1e68d4\n"
    "xemu_date: Fri May 29 06:08:30 AM UTC 2026\n"
)


@pytest.mark.parametrize(
    ("output", "code", "valid"),
    [
        (XEMU_METADATA, 0, True),
        (
            "SDL diagnostic\n" + XEMU_METADATA + "QEMU emulator version 10.0.2\n",
            0,
            True,
        ),
        (XEMU_METADATA, 1, False),
        ("QEMU emulator version 10.0.2\n", 0, False),
        ("", 0, False),
        (XEMU_METADATA.replace("0.8.134", "v0.8.134"), 0, False),
        (
            XEMU_METADATA.replace(
                # pragma: allowlist nextline secret
                "fc9980d2962cbec656253106ea2e121fab1e68d4",
                "unknown",
            ),
            0,
            False,
        ),
        (XEMU_METADATA.replace("Fri May", "private date"), 0, False),
        (XEMU_METADATA + "xemu_version: 0.8.134\n", 0, False),
        (XEMU_METADATA + "xemu_commit: malformed\n", 0, False),
        (" " + XEMU_METADATA, 0, False),
        ("private prefix " + XEMU_METADATA, 0, False),
        (XEMU_METADATA + "xemu_date: malformed\n", 0, False),
        ("x" * 65536 + "\n" + XEMU_METADATA, 0, False),
    ],
)
def test_xemu_metadata_requires_successful_unique_bounded_runtime_records(
    output: str, code: int, *, valid: bool
) -> None:
    """The real headless identity records are not a successful helper observation."""
    completed = subprocess.run(  # noqa: S603  # Fixed parser; metadata is argv data.
        [
            sys.executable,
            "-I",
            str(HELPERS / "parse_xemu_version.py"),
            output,
            str(code),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    observed = record(json.loads(completed.stdout))
    if valid:
        assert completed.returncode == 0
        assert observed == {
            "argument": "-version",
            "exit_code": 0,
            "disposable_config": True,
            "version": "0.8.134",
            # pragma: allowlist nextline secret
            "revision": "fc9980d2962cbec656253106ea2e121fab1e68d4",
            "date": "Fri May 29 06:08:30 AM UTC 2026",
        }
    else:
        assert completed.returncode == FAILURE_EXIT
        assert observed == {"status": "nonpassing"}
