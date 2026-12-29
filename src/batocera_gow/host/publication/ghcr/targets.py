"""Pinned registry repository and admissible upload-session paths."""

import re

from batocera_gow.host.remote_payload.contracts import REPOSITORY

RESUMABLE_REPOSITORY_PATH = "/v2/dafrenchyman/batocera-gow-stock-base"
APPLICATION_REPOSITORY_PATH = "/v2/" + REPOSITORY.removeprefix("ghcr.io/")


# GHCR opens at the OCI plural endpoint and returns a singular session path.
def upload_session_id(
    path: str, repository_path: str = RESUMABLE_REPOSITORY_PATH
) -> str | None:
    """Accept only the upload-session paths in the selected registry repository."""
    match = re.fullmatch(
        rf"{re.escape(repository_path)}/blobs/uploads?/"
        r"(?!\.{1,2}$)([A-Za-z0-9_.~-]{1,256})",
        path,
    )
    return match[1] if match is not None else None
