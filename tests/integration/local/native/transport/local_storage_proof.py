"""Authorized read-only ordinary-user Docker storage boundary proof."""

import argparse
import json
import os
import sys
from pathlib import Path

from batocera_gow.common.records import record
from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.native.delivery.admission import local_storage_admission


class Arguments(argparse.Namespace):
    """Explicit existing caller-owned state selection."""

    state_root: Path

    def __init__(self) -> None:
        """Initialize the invocation root before required CLI selection."""
        super().__init__()
        self.state_root = Path.cwd()


def main() -> None:
    """Observe real storage without allocating, exporting or changing Docker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-root", type=Path, required=True)
    args = Arguments()
    parser.parse_args(namespace=args)
    phases = {
        "proof": {
            role: {"bytes": 1024**2, "inodes": 1}
            for role in ("state", "docker", "docker_tmp", "image_store")
        }
    }
    admitted = local_storage_admission(
        command=["sudo", "-n", "docker"], state_root=args.state_root, phases=phases
    )
    observations = record(admitted["observations"])
    state = record(observations["state"])
    daemon = record(observations["docker"])
    if state["writer_uid"] != os.geteuid() or daemon["writer_uid"] != 0:
        message = "Storage proof lost actual caller/daemon writer identities"
        raise RuntimeError(message)
    try:
        local_storage_admission(
            command=["sudo", "-n", "docker"],
            state_root=args.state_root,
            phases={"impossible": {"docker": {"bytes": 2**63, "inodes": 1}}},
        )
    except StorageAdmissionError as error:
        refused = error.facts.get("reason") == "bytes-insufficient"
    else:
        refused = False
    if not refused:
        message = "Actual consuming storage failed to refuse impossible growth"
        raise RuntimeError(message)
    json.dump(
        {
            "admitted": True,
            "capacity_refused": refused,
            "caller_uid": os.geteuid(),
            "state_writer_uid": state["writer_uid"],
            "daemon_writer_uid": daemon["writer_uid"],
            "state_owner_preserved": args.state_root.stat().st_uid == os.geteuid(),
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
