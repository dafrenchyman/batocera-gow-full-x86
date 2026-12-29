"""Fixed managed Wolf identity and one-restart transaction contracts."""

import subprocess

import pytest

from batocera_gow.host.remote_payload.deployment.activation import activate_config
from batocera_gow.host.remote_payload.deployment.managed_wolf import (
    ManagedServiceError,
    managed_wolf_snapshot,
    restart_managed_wolf,
)
from tests.integration.local.deployment.service_fixtures import (
    INTERPRETER,
    WRAPPER,
    ServiceFixture,
)


def test_snapshot_binds_shell_script_process_and_restart_contract(
    service: ServiceFixture,
) -> None:
    """A real shell executable is admitted only with the exact installed wrapper."""
    before = managed_wolf_snapshot(root=service.root)
    assert set(before) == {"contract", "process"}
    process = before["process"]
    assert isinstance(process, dict)
    assert process["pid"] == 345
    assert process["start"] == 12345
    assert process["uids"] == [0, 0, 0, 0]
    assert process["cmdline"] == [INTERPRETER, WRAPPER]
    after = restart_managed_wolf(before, root=service.root)
    assert after["contract"] == before["contract"]
    assert after["process"] != before["process"]
    expected_show = [
        "systemctl",
        "show",
        "wolf.service",
        "--no-pager",
        (
            "--property=Id,LoadState,ActiveState,SubState,FragmentPath,DropInPaths,"
            "User,Group,DynamicUser,WorkingDirectory,ExecStart,MainPID,"
            "NeedDaemonReload,RootDirectory,RootImage"
        ),
    ]
    expected_restart = ["systemctl", "restart", "wolf.service"]
    assert [args for args in service.calls if args[1] == "restart"] == [
        expected_restart
    ]
    assert all(args in [expected_show, expected_restart] for args in service.calls)


@pytest.mark.parametrize("argv", [[WRAPPER], [INTERPRETER, WRAPPER]])
def test_exact_wrapper_argv_forms_are_admitted(
    service: ServiceFixture, argv: list[str]
) -> None:
    """Do not assume proc exe names a script rather than its interpreter."""
    (service.proc / "345/cmdline").write_bytes(("\0".join(argv) + "\0").encode())
    assert managed_wolf_snapshot(root=service.root)["process"] is not None


@pytest.mark.parametrize(
    "argv",
    [
        ["wolf-compose-runner"],
        [INTERPRETER],
        [INTERPRETER, WRAPPER, "--other"],
        ["/bin/bash", WRAPPER],
        [WRAPPER + ".other"],
    ],
)
def test_guessed_names_and_extra_arguments_refuse(
    service: ServiceFixture, argv: list[str]
) -> None:
    """Neither a plausible basename nor extra wrapper arguments prove ownership."""
    (service.proc / "345/cmdline").write_bytes(("\0".join(argv) + "\0").encode())
    with pytest.raises(ManagedServiceError):
        managed_wolf_snapshot(root=service.root)
    assert all(args[1] == "show" for args in service.calls)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("Id", "standalone.service"),
        ("FragmentPath", "/unknown.service"),
        ("LoadState", "not-found"),
        ("ActiveState", "inactive"),
        ("SubState", "exited"),
        ("DropInPaths", "/untrusted/override.conf"),
        ("User", "wolf"),
        ("DynamicUser", "yes"),
        ("WorkingDirectory", "/untrusted"),
        ("ExecStart", "/usr/bin/docker compose up"),
        ("NeedDaemonReload", "yes"),
        ("MainPID", "0"),
        ("RootDirectory", "/other"),
    ],
)
def test_unknown_service_refuses_before_restart(
    service: ServiceFixture, field: str, value: str
) -> None:
    """Standalone and altered unit contracts never fall back to container restart."""
    service.properties[field] = value
    with pytest.raises(ManagedServiceError) as caught:
        managed_wolf_snapshot(root=service.root)
    assert "Unknown" not in str(caught.value)
    assert all(args[1] == "show" for args in service.calls)


