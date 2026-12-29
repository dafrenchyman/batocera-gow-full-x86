"""Run Xenia's Winebus preflight before the selected stock launcher and configgen.

The packaged xenia_launcher.py shim loads this module in the same Python process:

    EmulationStation
      -> xenia_launcher.py -> this module
          -> check Winebus readiness
          -> exec the selected stock launcher with the original arguments
              -> configgen
              -> Xenia

The check must precede configgen because configgen itself invokes Wine.
Successful exec replaces this Python process with the stock launcher, so this
module does not remain as an extra supervising process. Stock Batocera retains
responsibility for emulator selection, controller configuration and game launch.
"""

import os
import sys
from pathlib import Path

from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.emulators.xenia.process import PREFIX
from batocera_gow.runtime.emulators.xenia.readiness import WinebusReadiness
from batocera_gow.runtime.project_debug import DebugPolicyError, debug_value
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

IMAGE_SELECTION = Path("/opt/gow-full-x86/image-selection.json")


def main(
    *,
    selection: ImageSelection | None = None,
    prefix: Path = PREFIX,
    wine: Path | None = None,
    launcher: str | None = None,
) -> int:
    """Prepare Winebus before configgen, then exec stock with original arguments.

    Args:
        selection: Validated packaged selection, or load immutable image metadata.
        prefix: Owned Xbox360 bottle, injectable for isolated process tests.
        wine: Explicit executable for isolated tests; production uses stock Wine.
        launcher: Explicit test exec target; production uses the stock launcher.

    Argument forwarding preserves the controller and game-launch information
    supplied by EmulationStation:

    - sys.argv[0] names our launcher script, so it is discarded.
    - sys.argv[1:] contains the original controller and game-launch arguments.
    - * expands those arguments into the replacement launcher's argument list.
    - The immutable image selection supplies the stock Wine and launcher paths.

    Successful exec replaces this process and never returns. The stock launcher
    determines the eventual exit status; handled preflight or exec failures
    return 1.
    """
    try:
        os.environ["GOW_DEBUG"] = debug_value(os.environ)
        stock = StockContract(
            ImageSelection.load(IMAGE_SELECTION) if selection is None else selection
        )
        stock_launcher = stock.launcher if launcher is None else launcher
        WinebusReadiness(
            prefix=prefix, wine64=Path(stock.wine) if wine is None else wine
        ).ensure_ready()
        os.execv(  # noqa: S606 - Absolute stock launcher.
            stock_launcher, [stock_launcher, *sys.argv[1:]]
        )
    except DebugPolicyError as error:
        sys.stderr.write("Xenia Winebus readiness: " + str(error) + ".\n")
        return 1
    except ReadinessError as error:
        sys.stderr.write("Xenia Winebus readiness: " + str(error) + ".\n")
        return 1
    except (ValueError, TypeError):
        sys.stderr.write("Xenia Winebus readiness: invalid packaged image selection.\n")
        return 1
    except OSError:
        sys.stderr.write("Xenia Winebus readiness: cannot exec the stock launcher.\n")
        return 1
    # Successful execv replaces this process; this explicit return is unreachable.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
