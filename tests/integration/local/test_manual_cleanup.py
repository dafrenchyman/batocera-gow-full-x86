"""Read-only manual CLI and selected owned filesystem retirement contracts."""

import errno
import json
import socket
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

import pytest

from batocera_gow.host.cleanup import (
    Cleanup,
    CleanupRequest,
    SettledStaging,
    local_docker_endpoint,
    main,
    parse_arguments,
)
from batocera_gow.host.cleanup_errors import public_failure
from batocera_gow.host.cleanup_images import ImageCleanup
from batocera_gow.host.cleanup_target import object_record, rows
from batocera_gow.host.integration_results import MAX_CAUSES, failure_record
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.native_request import exchange
from batocera_gow.host.output_retention import OutputRetention
from tests.integration.local.test_cleanup_images import ImageStore
from tests.integration.local.test_integration_retention import (
    last_activity,
    owned,
    owner_policy,
)


def tree(root: Path) -> dict[str, tuple[int, int, bytes | None]]:
    """Observe file identities and bytes without changing the fixture."""
    return {
        str(path.relative_to(root)): (
            path.lstat().st_ino,
            path.lstat().st_mode,
            path.read_bytes() if path.is_file() and not path.is_symlink() else None,
        )
        for path in root.rglob("*")
    }


def category(result: Mapping[str, object], name: str) -> dict[str, object]:
    """Read one public category result through its actual JSON object boundary."""
    return object_record(object_record(result["categories"])[name])


def test_categories_default_to_all_and_repeated_categories_form_a_union() -> None:
    """Keep the default complete and repeated categories idempotent."""
    assert parse_arguments([]).category == []
    args = parse_arguments(
        ["--category", "images", "--category", "diagnostics", "--category", "images"]
    )
    assert CleanupRequest(categories=tuple(args.category)).categories == (
        "diagnostics",
        "images",
    )


def test_preview_absent_output_creates_no_directories_or_build_lock(
    tmp_path: Path,
) -> None:
    """Preview missing output without allocating even its lock directory."""
    retention = OutputRetention(root=tmp_path, docker=[], environment={})
    before = tree(tmp_path)
    result = Cleanup(output=retention, diagnostics=None, staging=None, images=None).run(
        CleanupRequest(categories=("build-outputs",))
    )
    assert result["mode"] == "preview"
    assert category(result, "build-outputs")["payloads"] == {}
    assert tree(tmp_path) == before


def test_diagnostics_preview_is_read_only_and_selected_apply_uses_original_owner(
    tmp_path: Path,
) -> None:
    """Use original diagnostic expiry and preserve unrelated build output."""
    directory = owned(tmp_path)
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(directory) + 259201
    )
    build = OutputRetention(root=tmp_path, docker=[], environment={})
    cleanup = Cleanup(
        output=build,
        diagnostics=retention,
        staging=None,
        images=None,
        history_root=directory.parent,
    )
    before = tree(tmp_path)
    preview = cleanup.run(CleanupRequest(categories=("diagnostics",)))
    assert (
        rows(category(preview, "diagnostics")["resources"])[0]["eligibility"]
        == "expired"
    )
    assert tree(tmp_path) == before
    applied = cleanup.run(CleanupRequest(categories=("diagnostics",), apply=True))
    assert rows(category(applied, "diagnostics")["resources"])[0]["status"] == "retired"
    assert not (directory / "private.log").exists()
    assert not build.output.exists()
    completion = object_record(
        json.loads((directory / "retention-completion.json").read_bytes())
    )
    assert completion["reason"] == "expired"
    assert (directory / "run-context.json").read_bytes() == before[
        str((directory / "run-context.json").relative_to(tmp_path))
    ][2]


def test_default_all_category_preview_leaves_original_tree_and_locks_unchanged(
    tmp_path: Path,
) -> None:
    """Preview all maintained owners without changing their files or locks."""
    directory = owned(tmp_path)
    diagnostics = owner_policy(
        tmp_path / "visibility", now=last_activity(directory) + 259201
    )
    output = OutputRetention(root=tmp_path, docker=[], environment={})
    staging = SettledStaging(
        transport=None, target="local", host_root=None, output=output
    )
    images = ImageCleanup(output=output, endpoint=ImageStore())
    before = tree(tmp_path)
    result = Cleanup(
        output=output,
        diagnostics=diagnostics,
        staging=staging,
        images=images,
        history_root=directory.parent,
    ).run(CleanupRequest())
    assert set(object_record(result["categories"])) == {
        "diagnostics",
        "staging",
        "build-outputs",
        "images",
    }
    assert rows(category(result, "staging")["resources"])[0]["status"] == "eligible"
    assert tree(tmp_path) == before


