"""Read real original-owned bootstrap operands without exporting private data."""

import base64
import json
import os
import select
import signal
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.host.native_integration import sanitize
from batocera_gow.host.native_remote import record, sequence
from batocera_gow.runtime import native_diagnostics
from batocera_gow.runtime.diagnostics import xenia_bootstrap
from batocera_gow.runtime.input_transport import process_stat

_HELPER = Path(__file__).with_name("emulator_probe_helpers") / "bootstrap_process.py"


@pytest.fixture
def bootstrap_tree(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[subprocess.Popen[bytes], int]]:
    """Own and reap both launcher and descendant using explicit readiness."""
    mode = str(getattr(request, "param", "normal"))
    log = tmp_path / "fixed-canary-prefix" / "xenia.log"
    log.parent.mkdir(mode=0o700)
    log.write_bytes(b"i> 00000001 fixture producer initialized\n")
    monkeypatch.setattr(xenia_bootstrap, "_XENIA_LOG", log, raising=False)
    stdin_path = tmp_path / "fixed-cache" / "vc_redist.x86.exe"
    if mode == "cache-stdin":
        stdin_path.parent.mkdir(mode=0o700)
        stdin_path.write_bytes(b"private fixed installer input")
    launcher = subprocess.Popen(  # noqa: S603 - Maintained inert process/stdio fixture.
        [
            sys.executable,
            "-S",
            str(_HELPER),
            mode,
            "private-launcher-title",
            "x" * 5000
            if mode == "overflow"
            else "not-setup"
            if mode == "no-setup"
            else "winetricks",
            *([str(stdin_path)] if mode == "cache-stdin" else []),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={**os.environ, "PRIVATE_BOOTSTRAP_SENTINEL": "private-environment-value"},
    )
    try:
        assert launcher.stdout is not None
        child = int(launcher.stdout.readline())
        yield launcher, child
    finally:
        if launcher.stdin is not None:
            launcher.stdin.close()
        assert launcher.wait(timeout=5) == 0
        if launcher.stdout is not None:
            launcher.stdout.close()


@pytest.mark.parametrize("missing_cache", [False, True])
def test_bootstrap_reads_original_tree_and_fixed_cache_without_pipe_consumption(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    missing_cache: bool,
) -> None:
    """Installer tokens, kernel waits and pipe joins survive without argv/paths."""
    launcher, child = bootstrap_tree
    cache = tmp_path / "fixed-cache"
    cache.mkdir()
    (cache / "vc_redist.x86.exe").write_bytes(b"not an installer")
    if not missing_cache:
        (cache / "vc_redist.x64.exe").write_bytes(b"another fixture")
    monkeypatch.setattr(xenia_bootstrap, "_CACHE", cache)
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    assert result["status"] == ("partial" if missing_cache else "complete")
    assert result["tree_status"] == "complete"
    actors = [record(row) for row in sequence(result["actors"])]
    assert {row["pid"] for row in actors} == {launcher.pid, child}
    installer = next(row for row in actors if row["pid"] == child)
    assert installer["tokens"] == ["vc_redist.x86.exe"]
    assert installer["parent"] == launcher.pid
    assert record(sequence(installer["stdio"])[0])["kind"] == "pipe"
    assert result["pipe_bytes_read"] is False
    files = record(record(result["cache"])["files"])
    assert record(files["vc_redist.x86.exe"])["size"] == 16
    assert record(files["vc_redist.x64.exe"])["status"] == (
        "missing" if missing_cache else "observed"
    )
    encoded = json.dumps(result)
    for private in (
        "private-launcher-title",
        "private-child-title",
        "private-environment-value",
        str(tmp_path),
    ):
        assert private not in encoded
    assert (
        sanitize({**result, "environment": {"private": "private-environment-value"}})
        == result
    )
    assert launcher.poll() is None


def test_bootstrap_retains_only_unique_setup_leaf_operands_privately(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int], tmp_path: Path
) -> None:
    """Ordered kernel argv and executable bytes belong only to the admitted leaf."""
    launcher, child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    leaf = record(result["setup_leaf"])
    assert leaf["status"] == "observed"
    assert leaf["pid"] == child
    assert result["raw_argv_retained"] is True
    assert leaf["private_bytes_in_summary"] is False
    assert leaf["before"] == leaf["after"]
    chain = [record(row) for row in sequence(leaf["before"])]
    assert [row["pid"] for row in chain] == [launcher.pid, child]
    assert all(row["uids"] == [os.getuid()] * 4 for row in chain)
    assert all(row["pidfd_live"] is True for row in chain)
    artifact = tmp_path / "xenia-failure-setup-leaf-private.json"
    retained = record(json.loads(artifact.read_bytes()))
    argv = base64.b64decode(str(retained["argv_nul_base64"]))
    executable = base64.b64decode(str(retained["executable_base64"]))
    assert argv.split(b"\0") == [
        os.fsencode(sys.executable),
        b"-S",
        os.fsencode(_HELPER),
        b"child",
        b"vc_redist.x86.exe",
        b"private-child-title",
        b"",
    ]
    assert executable == os.fsencode(Path(f"/proc/{child}/exe").readlink())
    assert len(argv) + len(executable) <= 4096
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert "private-child-title" not in json.dumps(result)
    assert "base64" not in json.dumps(result)
    assert launcher.poll() is None


