"""Dispatch only the fixed internal keyboard holder and focus roles."""

import json
import sys

from batocera_gow.runtime.input.admission import DiagnosticError

from . import focus, holder, protocol


def main() -> None:
    """Run fixed internal holder/focus observer roles, never a key CLI."""
    if sys.argv[1:] == ["focus"]:
        sys.stdout.write(json.dumps(focus.focus_observation()) + "\n")
    elif (
        len(sys.argv) == protocol.HOLDER_ARGC
        and sys.argv[1] == "holder"
        and sys.argv[2].isdecimal()
    ):
        holder.run_holder(int(sys.argv[2]))
    else:
        message = "Only fixed keyboard internal roles are supported"
        raise DiagnosticError(message)


if __name__ == "__main__":
    main()