def test_actual_wrapper_fixture_preview_never_synchronizes_or_allocates_output(
    tmp_path: Path,
) -> None:
    """Exercise the prepared wrapper without environment sync or output creation."""
    root = tmp_path / "project"
    root.mkdir()
    (root / ".git").mkdir()
    before = tree(root)
    wrapper = Path(__file__).resolve().parents[3] / "scripts/cleanup.sh"
    process = exchange(
        command=[
            str(wrapper),
            "--project-root",
            str(root),
            "--category",
            "build-outputs",
        ],
        cwd=tmp_path,
        payload=b"",
        timeout=10.0,
    )
    assert process.facts["returncode"] == 0, process.stderr
    assert (
        category(object_record(json.loads(process.stdout)), "build-outputs")["payloads"]
        == {}
    )
    assert tree(root) == before


@pytest.mark.parametrize("endpoint", ["ssh://other-host", "tcp://192.0.2.1:2375"])
def test_local_default_refuses_explicit_remote_docker_endpoint_without_contact(
    endpoint: str,
) -> None:
    """Refuse remote defaults before invoking any Docker command."""
    with pytest.raises(NativeError, match="refuses remote"):
        local_docker_endpoint(
            ["unavailable-docker-never-executed"], {"DOCKER_HOST": endpoint}
        )


def test_explicit_local_unix_endpoint_overrides_remote_context_without_contact(
    tmp_path: Path,
) -> None:
    """Resolve explicit local socket authority without contacting a daemon."""
    path = tmp_path / "fixture.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        before = tree(tmp_path)
        endpoint = "unix://" + str(path)
        assert (
            local_docker_endpoint(
                ["never-executed-docker", "--host", endpoint],
                {"DOCKER_CONTEXT": "remote-context"},
            )
            == endpoint
        )
        assert tree(tmp_path) == before


@pytest.mark.parametrize(
    "command",
    [
        ["never-executed-docker", "--host"],
        ["never-executed-docker", "--host="],
        ["never-executed-docker", "--context="],
        ["never-executed-docker", "-H", "unix:///one", "--host", "unix:///two"],
    ],
)
def test_invalid_or_ambiguous_docker_route_cannot_fall_back_to_another_target(
    command: list[str],
) -> None:
    """Reject invalid route choices instead of falling back to another target."""
    with pytest.raises(NativeError):
        local_docker_endpoint(command, {"DOCKER_HOST": "ssh://must-not-contact"})


