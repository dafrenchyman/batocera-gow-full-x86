"""Independent private retention when normal failure publication is unsafe."""

import json
import tempfile
import uuid
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts


def retain_emergency_failure(
    *,
    primary_failure: Mapping[str, object],
    publication_failure: Mapping[str, object] | None,
    original_run: Path | None,
    last_context: Mapping[str, object],
    preparation: Mapping[str, object],
) -> Path:
    """Publish private original failures independently of an unsafe history.

    Callers supply bounded failure records and actually observed context. This
    creates no resource authority or retirement registration. Publication errors
    propagate so callers preserve the primary and secondary failures.
    """
    root = Path(tempfile.mkdtemp(prefix="gow-native-failure-", dir="/tmp"))
    with Artifacts(root, uuid.uuid4().hex) as retained:
        retained.put(
            "foreground-failure.json",
            json.dumps(
                {
                    "schema": 1,
                    "original_run": str(original_run)
                    if original_run is not None
                    else None,
                    "primary_failure": primary_failure,
                    "publication_failure": publication_failure,
                    "last_context": last_context,
                    "preparation": preparation,
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        return retained.path
