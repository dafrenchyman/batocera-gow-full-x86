"""Independent complete publication observations for delivery consumer tests."""

from batocera_gow.host.remote_payload.json_data import Json

REPOSITORY = "ghcr.io/dafrenchyman/batocera-gow-full-x86"


def publication_receipt(
    *,
    revision: str = "a" * 40,
    image: str = "sha256:" + "b" * 64,
    digest: str = "sha256:" + "c" * 64,
    profile: str = "batocera-v43.1-generic",
) -> dict[str, Json]:
    """Describe committed publication stages for the selected supported profile."""
    release, variant, backend = (
        ("44", "v3", "stock-labwc")
        if profile == "batocera-v44-v3"
        else ("43.1", "generic", "xwayland-openbox")
    )
    aliases = (
        [
            REPOSITORY + ":batocera-v44-v3",
            REPOSITORY + ":batocera-v44",
            REPOSITORY + ":latest",
        ]
        if release == "44"
        else [REPOSITORY + ":batocera-v43.1"]
    )
    return {
        "schema": 2,
        "status": "success",
        "release": release,
        "cpu_variant": variant,
        "display_backend": backend,
        "adapter_revision": revision,
        "source_kind": "git",
        "build_id": "6" * 32,
        "input_sha256": "4" * 64,
        "input_md5": "5" * 32,
        "image_id": image,
        "immutable_reference": REPOSITORY + ":" + profile + "-build-" + "6" * 32,
        "digest": digest,
        "immutable_status": "published",
        "policy": {
            "releases": [
                {"release": "43.1", "default_variant": "generic"},
                {"release": "44", "default_variant": "v3"},
            ]
        },
        "published_default": {
            "release": "44",
            "cpu_variant": "v3",
            "image_id": "sha256:" + "8" * 64,
            "digest": "sha256:" + "9" * 64,
            "display_backend": "stock-labwc",
            "adapter_revision": "e" * 40,
            "input_sha256": "4" * 64,
        },
        "aliases": [
            {"reference": alias, "status": "verified", "digest": digest}
            for alias in aliases
        ],
        "latest_disposition": "updated" if release == "44" else "untouched",
        "failed_stage": None,
    }


def publication_build(receipt: dict[str, Json]) -> dict[str, Json]:
    """Describe the matching retained build, independently of receipt validation."""
    return {
        "schema": 2,
        "status": "success",
        "inventory_verified": True,
        "release": receipt["release"],
        "cpu_variant": receipt["cpu_variant"],
        "display_backend": receipt["display_backend"],
        "adapter_revision": receipt["adapter_revision"],
        "source_kind": "git",
        "build_id": receipt["build_id"],
        "image_id": receipt["image_id"],
        "local_image": "batocera-gow-full-experiment:"
        + str(receipt["immutable_reference"]).split(":", 1)[1],
        "input_sha256": "4" * 64,
        "input_md5": "5" * 32,
    }
