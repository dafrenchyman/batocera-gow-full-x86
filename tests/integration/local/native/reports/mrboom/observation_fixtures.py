"""Independent stock44 display observations for retained MrBoom evidence."""

from batocera_gow.common.records import record
from batocera_gow.runtime.selection import ImageSelection

V44 = ImageSelection("44", "v3", "stock-labwc")


def observe_x11_backend(probe: dict[str, object]) -> None:
    """Supply independently modeled original window/listener observations."""
    consumption = record(probe["native_device_consumption"])
    consumption["display_protocol"] = "x11"
    transition = record(probe["transition"])
    probe["native_device_consumption"] = consumption
    transition["stock_launch_display"] = {
        "rendered_content": True,
        "live": True,
        "protocol": "x11",
        "observed_gl_context": "gl_sdl",
        "width": 1,
        "height": 1,
        "title": "RetroArch",
        "window": {
            "pid": 91,
            "start": 931,
            "window": 4194314,
            "active": True,
            "listener": {
                "pid": 33,
                "start": 900,
                "executable": "/usr/bin/labwc",
                "authentication": "SO_PEERCRED-owned-compositor-listener",
            },
        },
    }
    probe["transition"] = transition
