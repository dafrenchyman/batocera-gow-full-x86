"""Import stock configgen and discover SDL after the app privilege drop."""

import importlib
import sys


def main() -> None:
    """Report the SDL major version using stock-only optional dependencies."""
    # These modules are supplied only by the disposable stock image.
    importlib.import_module("configgen.emulatorlauncher")
    sdl = importlib.import_module("sdl2")
    version = sdl.SDL_version()
    sdl.SDL_GetVersion(version)
    sys.stdout.write(f"{version.major}\n")


if __name__ == "__main__":
    main()
