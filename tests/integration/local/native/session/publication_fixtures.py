"""Original report bindings and bounded large receiver provenance."""

import base64
import json
from pathlib import Path
from typing import override

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.saved_origins import read_bound_case_report
from tests.integration.local.native.session.session_fixtures import SessionWorld


def assert_case_origins(aggregate: dict[str, object], root: Path) -> None:
    """Compact outcomes still refer to the complete original case rows."""
    origins = record(aggregate["report_evidence"])
    for summary in sequence(aggregate["cases"]):
        identifier = text(record(summary)["case_id"])
        _, original = read_bound_case_report(
            root=root,
            binding=record(origins[identifier]),
            case_id=identifier,
            read_current=validate_saved_run,
        )
        row = record(sequence(original["cases"])[0])
        assert record(summary)["status"] == row["status"]
        assert "artifact_directory" not in record(summary)


class PopulatedReceiverWorld(SessionWorld):
    """Send large bounded probe provenance over the existing transport fixture."""

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        result = super().request(value, timeout)
        if value["action"] != "collect":
            return result
        files = record(result["files"])
        name = "transport-probe.json"
        if name in files:
            probe = record(json.loads(base64.b64decode(text(files[name]))))
            sample = "original fixture stream sample\n" * 1900
            probe["retained_operation_provenance"] = {
                "operations": [
                    {"stdout": sample, "ordinal": index} for index in range(180)
                ]
            }
            files[name] = base64.b64encode(json.dumps(probe).encode()).decode()
            result["files"] = files
        return result
