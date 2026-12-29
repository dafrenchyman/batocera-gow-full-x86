"""Keep one stock publication bearer within its admitted request lifetime."""

import time
from collections.abc import Callable
from datetime import datetime
from http import HTTPStatus

from batocera_gow.host.publication.authentication import GitHubLogin
from batocera_gow.host.publication.ghcr.clock import EMPTY_COMMIT_SECONDS, RunClock
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import RegistryWire
from batocera_gow.host.publication.ghcr.targets import RESUMABLE_REPOSITORY_PATH
from batocera_gow.host.publication.stock.grant import PublicationGrant, positive_seconds
from batocera_gow.host.remote_payload.json_data import decode, record, text

_SCOPE = "/token?service=ghcr.io&scope=repository%3A" + (
    RESUMABLE_REPOSITORY_PATH.removeprefix("/v2/") + "%3Apull%2Cpush"
)


class ScopedBearer:
    """Use one scoped bearer, without inventing a TTL for the v44 route."""

    def __init__(
        self,
        *,
        clock: RunClock,
        wire: RegistryWire,
        grant: PublicationGrant,
        login: Callable[[], GitHubLogin],
    ) -> None:
        """Borrow the attempt clock, wire, grant and lazily acquired login."""
        self.clock = clock
        self.wire = wire
        self.grant = grant
        self.login = login
        self.token = ""
        self.fresh_until: float | None = None

    def __call__(self, _operation: str, timeout: float) -> str:
        """Return the one scoped bearer only while its next request is covered."""
        self.grant.current()
        if self.token:
            self._require_coverage(timeout)
            return self.token
        return self._exchange(timeout)

    def _exchange(self, timeout: float) -> str:
        started = self.clock.now()
        wall_started = time.time()
        response = self.wire.request(
            method="GET",
            target=_SCOPE,
            headers={"Authorization": self.login().authorization},
            body=b"",
            timeout=self.clock.request_timeout(),
        )
        if response.status != HTTPStatus.OK:
            message = (
                f"GHCR scoped credential exchange refused (HTTP {response.status})"
            )
            raise ResumeError(message)
        try:
            result = record(decode(response.body.decode("utf-8")))
            token = text(result.get("token", result.get("access_token")))
            if self.grant.blob_timing_seconds is None:
                lifetime = positive_seconds(
                    result.get("expires_in", self.grant.bearer_seconds)
                )
                self.fresh_until = started + min(lifetime, self.grant.bearer_seconds)
            elif "expires_in" in result:
                lifetime = positive_seconds(result["expires_in"])
                self.fresh_until = started + lifetime
                if "issued_at" in result:
                    issued = datetime.fromisoformat(text(result["issued_at"]))
                    if issued.utcoffset() is None:
                        message = "GHCR bearer issue time lacks a time zone"
                        raise ResumeError(message)
                    self.fresh_until = min(
                        self.fresh_until,
                        started + issued.timestamp() + lifetime - wall_started,
                    )
        except (ValueError, TypeError, OverflowError) as error:
            message = "GHCR did not return a usable scoped credential"
            raise ResumeError(message) from error
        if not token:
            message = "GHCR did not return a usable scoped credential"
            raise ResumeError(message)
        if self.grant.blob_timing_seconds is None:
            self._require_coverage(
                self.grant.timing_estimate_seconds + EMPTY_COMMIT_SECONDS
            )
        else:
            self._require_coverage(timeout)
        self.token = token
        return token

    def _require_coverage(self, seconds: float) -> None:
        fresh_until = self.fresh_until
        if fresh_until is not None and fresh_until - self.clock.now() < seconds:
            message = "Scoped GHCR bearer cannot cover the next bounded request"
            raise ResumeError(message)

    def admit_blob(self, digest: str) -> None:
        """Check the planned work against this exact blob and current authority."""
        self.grant.current()
        timings = self.grant.blob_timing_seconds
        if timings is None or digest not in timings or not self.token:
            message = "No scoped timing or authenticated admission for this blob"
            raise ResumeError(message)
        seconds = timings[digest]
        if self.clock.finish - self.clock.now() < seconds:
            message = "Blob timing estimate does not fit the original attempt deadline"
            raise ResumeError(message)
        self._require_coverage(seconds)
