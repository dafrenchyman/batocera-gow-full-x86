"""Qualification retains original evidence ownership through final publication."""

import fcntl
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import NoReturn, Self, override

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from batocera_gow.runtime import integration_cases
from tests.integration.local.native.reports.producer_fixtures import (
    Producer,
    original_bytes,
    produced,
)
from tests.integration.local.native.session.session_fixtures import (
    native_receiver_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.qualification.build_fixtures import (
    ReviewImages,
    checkout_tree,
    selected44_checkout,
)
from tests.integration.local.qualification.native_fixtures import ReviewWorld
from tests.integration.local.qualification.packaged_fixtures import (
    ContainerBoundary,
    use_packaged_component_result,
)


def test_saved_full_inventory_qualifier_keeps_independent_checks_without_native_replay(
    tmp_path: Path,
    retained_producer: Producer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reuse exact saved cases while retaining independent qualification phases."""
    left, _world = retained_producer(tmp_path / "left", ("transport/lifecycle",))
    right, _world = retained_producer(
        tmp_path / "right", ("receivers/stock_context_pointer_button",)
    )
    selected = {"receivers/stock_context_pointer_button", "transport/lifecycle"}
    monkeypatch.setattr(
        integration_cases,
        "CASES",
        tuple(case for case in integration_cases.CASES if case.id in selected),
    )
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "qualified")
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native_replay() -> NoReturn:
        pytest.fail("Explicit saved qualification must not open a native session")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native_replay,
            artifacts=artifacts,
            saved_runs=(left, right),
        ).run()
        assert result["full_qualification"] is True
        assert record(record(result["phases"])["local"])["status"] == "passed"
        assert record(record(result["phases"])["packaged"])["status"] == "passed"
        assert (
            validate_saved_run(
                artifacts.path / "saved-native-composition.json", require_all=True
            )["full_regression_gate"]
            is True
        )


def assert_original_owner_busy(directory: Path) -> None:
    """Observe the real original flock through an independent open description."""
    descriptor = os.open(directory / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        with pytest.raises(BlockingIOError):
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(descriptor)


class PinnedQualificationArtifacts(Artifacts):
    """Require source ownership to survive the final qualification publication."""

    sources: tuple[Path, ...] = ()
    published_with_pins: bool = False

    @override
    def __enter__(self) -> Self:
        super().__enter__()
        return self

    @override
    def put(self, name: str, data: bytes) -> None:
        if name == "qualification-report.json":
            assert self.sources
            for directory in self.sources:
                assert_original_owner_busy(directory)
            self.published_with_pins = True
        super().put(name, data)


def test_saved_qualification_pins_original_evidence_through_checks_and_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real saved producer bytes remain protected until the aggregate is durable."""
    path, world = produced(tmp_path / "original", ("transport/lifecycle",))
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    before = original_bytes(path.parent)
    requests = len(world.requests)
    calls = 0

    def preservation() -> dict[str, object]:
        nonlocal calls
        calls += 1
        if calls > 1:
            assert_original_owner_busy(path.parent)
        return preservation_evidence(snapshot, manifest, stock)

    def no_native() -> NoReturn:
        pytest.fail("Saved qualification must not open a target")

    boundary = ContainerBoundary()
    with PinnedQualificationArtifacts(
        tmp_path / "qualification", uuid.uuid4().hex
    ) as artifacts:
        artifacts.sources = (path.parent,)
        result = Qualification(
            snapshot=snapshot,
            preservation=preservation,
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["full_qualification"] is True
        assert artifacts.published_with_pins is True
    assert calls >= 5
    assert len(world.requests) == requests
    assert original_bytes(path.parent) == before
    descriptor = os.open(path.parent / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Public saved readers never open a consumer lock, even while exclusive.
        assert validate_saved_run(path)["status"] == "passed"
        assert (
            compose_saved_runs((path,), require=("transport/lifecycle",))["status"]
            == "passed"
        )
    finally:
        os.close(descriptor)
    assert original_bytes(path.parent) == before


def test_live_native_publisher_survives_session_close_until_qualification_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Final native raw reads retain the original open owner description."""
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    configuration = replace(
        native_receiver_config(),
        image=snapshot.image,
        build_id=snapshot.build_id,
        project_root=snapshot.root,
        selectors=("all",),
    )
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    world = ReviewWorld(configuration.inventory, snapshot.build_id)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    boundary = ContainerBoundary()
    with PinnedQualificationArtifacts(
        tmp_path / "qualification", uuid.uuid4().hex
    ) as artifacts:

        @contextmanager
        def native() -> Iterator[NativeSession]:
            with Artifacts(artifacts.path / "native", uuid.uuid4().hex) as owned:
                artifacts.sources = (owned.path,)
                with NativeSession(
                    snapshot=snapshot,
                    config=configuration,
                    transport=FixtureTransport(world),
                    images=ReviewImages(snapshot.build_id),
                    artifacts=owned,
                ) as session:
                    yield session

        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        assert result["full_qualification"] is True
        assert artifacts.published_with_pins is True
        source = artifacts.sources[0]
        descriptor = os.open(source / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(descriptor)
