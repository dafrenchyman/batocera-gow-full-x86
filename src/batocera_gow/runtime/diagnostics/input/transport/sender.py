"""Operate the diagnostic owner's fixed chord and stock send helper."""

import signal
import subprocess
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.child_process import no_new_privileges
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt

from .legacy import LegacyDiagnosticOwner

if TYPE_CHECKING:
    from .transaction import TransportTransaction


class StockSender:
    """Borrow one TransportDiagnostic; never copy its mutable lifetime."""

    def __init__(self, diagnostic: "TransportTransaction") -> None:
        """Borrow the diagnostic until its own close and final publication finish."""
        self.diagnostic = diagnostic

    def chord(self, *, pressed: bool) -> None:
        """Send the fixed chord through the already-owned pad only."""
        diagnostic = self.diagnostic
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            diagnostic.service.chord(pressed=pressed)
            return
        pad = diagnostic.service.controls.pad
        if pad is None:
            message = "Transport diagnostic pad disappeared"
            raise RuntimeError(message)
        guide = pad.definition.get("guide_code")
        if type(guide) is not int:
            message = "Transport pad Guide identity differs"
            raise ValueError(message)
        for code in (guide, 304) if pressed else (304, guide):
            pad.edges.edge(kind=1, code=code, value=int(pressed))
        pad.edges.writer.syn()

    def hold_final(self, record: dict[str, object]) -> None:
        """Own the bounded stock send helper within the diagnostic lifetime."""
        diagnostic = self.diagnostic
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            diagnostic.api = subprocess.Popen(
                ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
                env=diagnostic.service.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                user=diagnostic.service.uid,
                group=diagnostic.service.broker.gid,
                extra_groups=diagnostic.service.groups,
                # The private owner is single-threaded and confines before exec.
                preexec_fn=no_new_privileges,  # noqa: PLW1509
            )
            diagnostic.api_pin = OwnedProcess(diagnostic.api.pid)
            diagnostic.service.helper_pin = diagnostic.api_pin
            record["api"] = {
                "argv": ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
                "process": process_receipt(diagnostic.api_pin),
                "injection_kind": "stock43-send-helper-source",
            }
            return
        diagnostic.api = subprocess.Popen(
            ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
            env=diagnostic.service.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        diagnostic.api_pin = OwnedProcess(diagnostic.api.pid)
        record["api"] = {
            "argv": ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
            "process": process_receipt(diagnostic.api_pin),
        }

    def stop_api(self) -> None:
        """Settle the owned helper and retain its independent cleanup receipt."""
        diagnostic = self.diagnostic
        if diagnostic.api is not None:
            if diagnostic.api.poll() is None and diagnostic.api_pin is not None:
                diagnostic.api_pin.send(signal.SIGTERM)
            try:
                diagnostic.api.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                if diagnostic.api_pin is not None:
                    diagnostic.api_pin.send(signal.SIGKILL)
                diagnostic.api.wait(timeout=0.5)
            if isinstance(diagnostic.service, LegacyDiagnosticOwner):
                helper = diagnostic.service.helper_source
                api, diagnostic.api = diagnostic.api, None
                pin, diagnostic.api_pin = diagnostic.api_pin, None
                diagnostic.service.helper_pin = None
                try:
                    if (
                        helper is not None
                        and helper.sysname in diagnostic.service.broker.sources
                    ):
                        if diagnostic.status == "terminal-fault":
                            # Root owns this helper reader, not the dead Worker's
                            # input authority. Close it without a later reset.
                            diagnostic.service.broker.sources.pop(helper.sysname)
                            diagnostic.service.broker.acknowledged.discard(
                                helper.sysname
                            )
                            helper.close()
                        else:
                            diagnostic.service.broker.revoke(helper.sysname)
                finally:
                    diagnostic.removals["helper"] = {
                        "creator": (
                            {"pid": pin.pid, "start": pin.start}
                            if pin is not None
                            else None
                        ),
                        "sysname": helper.sysname if helper is not None else None,
                        "devt": helper.devt if helper is not None else None,
                        "returncode": api.returncode,
                        "root_reaped": True,
                        "creator_absent": pin is not None and not pin.valid(),
                        "broker_reader_closed": (
                            helper is None or helper.reader is None
                        ),
                    }
                    if pin is not None:
                        pin.close()
                return
            diagnostic.api = None
        if diagnostic.api_pin is not None:
            diagnostic.api_pin.close()
            diagnostic.api_pin = None
