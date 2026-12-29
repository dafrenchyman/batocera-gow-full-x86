"""Effect-free provider evidence validation shared by live and retained readers."""

import base64
import json
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import (
    ProviderError,
    validate_provider_evidence,
)


def validate_duckstation_provider(
    evidence: object,
    report: Mapping[str, object],
) -> None:
    """Require retained same-actor provider brackets in either stock release."""
    try:
        validate_provider_evidence(evidence, report)
    except ProviderError as error:
        raise NativeError(str(error)) from error


def validate_provider_stock_ancestry(
    proof: dict[str, object], report: dict[str, object]
) -> None:
    """Require the provider to pin the original supervised stock launcher."""
    stock = record(record(report.get("termination_observation")).get("launcher"))
    provider = record(record(proof.get("receipt")).get("launcher"))
    supervisor = record(record(report.get("source_log_supervision")).get("supervisor"))
    if (
        provider.get("pid") != stock.get("pid")
        or provider.get("start") != stock.get("start")
        or provider.get("parent") != supervisor.get("pid")
    ):
        message = "DuckStation provider did not pin the supervised stock launcher"
        raise NativeError(message)


def validate_provider_prerequisites(
    proof: dict[str, object], prerequisites: dict[str, object]
) -> None:
    """Bind provider device and sources to the original admitted prerequisites."""
    expected_device = record(prerequisites.get("device"))
    if (
        proof.get("selected_device")
        != [expected_device.get("major"), expected_device.get("minor")]
        or proof.get("source_roots") != prerequisites.get("sources")
        or prerequisites.get("status") != "available"
    ):
        message = "DuckStation provider selected host device/source differs"
        raise NativeError(message)


def validate_provider_exchange(
    proof: dict[str, object], transferred: dict[str, object]
) -> None:
    """Require settled original transport bytes matching the provider proof."""
    exchange_facts = record(transferred.get("exchange"))
    if (
        any(
            exchange_facts.get(key) is not True
            for key in (
                "payload_received",
                "exit_observed",
                "stdout_eof",
                "stderr_eof",
                "settled",
            )
        )
        or exchange_facts.get("returncode") != 0
        or exchange_facts.get("stdout_truncated") is not False
        or "failure" in exchange_facts
    ):
        message = "DuckStation provider exchange did not settle completely"
        raise NativeError(message)
    original = record(
        json.loads(
            base64.b64decode(
                text(transferred.get("stdout_base64")),
                validate=True,
            )
        )
    )
    if original.get("ok") is not True or original.get("result") != proof:
        message = "DuckStation provider differs from original transferred bytes"
        raise NativeError(message)


def validate_provider_origin(
    case: NativeCase,
    report: dict[str, object],
    proof: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Bind provider stock ancestry to the exact owned case."""
    context = record(proof.get("context"))
    if any(
        context.get(key) != expected
        for key, expected in (
            ("case_id", case.case_id),
            ("token", case.token),
            ("container_id", case.container_id),
            ("image", settings.image),
            ("build_id", settings.build_id),
        )
    ):
        message = "DuckStation provider origin differs from the owned case"
        raise NativeError(message)
    try:
        validate_duckstation_provider(proof, report)
        validate_provider_stock_ancestry(proof, report)
    except NativeError as error:
        case.diagnostic_failures.append(
            failure_record("admit-renderer-provider", error)
        )
        raise
