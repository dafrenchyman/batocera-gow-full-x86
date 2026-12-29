"""Run the unchanged stock controller writer with the disposable app identity."""

import importlib
import os


def main() -> None:
    """Write a stock-format controller database as UID and GID 1000."""
    # Configgen exists only in the selected stock archive, not the host environment.
    controllers = importlib.import_module("configgen.controller")
    inputs = importlib.import_module("configgen.input")
    assert os.getuid() == os.getgid() == 1000
    controller = controllers.Controller(
        name="fixture",
        type="joystick",
        guid="fixture-guid",
        player_number=1,
        index=0,
        real_name="Fixture Pad",
        device_path="/dev/null",
        button_count=1,
        hat_count=0,
        axis_count=0,
        inputs_={"start": inputs.Input(name="start", type="button", id="7", value="1")},
    )
    controllers.write_sdl_controller_db(
        [controller], "/usr/share/duckstation/resources/gamecontrollerdb.txt"
    )


if __name__ == "__main__":
    main()
