"""Read original provider artifacts without live coordinator or transport authority."""

import json

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.provider import (
    validate_provider_exchange,
    validate_provider_origin,
    validate_provider_prerequisites,
)


def admit_provider(
    case: NativeCase, report: dict[str, object], *, settings: ValidationSettings
) -> None:
    """Admit original private producer bytes through live and retained callers."""
    name = case.name + "-duckstation-provider.json"
    reference = case.captures.get(name)
    if reference is None or case.evidence_directory is None:
        message = "Required DuckStation provider evidence is missing"
        raise NativeError(message)
    proof = record(
        json.loads(read_private_artifact(case.evidence_directory / reference))
    )
    prerequisites_name = case.name + "-provider-prerequisites.json"
    prerequisites_ref = case.captures.get(prerequisites_name)
    exchange_ref = case.captures.get(case.name + "-provider-observer-private.json")
    if prerequisites_ref is None or exchange_ref is None:
        message = "DuckStation provider prerequisite/transfer evidence is missing"
        raise NativeError(message)
    prerequisites = record(
        json.loads(
            read_private_artifact(
                case.evidence_directory / prerequisites_ref,
            )
        )
    )
    validate_provider_prerequisites(proof, prerequisites)
    transferred = record(
        json.loads(
            read_private_artifact(
                case.evidence_directory / exchange_ref,
            )
        )
    )
    validate_provider_exchange(proof, transferred)
    for filename, key in (
        ("duckstation-provider-actor.json", "receipt"),
        ("emulator-before-chord.json", "boundary"),
    ):
        reference = case.captures.get(case.name + "-" + filename)
        if reference is None or record(
            json.loads(
                read_private_artifact(
                    case.evidence_directory / reference,
                )
            )
        ) != proof.get(key):
            message = "DuckStation provider original actor/boundary differs"
            raise NativeError(message)
    validate_provider_origin(case=case, report=report, proof=proof, settings=settings)