@pytest.mark.parametrize(
    ("bootstrap_tree", "expected_tree"),
    [
        ("no-setup", "complete"),
        ("multiple", "complete"),
        ("leaf-overflow", "partial"),
        ("leaf-permission", "partial"),
    ],
    indirect=["bootstrap_tree"],
)
def test_bootstrap_refuses_nonunique_or_unreadable_setup_leaf(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    expected_tree: str,
) -> None:
    """No fallback finder or truncated raw operands may escape a partial tree."""
    launcher, _child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["tree_status"] == expected_tree
    assert record(result["setup_leaf"])["status"] == "unknown"
    assert result["raw_argv_retained"] is False
    assert not (tmp_path / "xenia-failure-setup-leaf-private.json").exists()
    assert record(result["xenia_log"])["status"] == "observed"
    assert "private-" not in json.dumps(result)
    assert launcher.poll() is None


@pytest.mark.parametrize("bootstrap_tree", ["cache-stdin"], indirect=True)
def test_bootstrap_joins_regular_leaf_stdin_to_fixed_cache_without_reading_it(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An exact inode join names only the already-admitted fixed cache operand."""
    launcher, _child = bootstrap_tree
    cache = tmp_path / "fixed-cache"
    monkeypatch.setattr(xenia_bootstrap, "_CACHE", cache)
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    leaf = record(result["setup_leaf"])
    assert leaf["status"] == "observed"
    assert leaf["stdin_cache_matches"] == ["vc_redist.x86.exe"]
    assert record(sequence(leaf["stdio"])[0])["kind"] == "regular"
    assert "private fixed installer input" not in json.dumps(result)
    retained = (tmp_path / "xenia-failure-setup-leaf-private.json").read_bytes()
    assert base64.b64encode(b"private fixed installer input") not in retained


def test_bootstrap_refuses_leaf_exit_during_private_operand_read(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real descendant death invalidates the private bracket, not the saved log."""
    launcher, child = bootstrap_tree
    original = xenia_bootstrap._read  # noqa: SLF001 - Real process death at the external proc-read boundary.
    count = 0
    descriptor = os.pidfd_open(child)

    def disappear(path: Path) -> bytes:
        nonlocal count
        if path == Path(f"/proc/{child}/cmdline"):
            count += 1
            if count == 2:
                os.kill(child, signal.SIGTERM)
                assert select.select([descriptor], [], [], 2)[0]
        return original(path)

    monkeypatch.setattr(xenia_bootstrap, "_read", disappear)
    try:
        result = xenia_bootstrap.snapshot(
            (launcher.pid, process_stat(launcher.pid)[1]),
            owner_pid=os.getpid(),
            directory=tmp_path,
        )
        assert count == 2
        assert record(result["setup_leaf"])["status"] == "unknown"
        assert result["raw_argv_retained"] is False
        assert not (tmp_path / "xenia-failure-setup-leaf-private.json").exists()
        assert record(result["xenia_log"])["status"] == "observed"
        assert launcher.poll() is None
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("bootstrap_tree", ["leaf-exec"], indirect=True)
def test_bootstrap_refuses_same_pin_exec_changing_private_leaf_argv(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real same-executable exec cannot lend its old argv to a valid new pin."""
    launcher, child = bootstrap_tree
    original = xenia_bootstrap._read  # noqa: SLF001 - Trigger a real exec at the proc-read boundary.
    count = 0

    def replace(path: Path) -> bytes:
        nonlocal count
        data = original(path)
        if path == Path(f"/proc/{child}/cmdline"):
            count += 1
            if count == 2:
                assert launcher.stdin is not None
                assert launcher.stdout is not None
                launcher.stdin.write(b"x")
                launcher.stdin.flush()
                assert launcher.stdout.readline() == b"changed\n"
        return data

    monkeypatch.setattr(xenia_bootstrap, "_read", replace)
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    assert count == 3
    assert b"private-replaced-argv\0" in original(Path(f"/proc/{child}/cmdline"))
    assert record(result["setup_leaf"])["status"] == "unknown"
    assert result["tree_status"] == "partial"
    assert result["raw_argv_retained"] is False
    assert not (tmp_path / "xenia-failure-setup-leaf-private.json").exists()
    assert record(result["xenia_log"])["status"] == "observed"


@pytest.mark.parametrize("symlink", [False, True])
def test_bootstrap_does_not_replace_existing_private_leaf_evidence(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    *,
    symlink: bool,
) -> None:
    """Exclusive publication refuses a real collision without following its link."""
    launcher, _child = bootstrap_tree
    artifact = tmp_path / "xenia-failure-setup-leaf-private.json"
    protected = tmp_path / "unrelated-private"
    protected.write_bytes(b"preserve prior evidence")
    if symlink:
        artifact.symlink_to(protected)
    else:
        artifact.write_bytes(b"preserve prior evidence")
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    assert record(result["setup_leaf"])["status"] == "unknown"
    assert result["raw_argv_retained"] is False
    assert artifact.read_bytes() == b"preserve prior evidence"
    assert protected.read_bytes() == b"preserve prior evidence"
    assert not artifact.with_name(artifact.name + ".partial").exists()


@pytest.mark.parametrize("component", ["parent", "cache"])
def test_bootstrap_does_not_follow_cache_parent_directory_symlinks(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    component: str,
) -> None:
    """Real symlinked parents cannot export metadata from another directory."""
    launcher, _child = bootstrap_tree
    outside = tmp_path / "private-outside-cache"
    target = outside / "vcrun2022"
    target.mkdir(parents=True)
    for name in ("vc_redist.x86.exe", "vc_redist.x64.exe"):
        (target / name).write_bytes(b"private-outside-installer")
    owned = tmp_path / "owned"
    owned.mkdir()
    parent = owned / "winetricks"
    cache = parent / "vcrun2022"
    if component == "parent":
        parent.symlink_to(outside, target_is_directory=True)
    else:
        parent.mkdir()
        cache.symlink_to(target, target_is_directory=True)
    monkeypatch.setattr(xenia_bootstrap, "_CACHE", cache)
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["tree_status"] == "complete"
    files = record(record(result["cache"])["files"])
    for value in files.values():
        metadata = record(value)
        assert metadata["status"] == "unknown"
        assert not {"device", "inode", "size"}.intersection(metadata)
    assert str(outside) not in json.dumps(result)


@pytest.mark.parametrize("bootstrap_tree", ["overflow", "permission"], indirect=True)
def test_bootstrap_preserves_real_overflow_and_permission_as_partial_unknown(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """A bounded command or unreadable executable cannot acquire invented facts."""
    launcher, _child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["errors"]
    assert result["actors"] == []
    assert "private-" not in json.dumps(result)


@pytest.mark.parametrize("fault", ["start", "owner", "missing"])
def test_bootstrap_refuses_changed_or_missing_original_pin(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    fault: str,
    tmp_path: Path,
) -> None:
    """Neither a stale identity nor a non-owned root authorizes a tree read."""
    launcher, _child = bootstrap_tree
    start = process_stat(launcher.pid)[1]
    pid = launcher.pid
    if fault == "missing":
        assert launcher.stdin is not None
        launcher.stdin.close()
        launcher.stdin = None
        assert launcher.wait(timeout=5) == 0
    result = xenia_bootstrap.snapshot(
        (pid, start + (1 if fault == "start" else 0)),
        owner_pid=os.getpid() + (1 if fault == "owner" else 0),
        directory=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["actors"] == []
    assert result["errors"]
    assert "xenia_log" not in result
    assert not (tmp_path / "xenia-failure-log-private.json").exists()


def test_existing_capture_child_retains_bootstrap_when_display_is_unavailable(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same bounded child retains setup evidence even before a Canary exists."""
    launcher, child = bootstrap_tree
    root = Path(__file__).resolve().parents[3]
    monkeypatch.setattr(
        native_diagnostics, "RUNTIME_ROOT", root / "build-assets/runtime"
    )
    monkeypatch.setenv("DISPLAY", ":65530")
    monkeypatch.setenv("PYTHONPATH", str(root / "src"))
    result = native_diagnostics.capture_checkpoint(
        path=tmp_path / "emulator-failure.png",
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
    )
    assert result["status"] == "invalid"
    assert result["captures"] == {}
    assert result["error"]
    bootstrap = record(result["bootstrap"])
    assert bootstrap["tree_status"] == "complete"
    assert {record(row)["pid"] for row in sequence(bootstrap["actors"])} == {
        launcher.pid,
        child,
    }
    assert "private-" not in json.dumps(result)
    assert not (tmp_path / "emulator-failure.png").exists()


def test_bootstrap_keeps_disappearing_descendant_partial_instead_of_a_wait_guess(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """An actual exit during the read invalidates its bracket and preserves errors."""
    launcher, child = bootstrap_tree
    payload = b"private actual Canary failure during child churn\n"
    xenia_bootstrap._XENIA_LOG.write_bytes(payload)  # noqa: SLF001 - Fixed external-file boundary.
    original = xenia_bootstrap._stdio  # noqa: SLF001 - Control an OS exit at the real read boundary.
    descriptor = os.pidfd_open(child)

    def disappear(root: Path) -> list[dict[str, object]]:
        if root.name == str(child):
            os.kill(child, signal.SIGTERM)
            assert select.select([descriptor], [], [], 2)[0]
        return original(root)

    monkeypatch.setattr(xenia_bootstrap, "_stdio", disappear)
    try:
        result = xenia_bootstrap.snapshot(
            (launcher.pid, process_stat(launcher.pid)[1]),
            owner_pid=os.getpid(),
            directory=tmp_path,
        )
        assert result["status"] == "partial"
        assert result["errors"]
        assert result["tree_status"] == "partial"
        assert launcher.poll() is None
        log = record(result["xenia_log"])
        assert log["status"] == "observed"
        retained = record(
            json.loads((tmp_path / "xenia-failure-log-private.json").read_bytes())
        )
        segment = record(sequence(retained["segments"])[0])
        assert base64.b64decode(str(segment["content_base64"])) == payload
        assert "private actual" not in json.dumps(result)
        assert "content_base64" not in json.dumps(result)
        assert (
            tmp_path / "xenia-failure-log-private.json"
        ).stat().st_mode & 0o777 == 0o600
        assert all(record(row)["pid"] != child for row in sequence(result["actors"]))
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("shape", ["whole", "large", "exact-boundary", "empty"])
def test_same_capture_keeps_private_bounded_head_tail_not_public_log_content(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    shape: str,
) -> None:
    """Actual private bytes survive, with no token-parser or public content."""
    launcher, _child = bootstrap_tree
    path = xenia_bootstrap._XENIA_LOG  # noqa: SLF001 - Fixed external-file boundary.
    payload = {
        "whole": b"private-title.iso\n!> unknown actual private failure",
        "large": b"PRIVATE-HEAD\n" + b"private-gap" * 10000 + b"\nPRIVATE-TAIL",
        "exact-boundary": b"x" * 65536,
        "empty": b"",
    }[shape]
    path.write_bytes(payload)
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    log = record(result["xenia_log"])
    clipped = len(payload) > 65536
    assert log["status"] == ("partial-head-tail" if clipped else "observed")
    assert log["clipped"] is clipped
    assert log["read_bytes"] == min(len(payload), 65536)
    assert log["gap_bytes"] == max(0, len(payload) - 65536)
    assert log["private_bytes_in_summary"] is False
    artifact = tmp_path / "xenia-failure-log-private.json"
    retained = record(json.loads(artifact.read_bytes()))
    segments = [record(row) for row in sequence(retained["segments"])]
    expected = [payload[:32768], payload[-32768:]] if clipped else [payload]
    assert [
        base64.b64decode(str(row["content_base64"])) for row in segments
    ] == expected
    assert [row["offset"] for row in segments] == (
        [0, len(payload) - 32768] if clipped else [0]
    )
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert artifact.parent.stat().st_mode & 0o777 == 0o700
    encoded = json.dumps(result)
    for private in (
        "private-title",
        "PRIVATE-HEAD",
        "PRIVATE-TAIL",
        "content_base64",
        str(path),
    ):
        assert private not in encoded


@pytest.mark.parametrize(
    "shape",
    [
        "missing",
        "leaf-symlink",
        "parent-symlink",
        "fifo",
        "permission",
        "hardlink",
        "world-write",
    ],
)
def test_fixed_log_refuses_unowned_path_shapes_without_outside_metadata(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    shape: str,
    tmp_path: Path,
) -> None:
    """Missing and unreadable fixed operands remain partial, never a clean log."""
    launcher, _child = bootstrap_tree
    path = xenia_bootstrap._XENIA_LOG  # noqa: SLF001 - Fixed external-file boundary.
    path.unlink()
    outside = tmp_path / "private-outside"
    outside.mkdir()
    (outside / "xenia.log").write_bytes(b"!> secret private-title\n")
    if shape == "leaf-symlink":
        path.symlink_to(outside / "xenia.log")
    elif shape == "parent-symlink":
        path.parent.rmdir()
        path.parent.symlink_to(outside, target_is_directory=True)
    elif shape == "fifo":
        os.mkfifo(path)
    elif shape == "permission":
        path.write_bytes(b"!> private-title\n")
        path.chmod(0)
    elif shape == "hardlink":
        os.link(outside / "xenia.log", path)
    else:
        path.write_bytes(b"!> private-title\n")
        path.chmod(0o666)
    try:
        result = xenia_bootstrap.snapshot(
            (launcher.pid, process_stat(launcher.pid)[1]),
            owner_pid=os.getpid(),
            directory=tmp_path,
        )
    finally:
        if shape == "permission":
            path.chmod(0o600)
    log = record(result["xenia_log"])
    assert log["status"] not in ("observed", "partial-head-tail")
    assert not (tmp_path / "xenia-failure-log-private.json").exists()
    assert not {"before", "after", "device", "inode", "size"}.intersection(log)
    assert result["tree_status"] == "complete"
    assert "private-title" not in json.dumps(result)
    assert str(outside) not in json.dumps(result)


@pytest.mark.parametrize("mutation", ["append", "replace", "unlink"])
def test_fixed_log_keeps_actual_bytes_but_marks_concurrent_mutation_partial(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mutation: str,
) -> None:
    """Real changes after pread cannot masquerade as stable log provenance."""
    launcher, _child = bootstrap_tree
    path = xenia_bootstrap._XENIA_LOG  # noqa: SLF001 - Fixed external-file boundary.
    payload = b"!> private original failure\n"
    path.write_bytes(payload)
    original = os.pread

    def changing(descriptor: int, count: int, offset: int) -> bytes:
        value = original(descriptor, count, offset)
        if mutation == "append":
            with path.open("ab") as stream:
                stream.write(b"!> private-new-error\n")
        elif mutation == "unlink":
            path.unlink()
        else:
            replacement = path.with_name("replacement")
            replacement.write_bytes(b"private-new-file\n")
            replacement.replace(path)
        return value

    monkeypatch.setattr(os, "pread", changing)
    result = xenia_bootstrap.snapshot(
        (launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
    )
    log = record(result["xenia_log"])
    assert log["status"] == "changed"
    if mutation == "unlink":
        assert log["named_status"] == "missing"
        assert not path.exists()
    retained = record(
        json.loads((tmp_path / "xenia-failure-log-private.json").read_bytes())
    )
    segment = record(sequence(retained["segments"])[0])
    assert base64.b64decode(str(segment["content_base64"])) == payload
    assert "private original" not in json.dumps(result)
    assert "private-new-error" not in json.dumps(result)


def test_real_failure_capture_child_separates_private_log_from_public_response(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """The production capture consumer retains bytes even with no live display."""
    launcher, _child = bootstrap_tree
    source = Path(__file__).resolve().parents[3] / "src"
    log = xenia_bootstrap._XENIA_LOG  # noqa: SLF001 - Controlled fixed external operand.
    payload = b"private-title.iso\n!> unknown private GPU failure\n"
    log.write_bytes(payload)
    completed = subprocess.run(  # noqa: S603 - Owned interpreter and fixed fixture source.
        [
            sys.executable,
            "-c",
            (
                "import json,sys; from pathlib import Path; "
                "from batocera_gow.runtime import native_diagnostics as d; "
                "from batocera_gow.runtime.diagnostics import xenia_bootstrap as b; "
                "b._XENIA_LOG=Path(sys.argv[1]); "
                "print(json.dumps(d._failure_checkpoint("
                "['capture-failure',sys.argv[2],'0','0','0',sys.argv[3],sys.argv[4]])))"
            ),
            str(log),
            str(tmp_path / "emulator-failure.png"),
            str(launcher.pid),
            str(process_stat(launcher.pid)[1]),
        ],
        env=os.environ | {"DISPLAY": ":65530", "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    result = record(json.loads(completed.stdout))
    assert result["status"] == "invalid"
    assert record(record(result["bootstrap"])["xenia_log"])["status"] == "observed"
    assert "private-title" not in completed.stdout
    assert "content_base64" not in completed.stdout
    artifact = tmp_path / "xenia-failure-log-private.json"
    retained = record(json.loads(artifact.read_bytes()))
    segment = record(sequence(retained["segments"])[0])
    assert base64.b64decode(str(segment["content_base64"])) == payload
    assert artifact.stat().st_mode & 0o777 == 0o600
