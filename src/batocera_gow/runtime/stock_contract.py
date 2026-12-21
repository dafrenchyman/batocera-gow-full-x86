"""Inspected stock interfaces for the two explicitly supported image selections."""

import importlib
import re
from dataclasses import dataclass

from batocera_gow.runtime.selection import ImageSelection

LEGACY_CONTEXT_ATTRIBUTE = "getHotkeysContext"
STOCK_UNKNOWN_EMULATOR = "gow-native-absent"
STOCK_LOOKUP_REFUSAL = "Stock launcher rejected the unknown emulator"
STOCK_LOOKUP_MAX_BYTES = 64 * 1024
_LEGACY_LOOKUP_EXIT = 250
_NATIVE_LOOKUP_EXIT = 203


@dataclass(frozen=True)
class StockContract:
    """Bind stock catalog, launcher and ABI paths without probing for a backend."""

    selection: ImageSelection

    @property
    def package_root(self) -> str:
        """Return the selected stock interpreter's package directory."""
        major, minor = self.selection.python_minor
        return f"/usr/lib/python{major}.{minor}/site-packages"

    @property
    def launcher(self) -> str:
        """Return the inspected stock executable, never an executable-name guess."""
        return (
            "/usr/bin/emulatorlauncher" if self.legacy else "/usr/bin/batocera-launch"
        )

    def rejects_unknown_emulator(self, output: bytes, returncode: object) -> bool:
        """Match the original stock lookup exception and wait code for this release.

        The caller must supply the complete bounded output of the original child,
        invoked with ``STOCK_UNKNOWN_EMULATOR``. A substring anywhere in that
        output, or a wait status by itself, does not identify a lookup refusal.
        """
        if not output or len(output) > STOCK_LOOKUP_MAX_BYTES:
            return False
        terminal = output.rstrip(b"\r\n")
        if self.legacy:
            return (
                type(returncode) is int
                and returncode == _LEGACY_LOOKUP_EXIT
                and re.search(
                    rb"(?:\A|\n)configgen\.exceptions\.BatoceraException: "
                    rb"No generator found for emulator "
                    + STOCK_UNKNOWN_EMULATOR.encode("ascii")
                    + rb"(?:\r?\n\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}"
                    rb" DEBUG \(emulatorlauncher\.py:\d+\):launch "
                    rb"Exiting configgen with status 250)?\Z",
                    terminal,
                )
                is not None
            )
        return (
            type(returncode) is int
            and returncode == _NATIVE_LOOKUP_EXIT
            and re.search(
                rb"(?:\A|\n)    \| batocera_launch\.exceptions\.UnknownEmulator\r?\n"
                rb"    \+------------------------------------"
                rb"(?:\r?\n\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] \[DEBUG  \]"
                rb" \(batocera_launch\.launch:launch:\d+\):"
                rb" Exiting batocera-launch with status 203)?\Z",
                terminal,
            )
            is not None
        )

    @property
    def wine(self) -> str:
        """Return the selected Xbox360 Proton loader inspected in stock configgen."""
        return "/usr/wine/wine-proton/bin/" + ("wine64" if self.legacy else "wine")

    @property
    def wine_preloader(self) -> str:
        """Pin the selected stock Wine actor, separately from its launcher."""
        relative = (
            "bin/wine64-preloader"
            if self.legacy
            else "lib/wine/x86_64-unix/wine64-preloader"
        )
        return "/usr/wine/wine-proton/" + relative

    @property
    def legacy(self) -> bool:
        """Identify the retained configgen API from the declared release."""
        return self.selection.release == "43.1"

    @property
    def completion_path(self) -> str:
        """Name the inspected synchronous or independently assisted stock return."""
        return (
            "unchanged synchronous stock launcher"
            if self.legacy
            else "actual stock-dispatched owned gameStop metadata refresh"
        )

    @property
    def launcher_module(self) -> str:
        """Return the stock implementation whose bytes bind exit observations."""
        return (
            "configgen/emulatorlauncher.py"
            if self.legacy
            else "batocera_launch/launch.py"
        )

    @property
    def launcher_source(self) -> str:
        """Return the exact installed launcher implementation path."""
        return self.package_root + "/" + self.launcher_module

    @property
    def catalog_id(self) -> str:
        """Describe the selected stock catalog without a custom content hash."""
        return f"{self.selection.release}:{self.selection.cpu_variant}:stock-catalog"

    @property
    def catalog_counts(self) -> tuple[int, int, int, int]:
        """Return systems, emulators, unique pairs and complete mappings."""
        return (253, 98, 233, 477) if self.legacy else (256, 104, 242, 487)

    @property
    def catalog_asset(self) -> str:
        """Select original-byte maintained catalog input for host preparation."""
        if self.legacy:
            return "stock-es_systems-v43.1.cfg"
        return "stock-es_systems-v44.cfg"

    @property
    def revision(self) -> str | None:
        """Keep the unknown44 binary build revision explicitly unknown."""
        return "155c2d8d304cbb53db52e9479dcf683392821d5c" if self.legacy else None

    @property
    def sdl2(self) -> str:
        """Return the regular stock SDL2 library inventoried for this release."""
        return "/usr/lib/libSDL2-2.0.so.0.3200." + ("8" if self.legacy else "10")

    @property
    def sdl3(self) -> str:
        """Return the actual xemu consumer's regular SDL3 library."""
        return "/usr/lib/libSDL3.so.0.4." + ("2" if self.legacy else "14")

    @property
    def xemu_version(self) -> tuple[str, str, str]:
        """Return observed executable metadata, independently of recipe provenance."""
        return (
            (
                "0.8.134",
                "fc9980d2962cbec656253106ea2e121fab1e68d4",
                "Fri May 29 06:08:30 AM UTC 2026",
            )
            if self.legacy
            else (
                "0.8.136",
                "fc24584ce88f0915ad7f04775bb7712c2e3f49ee",
                "Fri Nov 13 09:35:19 AM UTC 2026",
            )
        )

    def emulator_sources(self, backend: str) -> tuple[str, ...]:
        """Return required inspected generator/plugin inputs for an existing case."""
        if self.legacy:
            names = {
                "libretro": (
                    "generators/libretro/libretroGenerator.py",
                    "generators/libretro/libretroControllers.py",
                ),
                "duckstation": ("generators/duckstation/duckstationGenerator.py",),
                "xemu": tuple(
                    "generators/xemu/" + name
                    for name in ("xemuGenerator.py", "xemuConfig.py", "xemuPaths.py")
                ),
                "xenia-canary": (
                    "generators/xenia/xeniaGenerator.py",
                    "utils/wine.py",
                ),
            }[backend]
            return tuple(self.package_root + "/configgen/" + name for name in names)
        if backend == "xenia-canary":
            return (
                self.package_root + "/batocera_launch/emulators/xenia.py",
                self.package_root + "/batocera_common/wine.py",
            )
        relative = (
            "batocera_launch_libretro/emulator.py"
            if backend == "libretro"
            else "batocera_launch/emulators/" + backend + ".py"
        )
        return (self.package_root + "/" + relative,)

    @property
    def input_sources(self) -> tuple[str, ...]:
        """Retain controller generation, context and launcher lifecycle provenance."""
        relative = (
            (
                "configgen/controller.py",
                "configgen/controllersConfig.py",
                "configgen/utils/hotkeygen.py",
                "configgen/utils/logger.py",
            )
            if self.legacy
            else (
                "batocera_launch/devices/controller.py",
                "batocera_launch/devices/hotkeygen.py",
                "batocera_launch/devices/evmapy.py",
                "batocera_launch/emulator.py",
                "batocera_launch/asyncio.py",
                "hotkeygen/daemon.py",
                "hotkeygen/dbus/client.py",
            )
        )
        return tuple(self.package_root + "/" + path for path in relative)

    def hotkey_context(self, backend: str) -> dict[str, object]:
        """Read the inspected selected declaration without starting an emulator."""
        if self.legacy:
            backend_name, class_name = {
                "libretro": ("libretro", "LibretroGenerator"),
                "duckstation": ("duckstation", "DuckstationGenerator"),
                "xemu": ("xemu", "XemuGenerator"),
                "xenia-canary": ("xenia", "XeniaGenerator"),
            }[backend]
            module_name = f"configgen.generators.{backend_name}.{backend_name}Generator"
        else:
            module_name, class_name = {
                "libretro": ("batocera_launch_libretro.emulator", "Libretro"),
                "duckstation": ("batocera_launch.emulators.duckstation", "Duckstation"),
                "xemu": ("batocera_launch.emulators.xemu", "Xemu"),
                "xenia-canary": ("batocera_launch.emulators.xenia", "Xenia"),
            }[backend]
        module = importlib.import_module(module_name)
        implementation: object = getattr(module, class_name)
        if not isinstance(implementation, type):
            msg = "Selected stock emulator class missing"
            raise TypeError(msg)
        instance: object = object.__new__(implementation)
        if self.legacy:
            getter = getattr(instance, LEGACY_CONTEXT_ATTRIBUTE)
            context: object = getter()
        else:
            context = getattr(instance, "hotkeygen_context", None)
        if not isinstance(context, dict) or not all(
            isinstance(key, str) for key in context
        ):
            msg = "Selected stock hotkey declaration missing"
            raise TypeError(msg)
        return dict(context)
