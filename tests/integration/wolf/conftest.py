"""Adapt explicit pytest authorization to the maintained native session service."""

import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import sequence, text
from batocera_gow.host.native.preparation.opening import open_native_session
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.integration_cases import get_case


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register inert options without resolving settings or contacting Wolf."""
    group = parser.getgroup("native Wolf")
    group.addoption("--authorize-native", action="store_true", default=False)
    group.addoption("--native-authorized-target", default=None)
    group.addoption("--native-authorized-root", default=None)
    group.addoption("--native-project-root", type=Path, default=None)
    group.addoption("--native-env-file", type=Path, default=None)
    group.addoption(
        "--native-debug",
        choices=("0", "1"),
        default="1",
        help="Override startup GOW_DEBUG for every fresh case in this invocation",
    )
    group.addoption(
        "--native-case-selection",
        action="append",
        default=[],
        metavar="CASE=RECORD",
        help="Replay an exact private saved selection without rerolling or rebinding",
    )


@pytest.fixture(scope="session")
def native_session(pytestconfig: pytest.Config) -> Iterator[NativeSession]:
    """Resolve shared settings only after deliberate native execution opt-in."""
    if not pytestconfig.getoption("authorize_native"):
        pytest.fail(
            "Native execution requires explicit --authorize-native", pytrace=False
        )
    env_file: Path | None = pytestconfig.getoption("native_env_file")
    project_root: Path | None = pytestconfig.getoption("native_project_root")
    debug: str | None = pytestconfig.getoption("native_debug")
    settings = HostSettings.resolve(
        env_file=env_file,
        overrides={"GOW_DEBUG": debug} if debug is not None else None,
    )
    selections: dict[str, dict[str, object]] = {}
    arguments = sequence(pytestconfig.getoption("native_case_selection"))
    for argument in arguments:
        name, separator, filename = text(argument).partition("=")
        definition = get_case(name)
        if definition.probe != "emulator":
            pytest.fail("Native replay requires an exact emulator case", pytrace=False)
        if not separator or not filename or name in selections:
            pytest.fail(
                "Native replay requires unique CASE=RECORD inputs", pytrace=False
            )
        selections[name] = read_reproduction_record(Path(filename))
    workers: object = pytestconfig.getoption("numprocesses", default=None)
    worker_count = str(workers) if workers is not None else None
    with open_native_session(
        settings,
        project_root=project_root or pytestconfig.rootpath,
        authorized_target=pytestconfig.getoption("native_authorized_target"),
        authorized_root=pytestconfig.getoption("native_authorized_root"),
        enabled=True,
        workers=worker_count,
        worker_environment=os.environ,
    ) as session:
        session.config = replace(session.config, case_selections=selections)
        yield session
