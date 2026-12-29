"""Read only the fixed installed sources for isolated local native entry modes."""

from pathlib import Path


def local_bundle() -> dict[str, str]:
    """Read the fixed maintained sources for either authorized local entry."""
    host = Path(__file__).parents[2]
    runtime = host.parent / "runtime"
    return {
        "helper": (host / "remote_payload/native/request.py").read_text(
            encoding="utf-8"
        ),
        **{
            "remote_payload_native_" + name.replace("/", "_"): (
                host / "remote_payload/native" / (name + ".py")
            ).read_text(encoding="utf-8")
            for name in (
                "state",
                "namespace",
                "image_receiver",
                "target",
                "context",
                "diagnostics",
                "images",
                "session",
                "system_policy",
                "system",
                "development",
                "cleanup",
                "storage_probe",
                "observations/contracts",
                "observations/failures",
                "observations/process_identity",
                "observations/pulse_pairs",
                "observations/startup",
                "observations/stock_receipts",
                "observations/terminal",
                "retention/inventory",
                "observations/installed",
                "observations/pulse",
                "observations/transport",
                "retention/references",
                "observations/legacy_process",
                "observations/snapshot",
                "observations/process",
                "retention/bindings",
                "observations/evidence",
                "retention/history",
                "retention/presence",
                "retention/observer",
            )
        },
        **{
            "common_" + name: (host.parent / "common" / (name + ".py")).read_text(
                encoding="utf-8"
            )
            for name in ("records", "files", "storage", "images", "docker_storage")
        },
        "qualification_process": (host / "qualification/process.py").read_text(
            encoding="utf-8"
        ),
        **{
            "qualification_parent_" + name: (
                host / "qualification/parent" / (name + ".py")
            ).read_text(encoding="utf-8")
            for name in (
                "contracts",
                "cases",
                "process",
                "files",
                "resources",
                "roots",
                "native",
                "recovery",
                "run",
                "remote",
            )
        },
        "development_remote": (host / "development/remote.py").read_text(
            encoding="utf-8"
        ),
        **{
            "native_validation_" + name: (
                host / "native/validation" / (name + ".py")
            ).read_text(encoding="utf-8")
            for name in (
                "audio_contracts",
                "structured_preservation",
                "pulse_discovery",
                "pulse_views",
                "pulse_routes",
                "pulse_preservation",
            )
        },
        **{
            "native_delivery_" + name: (
                host / "native/delivery" / (name + ".py")
            ).read_text(encoding="utf-8")
            for name in ("archive", "errors")
        },
        **{
            "output_" + name: (host / "output" / (name + ".py")).read_text(
                encoding="utf-8"
            )
            for name in (
                "visibility",
                "descriptor_pins",
                "reference_matches",
                "mounts",
                "retention_matches",
                "local_references",
                "output_references",
                "references",
                "image_target",
            )
        },
        "selection": (runtime / "selection.py").read_text(encoding="utf-8"),
        "integration_cases": (runtime / "integration_cases.py").read_text(
            encoding="utf-8"
        ),
        **{
            "renderer_" + name: (
                runtime / "diagnostics/emulators/renderer" / (name + ".py")
            ).read_text(encoding="utf-8")
            for name in ("contract", "actor", "namespace", "devices", "observation")
        },
        "renderer_provider_remote": (host / "renderer_provider_remote.py").read_text(
            encoding="utf-8"
        ),
    }


if __name__ == "__main__":
    bundle = local_bundle()
