"""Read stock declarations without publishing private qualification inputs."""

from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.qualification.signatures import load_cases
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract


def advertised_coverage(
    qualified: Sequence[str],
    selected: Sequence[str],
    *,
    project_root: Path = Path(),
    selection: ImageSelection = LEGACY_SELECTION,
) -> dict[str, object]:
    """Expose advertised mappings without inflating qualification.

    Args:
        qualified: Exact definitions with validated current-input proof.
        selected: Definitions selected for this run, not passing results.
        project_root: Explicit root containing the declared catalog and case assets.
        selection: Verified packaged selection whose stock catalog is advertised.

    Returns:
        All stock systems/mappings, declared variants, rights/prerequisite gaps
        and independent inventory/selection counts. No private identity is emitted.
    """
    catalog_path = (
        project_root / "tests/assets/media" / StockContract(selection).catalog_asset
    )
    catalog = load_catalog(catalog_path, selection=selection)
    definitions = load_cases(
        project_root / "tests/assets/media/cases.json",
        catalog_path=catalog_path,
        selection=selection,
    )
    mappings: list[dict[str, object]] = []
    systems: list[dict[str, object]] = []
    for system in catalog.systems:
        systems.append(
            {
                "system": system.system,
                "directory": system.directory,
                "formats": list(system.extensions),
                "mapping_count": len(system.backends),
                "disposition": "advertised-not-native-proof"
                if system.backends
                else "non-ROM-category",
            }
        )
        for backend, core in system.backends:
            cases = [
                case
                for case in definitions
                if (case.system, case.backend, case.core)
                == (system.system, backend, core)
            ]
            mappings.append(
                {
                    "system": system.system,
                    "backend": backend,
                    "core": core,
                    "status": "qualified-selected"
                    if any(
                        case.identifier in qualified and case.identifier in selected
                        for case in cases
                    )
                    else "qualified-not-selected"
                    if any(case.identifier in qualified for case in cases)
                    else "unqualified"
                    if cases
                    else "no-executable-definition",
                    "definitions": [
                        {
                            "case": case.identifier,
                            "variant": case.variant,
                            "required": case.required,
                            "route": case.route,
                            "rights": case.rights,
                            "prerequisites": case.firmware,
                            "gaps": list(case.gaps),
                            "qualification": "qualified-exact-input"
                            if case.identifier in qualified
                            else "unqualified",
                            "selected": case.identifier in selected,
                        }
                        for case in cases
                    ],
                }
            )
    return {
        "catalog_id": catalog.catalog_id,
        "inventory_counts": dict(
            zip(
                ("systems", "emulators", "backend_core_pairs", "mappings"),
                catalog.counts(),
                strict=True,
            )
        ),
        "qualified_definition_count": len(qualified),
        "selected_definition_count": len(selected),
        "unqualified_mapping_count": sum(
            row["status"] in ("unqualified", "no-executable-definition")
            for row in mappings
        ),
        "systems": systems,
        "mappings": mappings,
    }