@pytest.mark.parametrize(
    ("kind", "number"),
    [
        ("missing", errno.ENOENT),
        ("directory", errno.EISDIR),
        ("permission", errno.EACCES),
    ],
)
def test_main_failure_keeps_errno_without_exporting_private_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kind: str,
    number: int,
) -> None:
    """Keep real OS causes while excluding private paths, messages and env bytes."""
    (tmp_path / ".git").mkdir()
    private_marker = "private-credential-fixture"
    environment = tmp_path / private_marker
    if kind == "directory":
        environment.mkdir()
    elif kind == "permission":
        environment.write_text("PRIVATE_TOKEN=" + private_marker, encoding="utf-8")
    original = Path.open

    def deny(path: Path, *, encoding: str | None = None) -> TextIO:
        if kind == "permission" and path == environment:
            raise PermissionError(errno.EACCES, private_marker, str(path))
        return original(path, encoding=encoding)

    before = tree(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", deny)
        assert (
            main(
                [
                    "--project-root",
                    str(tmp_path),
                    "--category",
                    "build-outputs",
                    "--env-file",
                    str(environment),
                ]
            )
            == 1
        )
    captured = capsys.readouterr()
    assert private_marker not in captured.out + captured.err
    failure = object_record(json.loads(captured.err.removeprefix("cleanup refused: ")))
    assert failure["class"] == "SettingsError"
    assert rows(failure["causes"])[0]["errno"] == number
    assert object_record(failure["site"])["function"] == "resolve"
    assert tree(tmp_path) == before


def test_preview_failure_records_actual_guard_site_without_writes(
    tmp_path: Path,
) -> None:
    """Distinguish a malformed owned record without exposing its contents or writing."""
    output = OutputRetention(root=tmp_path, docker=[], environment={})
    output.output.mkdir(parents=True)
    private_marker = "private-input-not-json"
    (output.output / "build-manifest.json").write_text(private_marker, encoding="utf-8")
    before = tree(tmp_path)
    result = Cleanup(output=output, diagnostics=None, staging=None, images=None).run(
        CleanupRequest(categories=("build-outputs",))
    )
    failure = object_record(category(result, "build-outputs")["failure"])
    assert failure["class"] == "JSONDecodeError"
    assert object_record(failure["site"])["function"] == "read_record"
    assert private_marker not in json.dumps(result)
    assert tree(tmp_path) == before


def test_failure_projection_preserves_cycles_and_unobserved_sites() -> None:
    """Retain bounded-chain facts without inventing traceback observations."""
    error = RuntimeError("private-message")
    error.__cause__ = error
    private = failure_record("cleanup-test", error)
    before = json.dumps(private, sort_keys=True)
    public = public_failure(private, error)
    assert public["cause_chain_cycle"] is True
    assert public["site"] is None
    assert public["site_observed"] is False
    assert "private-message" not in json.dumps(public)
    assert json.dumps(private, sort_keys=True) == before
    error = RuntimeError("private-chain")
    for _index in range(MAX_CAUSES + 1):
        parent = RuntimeError("private-chain")
        parent.__cause__ = error
        error = parent
    private = failure_record("cleanup-test", error)
    assert private["cause_chain_truncated"] is True
    assert public_failure(private, error)["cause_chain_truncated"] is True


@pytest.mark.parametrize("apply", [False, True])
def test_nested_staging_failures_are_private_at_the_cleanup_boundary(
    tmp_path: Path, *, apply: bool
) -> None:
    """A returned receiver failure keeps its typed chain but not private facts."""
    original = owned(tmp_path)
    marker = "private-receiver-arguments"

    requested_apply = apply

    class FixtureStaging:
        def run(self, directory: Path, *, apply: bool) -> dict[str, object]:
            assert directory == original
            assert apply == requested_apply
            error = NativeError(marker)
            try:
                (tmp_path / marker).read_bytes()
            except FileNotFoundError as cause:
                error.__cause__ = cause
            else:
                pytest.fail("Expected an absent fixture input")
            return {
                "status": "deferred",
                "resources": [
                    {
                        "status": "deferred",
                        "failure": failure_record("settled-staging", error),
                        "observation": {"private": marker},
                        "current": marker,
                        "payloads": {marker: {"status": "deferred"}},
                    }
                ],
            }

    output = OutputRetention(root=tmp_path, docker=[], environment={})
    before = tree(tmp_path)
    result = Cleanup(
        output=output,
        diagnostics=None,
        staging=FixtureStaging(),
        images=None,
        history_root=original.parent,
    ).run(CleanupRequest(categories=("staging",), apply=apply))
    staging = rows(category(result, "staging")["resources"])[0]
    nested = rows(staging["resources"])[0]
    failure = object_record(nested["failure"])
    assert (nested["status"], failure["operation"], failure["class"]) == (
        "deferred",
        "settled-staging",
        "NativeError",
    )
    assert rows(failure["causes"])[0]["errno"] == errno.ENOENT
    assert marker not in json.dumps(result)
    assert "observation" not in nested
    if apply:
        private = Path(str(result["private_receipt"]))
        assert private.parent.stat().st_mode & 0o777 == 0o700
        assert private.stat().st_mode & 0o777 == 0o600
        assert marker in private.read_text(encoding="utf-8")
    else:
        assert tree(tmp_path) == before


def test_build_preview_names_only_canonical_owned_payloads(tmp_path: Path) -> None:
    """Legacy names may describe a candidate but cannot appear in a public row."""
    owner = OutputRetention(root=tmp_path, docker=[], environment={})
    with owner.locked():
        attempt = owner.attempt()
        canonical = attempt / ("packaging-batocera-v44-v3-build-" + "a" * 32)
        legacy = attempt / "packaging-private-workstation-name"
        for directory in (canonical, legacy):
            directory.mkdir()
    before = tree(tmp_path)
    summary = Cleanup(output=owner, diagnostics=None, staging=None, images=None).run(
        CleanupRequest(categories=("build-outputs",))
    )
    payloads = object_record(category(summary, "build-outputs")["payloads"])
    public_name = (canonical / "project.tar").relative_to(owner.output).as_posix()
    assert public_name in payloads
    assert "private-workstation-name" not in json.dumps(summary)
    assert any(key.startswith("unlisted-") for key in payloads)
    assert tree(tmp_path) == before