@pytest.mark.parametrize("target", ["unit", "wrapper", "root"])
@pytest.mark.parametrize("violation", ["owner", "writable"])
def test_actual_service_files_must_be_root_owned_and_not_writable(
    service: ServiceFixture, target: str, violation: str
) -> None:
    """Unit claims cannot substitute for actual filesystem ownership and policy."""
    paths = {"unit": service.unit, "wrapper": service.wrapper, "root": service.root}
    path = paths[target]
    if violation == "owner":
        service.nonroot.add(path)
    else:
        path.chmod(0o777)
    with pytest.raises(ManagedServiceError):
        managed_wolf_snapshot(root=service.root)


@pytest.mark.parametrize("change", ["start", "uid", "argv", "cwd", "exe"])
def test_changed_process_identity_refuses_restart(
    service: ServiceFixture, change: str
) -> None:
    """A MainPID alone cannot authorize restarting a different process."""
    before = managed_wolf_snapshot(root=service.root)
    process = service.proc / "345"
    if change == "start":
        path = process / "stat"
        path.write_text(
            path.read_text(encoding="utf-8").replace("12345", "54321"), encoding="utf-8"
        )
    elif change == "uid":
        (process / "status").write_text(
            "Uid:\t1000\t1000\t1000\t1000\n", encoding="utf-8"
        )
    elif change == "argv":
        (process / "cmdline").write_bytes(b"wolf-compose-runner\0")
    else:
        link = process / change
        link.unlink()
        link.symlink_to(service.unit if change == "exe" else service.root.parent)
    with pytest.raises(ManagedServiceError):
        restart_managed_wolf(before, root=service.root)
    assert all(args[1] == "show" for args in service.calls)


def test_restart_failure_keeps_original_private_status_and_samples(
    service: ServiceFixture,
) -> None:
    """A failed managed restart propagates once without fallback or a retry."""
    before = managed_wolf_snapshot(root=service.root)
    service.restart_status = 7
    with pytest.raises(ManagedServiceError) as caught:
        restart_managed_wolf(before, root=service.root)
    assert caught.value.facts["class"] == "CalledProcessError"
    assert caught.value.facts["status"] == 7
    assert caught.value.facts["stdout"] == "private output"
    assert caught.value.facts["stderr"] == "private secret"
    assert "private" not in str(caught.value)
    assert isinstance(caught.value.__cause__, subprocess.CalledProcessError)
    assert sum(args[1] == "restart" for args in service.calls) == 1


def test_restart_reobserves_and_refuses_changed_stable_contract(
    service: ServiceFixture,
) -> None:
    """Successful systemctl exit does not establish the replacement unit contract."""
    before = managed_wolf_snapshot(root=service.root)
    service.change_contract = True
    with pytest.raises(ManagedServiceError):
        restart_managed_wolf(before, root=service.root)
    assert sum(args[1] == "restart" for args in service.calls) == 1


def test_changed_stable_metadata_refuses_before_restart(
    service: ServiceFixture,
) -> None:
    """Even a still-valid unit mode change invalidates the exact authorization."""
    before = managed_wolf_snapshot(root=service.root)
    service.unit.chmod(0o600)
    with pytest.raises(ManagedServiceError):
        restart_managed_wolf(before, root=service.root)
    assert all(args[1] == "show" for args in service.calls)


def test_managed_restart_failure_retains_changed_config_and_original_backup(
    service: ServiceFixture,
) -> None:
    """The real transaction does not roll back or retry a failed managed restart."""
    config = service.root / "config.toml"
    config.write_text("original", encoding="utf-8")
    saved = service.root / "config.toml.backup"
    expected = managed_wolf_snapshot(root=service.root)
    service.restart_status = 7
    ownership: list[bool] = []
    with pytest.raises(ManagedServiceError) as caught:
        activate_config(
            config_path=config,
            expected_config="original",
            text="changed",
            idle=lambda: None,
            restart=lambda: restart_managed_wolf(expected, root=service.root),
            ownership=ownership.append,
            backup=lambda: saved.write_bytes(config.read_bytes()),
        )
    assert caught.value.facts["status"] == 7
    assert config.read_text(encoding="utf-8") == "changed"
    assert saved.read_text(encoding="utf-8") == "original"
    assert ownership == [False]
    assert sum(args[1] == "restart" for args in service.calls) == 1
