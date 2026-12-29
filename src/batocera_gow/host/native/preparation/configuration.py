"""Assemble native preparation configuration from one resolved settings snapshot."""

import json
from pathlib import Path

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.inventory import load_integrity
from batocera_gow.host.qualification.admission import MAX_IMAGE_BYTES
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract


def configured_native(  # noqa: PLR0913 - selected evidence paths, service route and selector scope are independent inputs.
    settings: HostSettings,
    project_root: Path,
    build: Path,
    stock: Path,
    *,
    session_required: bool = True,
    selectors: tuple[str, ...] | None = None,
) -> NativeConfig:
    """Assemble frozen native configuration from one already-resolved snapshot."""
    configured_debug = settings.get("GOW_DEBUG")
    debug = "1" if configured_debug is None else configured_debug
    debug_value({"GOW_DEBUG": debug})
    if selectors is None:
        selectors = ("all",) if session_required else ()
    image, source, stock_sha, inventory = load_integrity(build, stock, selectors)
    build_record = record(json.loads(build.read_text(encoding="utf-8")))
    selection = ImageSelection.from_record(build_record)

    def setting(name: str, default: str | None = None) -> str:
        value = settings.get("BATOCERA_GOW_" + name, default)
        if not value:
            raise NativeError(
                "Required native setting is missing: BATOCERA_GOW_" + name
            )
        return value

    try:
        return NativeConfig(
            image=image,
            source=source,
            stock_sha256=stock_sha,
            target_kind="ssh",
            target=setting("SSH_TARGET"),
            target_identity=None,
            image_byte_limit=int(setting("IMAGE_BYTE_LIMIT", str(MAX_IMAGE_BYTES))),
            roots=(
                None
                if not session_required
                or (
                    selection.display_backend == "stock-labwc"
                    and not any(
                        settings.get("BATOCERA_GOW_" + kind + "_ROOT")
                        for kind in ("ROMS", "BIOS")
                    )
                )
                else ContentRoots.from_environment(settings.values)
            ),
            inventory=inventory,
            render_node=setting("RENDER_NODE") if session_required else None,
            video_caps=setting("VIDEO_CAPS") if session_required else None,
            infrastructure=tuple(
                (settings.get("BATOCERA_GOW_INFRASTRUCTURE_CONTAINERS") or "").split()
            )
            if session_required
            else (),
            host_root=setting("HOST_ROOT", "/etc/wolf"),
            local_root=setting("LOCAL_ROOT", "/etc/wolf") if session_required else None,
            wolf_container=setting("WOLF_CONTAINER", "wolf")
            if session_required
            else None,
            api_socket=setting("API_SOCKET", "/var/run/wolf/wolf.sock")
            if session_required
            else None,
            profile=setting("PROFILE", "user") if session_required else None,
            uid=int(setting("UID", "1000")),
            gid=int(setting("GID", "1000")),
            selectors=selectors,
            session_required=session_required,
            debug=debug,
            project_root=project_root,
            image_selection=selection,
            build_id=text(build_record.get("build_id")),
            catalog=load_catalog(
                project_root
                / "tests/assets/media"
                / StockContract(selection).catalog_asset,
                selection=selection,
            ),
        )
    except ValueError:
        msg = "Native settings are invalid"
        raise NativeError(msg) from None
