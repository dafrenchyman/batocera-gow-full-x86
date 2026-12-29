"""Fixed paths, evidence identities and bounds for emulator diagnostics."""

from pathlib import Path

CATALOG = Path("/usr/share/emulationstation/es_systems.cfg")

HOTKEYGEN = Path("/usr/bin/hotkeygen")

ROMS = Path("/home/retro/userdata/roms")

LAUNCH_ROMS = Path("/userdata/roms")

PROFILE = Path("/userdata/system/configs/emulationstation/es_input.cfg")

DUCKSTATION_SETTINGS = Path("/userdata/system/configs/duckstation/settings.ini")

XEMU_CONFIG = Path("/userdata/system/configs/xemu/xemu.toml")

XEMU_FILES = {
    "flashrom_path": "/userdata/bios/Complex_4627.bin",
    "bootrom_path": "/userdata/bios/mcpx_1.0.bin",
    "hdd_path": "/userdata/saves/xbox/xbox_hdd.qcow2",
    "eeprom_path": "/userdata/saves/xbox/xemu_eeprom.bin",
}

ASSERTIONS = "stock-native-observed-exit-v3"

CONTROLS = (
    "none",
    "withhold-readiness",
    "withhold-chord",
    "wrong-window",
    "pre-chord-death",
    "launcher-error",
    "early-native-exit",
)

SDL_CONTROL_COUNTS = 3

SDL_GUID_LENGTH = 32

MAX_RESET_HELPER_ARGV_BYTES = 4096

MAX_DAEMON_READER_FDS = 256

MAX_DAEMON_FDINFO_BYTES = 4096

MAX_DAEMON_READER_SAMPLES = 3

MAX_LEGACY_CHORD_EVENTS = 16

LEGACY_CHORD_SECONDS = 2

LEGACY_CHORD_HOLD_SECONDS = 0.25

LEGACY_CHORD_QUIET_SECONDS = 0.05

MRBOOM_CORE_HZ = 60

LEGACY_EXIT_RELATIVE_EVENT = 2

LEGACY_EXIT_AXIS_VALUE = -10000

SDL_MAPPING_PREFIX_FIELDS = 2

SDL_MAX_GAMEPADS = 64

SDL_LOG_INPUT_CATEGORY = 7

SDL_LOG_DEBUG_PRIORITY = 2

MAX_EVENT_CODE = 0xFFFF

MAX_ENVIRONMENT_BYTES = 262144

MAX_METADATA_BYTES = 65536

MAX_PROCFS_BYTES = 1024 * 1024

MAX_UDEV_RECORD_BYTES = 4096

MAX_LEADER_STAT_BYTES = 4096

MAX_FIRST_USE_BYTES = 4096

MAX_XENIA_CANDIDATE_OBSERVATIONS = 8

PROC_MAP_REQUIRED_FIELDS = 5

PROC_STAT_REQUIRED_FIELDS = 20

STOCK_XBOX_HDD_BYTES = 4521984

MIN_RENDER_WIDTH = 256

MIN_RENDER_HEIGHT = 224

MIN_RENDER_COLORS = 2

MAX_EXCEPTION_BYTES = 8192

MAX_EXCEPTION_LINES = 128

MAX_EXCEPTION_FRAMES = 8

MAX_ERRNO = 4095

MAX_STARTUP_LINES = 256

LINUX_INPUT_MAJOR = 13

MAX_X11_VISUAL = 0xFFFFFFFF

DUCKSTATION_VISUAL_ARGUMENT_FIELDS = 7

DUCKSTATION_ARGUMENT_FIELDS = 5

NEWLINE_BYTE = 10

SDL_AXIS_QUALIFICATION_THRESHOLD = -16000
