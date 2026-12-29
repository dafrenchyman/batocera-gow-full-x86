"""Reopen the original independently retained native transport bytes."""

import json
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.host.native.reports.regression import native_transport_complete
from batocera_gow.runtime.selection import ImageSelection


def validate_retained_transport(
    report_path: Path | None, report: Mapping[str, object]
) -> None:
    """Read qualifying native proof through its owned coordinator directory."""
    for value in sequence(report.get("cases")):
        receiver = record(value)
        if receiver.get("name") != "receivers" or not native_transport_complete(
            receiver, selection=ImageSelection.from_record(report)
        ):
            continue
        if report_path is None:
            message = "Original native receiver coordinator evidence missing"
            raise NativeError(message)
        transport = record(receiver.get("native_transport"))
        root = record(transport.get("root"))
        reference = record(record(receiver.get("report")).get("native_transport"))
        consumer_name = (
            text(receiver.get("name")) + "-native-transport-consumers-raw.json"
        )
        for name, expected in (
            (text(root.get("raw_path")), record(root.get("receipt"))),
            (
                consumer_name,
                record(transport.get("consumers")),
            ),
        ):
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or not relative.parts:
                message = "Invalid retained native transport evidence reference"
                raise NativeError(message)
            data = read_private_artifact(report_path.parent / relative)
            retained = record(json.loads(data))
            if sanitize(retained) != expected or (
                name == consumer_name and reference.get("bytes") != len(data)
            ):
                message = "Retained native transport evidence changed"
                raise NativeError(message)
