"""Independent ordinary and current-beta TOML documents and application identities."""

from batocera_gow.host.remote_payload.contracts import REPOSITORY

IMAGE = REPOSITORY + "@sha256:" + "a" * 64
MOUNTS = [
    "/ROMs:/home/retro/userdata/roms:ro",
    "/ROMs/bioses:/home/retro/userdata/bios:ro",
]
OLD_APP = """[[profiles.apps]]
# Keep the existing library exactly as it was.
title = "Batocera"
start_audio_server = true
[profiles.apps.runner]
type = "docker"
name = "Batocera"
image = "ghcr.io/dafrenchyman/batocera-gow:latest"
mounts = ["/ROMs:/userdata/roms:ro", "/ROMs/bioses:/userdata/bios:ro"]
"""
CONFIG = (
    """# Pairing settings must not be backed up or rewritten.
uuid = "fixture-not-a-secret"
[[profiles]]
id = "moonlight"
name = "Moonlight"
[[profiles.apps]]
title = "Desktop"
[profiles.apps.runner]
type = "docker"
name = "Desktop"
image = "desktop:latest"

[[profiles]]
id = "user"
name = "User"
"""
    + OLD_APP
    + """
[[profiles]]
id = "guest"
name = "Guest"
"""
)
BASE_CREATE = (
    '{"HostConfig":{"IpcMode":"host","ShmSize":4294967296,'
    '"CapAdd":["SYS_NICE"]},"WorkingDir":"/opt/current"}'
)
BETA_TEMPLATE = (
    """[[profiles.apps]]
# Current beta settings, not the generic user's defaults.
title = 'Current Batocera 44'
start_audio_server = false
start_virtual_compositor = true
icon_png_path = '/icons/current-44.png'
[profiles.apps.runner]
type = 'docker'
name = 'WolfBatoceraCurrent44'
image = 'current44:latest'
mounts = ['/Media:/userdata/roms:ro', '/Bios:/userdata/bios:ro']
devices = ['/dev/dri:/dev/dri:rwm', '/dev/uinput:/dev/uinput:rwm']
env = []
ports = ['127.0.0.1:8080:8080/tcp']
"""
    "base_create_json = '" + BASE_CREATE + "'\n"
)
BETA_CONFIG = (
    CONFIG
    + """
[[profiles]]
id = 'beta'
name = 'Beta'
"""
    + BETA_TEMPLATE
    + """
[[profiles]]
id = 'spectator'
name = 'Spectator'
"""
)
LOCAL_BETA_IMAGE = "sha256:" + "c" * 64
NEW_BETA_RUNNER = "WolfBatoceraFresh44"
NEW_BETA_TITLE = "Fresh Batocera 44 beta"
