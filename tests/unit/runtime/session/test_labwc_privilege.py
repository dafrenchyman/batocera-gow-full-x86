"""Observe stock loader handoff and compositor-only parent-pointer preparation."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.session import labwc_environment, labwc_services
from batocera_gow.runtime.session.labwc_services import privilege_command

EXECUTABLE_FIXTURES = Path(__file__).with_name("executable_fixtures")


@pytest.mark.parametrize(
    "loader_values",
    [
        {
            "LD_PRELOAD": "libm.so.6",
            "LD_LIBRARY_PATH": "/operator/application libs/$LIB:/another-path",
        },
        {},
        {"LD_PRELOAD": "", "LD_LIBRARY_PATH": ""},
        {"LD_PRELOAD": ""},
        {"LD_LIBRARY_PATH": "/operator/application libs/$LIB:/another-path"},
    ],
    ids=[
        "known-loader-values",
        "both-absent",
        "both-empty",
        "preload-only-empty",
        "library-path-only",
    ],
)
def test_stock_privilege_boundary_preserves_real_child_environment_and_exit(
    tmp_path: Path,
    loader_values: dict[str, str],
) -> None:
    """Only the stock child receives app loader values, including literal tokens."""
    bridge = tmp_path / "privilege-utility"
    shutil.copyfile(EXECUTABLE_FIXTURES / "privilege_utility.py", bridge)
    bridge.chmod(0o755)
    child = EXECUTABLE_FIXTURES / "loader_observer.py"
    original = {
        **loader_values,
        "GOW_BOUNDARY_VALUE": "literal $value; 'quoted' \"data\"",
        "LANG": "C.UTF-8",
    }
    unchanged = dict(original)
    command, utility_env = labwc_services.stock_privilege_invocation(
        privilege_prefix=privilege_command(
            executable=str(bridge),
            uid=1002,
            gid=1003,
            groups=(26, 303, 1003),
            command=[],
        ),
        command=[sys.executable, str(child)],
        env=original,
    )
    completed = subprocess.run(  # noqa: S603 - fixed owned fixture/child argv.
        command,
        env=utility_env,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert completed.returncode == 23
    assert completed.stderr == b"stock-child-stderr\n"
    assert json.loads(completed.stdout) == {
        **loader_values,
        "GOW_BOUNDARY_VALUE": "literal $value; 'quoted' \"data\"",
    }
    assert original == unchanged


@pytest.mark.parametrize("name", ["LD_PRELOAD", "LD_LIBRARY_PATH"])
def test_stock_privilege_boundary_rejects_embedded_nul_loader_value(name: str) -> None:
    """Cleaning the utility env must not silently discard an invalid child value."""
    command, utility_env = labwc_services.stock_privilege_invocation(
        privilege_prefix=privilege_command(
            executable=sys.executable,
            uid=1002,
            gid=1003,
            groups=(1003,),
            command=[],
        ),
        command=[sys.executable, str(EXECUTABLE_FIXTURES / "exit_status.py")],
        env={name: "/invalid\0library"},
    )
    with pytest.raises(ValueError, match="embedded null"):
        subprocess.run(  # noqa: S603 - fixed Python test argv; no shell.
            command,
            env=utility_env,
            capture_output=True,
            timeout=5,
            check=False,
        )


@pytest.mark.parametrize("original", [None, "", "libm.so.6"])
def test_parent_pointer_preparation_scopes_loader_after_privilege(
    tmp_path: Path,
    original: str | None,
) -> None:
    """Required metadata prepares only LabWC; the utility never loads the helper."""
    binary = tmp_path / "labwc"
    binary.write_text(
        "#!/bin/sh\nprintf 'labwc 0.20.2 (+xwayland) wlroots-0.20.2\\n'\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    helper = tmp_path / "parent-pointer.so"
    helper.write_bytes(b"fixture library path")
    environment = {} if original is None else {"LD_PRELOAD": original}
    prepared = labwc_environment.prepare_parent_pointer(
        env=environment,
        library=helper,
        executable=binary,
    )
    command, utility = labwc_services.stock_privilege_invocation(
        privilege_prefix=["/privilege", "--"],
        command=[str(binary)],
        env=prepared,
    )
    assert "LD_PRELOAD" not in utility
    assert command[-1] == str(binary)
    assert "LD_PRELOAD=" + str(helper) + (":" + original if original else "") in command
    assert prepared.get("GOW_PARENT_POINTER_ORIGINAL_PRELOAD") == original
    assert environment == ({} if original is None else {"LD_PRELOAD": original})


@pytest.mark.parametrize(
    "version",
    [
        "labwc 0.20.3 (+xwayland) wlroots-0.20.2",
        "labwc 0.20.2 (+xwayland) wlroots-0.20.3",
        "labwc 0.20.2",
        "unknown",
    ],
)
def test_parent_pointer_preparation_refuses_unsupported_metadata(
    tmp_path: Path,
    version: str,
) -> None:
    """An unknown public API pairing refuses without claiming binary provenance."""
    binary = tmp_path / "labwc"
    binary.write_text("#!/bin/sh\nprintf '%s\\n' '" + version + "'\n", encoding="utf-8")
    binary.chmod(0o755)
    helper = tmp_path / "parent-pointer.so"
    helper.write_bytes(b"fixture library path")
    environment = {"LD_PRELOAD": "libm.so.6", "UNRELATED": "preserved"}
    original = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    with pytest.raises(RuntimeError):
        labwc_environment.prepare_parent_pointer(
            env=environment, library=helper, executable=binary
        )
    assert environment == {"LD_PRELOAD": "libm.so.6", "UNRELATED": "preserved"}
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == original


def test_parent_pointer_preparation_refuses_missing_library(tmp_path: Path) -> None:
    """Missing compilation/staging cannot silently restore duplicate pointer motion."""
    with pytest.raises(RuntimeError, match="library"):
        labwc_environment.prepare_parent_pointer(
            env={},
            library=tmp_path / "missing",
            executable=tmp_path / "not-run",
        )


def test_privilege_drop_preserves_exact_identity_and_excludes_root_group() -> None:
    """The setpriv command does not give native actors input-producer authority."""
    result = privilege_command(
        executable="/nix/store/common/bin/setpriv",
        uid=1002,
        gid=1003,
        groups=(26, 303, 1003),
        command=("/usr/bin/labwc", "-d"),
    )
    assert result == [
        "/nix/store/common/bin/setpriv",
        "--reuid",
        "1002",
        "--regid",
        "1003",
        "--groups",
        "26,303,1003",
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--bounding-set=-all",
        "--no-new-privs",
        "--",
        "/usr/bin/labwc",
        "-d",
    ]
    with pytest.raises(ValueError, match="unprivileged"):
        privilege_command(
            executable="/common/setpriv",
            uid=1002,
            gid=1003,
            groups=(0, 1003),
            command=("/usr/bin/labwc",),
        )
