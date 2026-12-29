"""Read-only stock-base admission and declared source-route checks."""

from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.source import source_preflight
from batocera_gow.host.publication.stock.operation import StockPublisher
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence
from batocera_gow.runtime.selection import profile_selection

from .fixtures import ProcessRegistry, save


def test_base_plan_is_read_only_and_preserves_original_stock_provenance(
    base_input: tuple[ProjectPaths, Path, Path],
) -> None:
    """Original stock-only proof needs no invented application Git/worktree identity."""
    paths, selected, state = base_input
    before = {
        path: path.read_bytes() for path in paths.root.rglob("*") if path.is_file()
    }
    publisher = StockPublisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state)
    )
    plan = publisher.publish_stock_base(selected=selected, dry_run=True)
    assert plan["consumer_route"] == "verified-stock-base-build-input"
    assert plan["producer_source_metadata"] == "unavailable-original-stock-producer"
    assert plan["registry"] == "not-contacted"
    assert plan["public_visibility"] == "unverified"
    assert {
        path: path.read_bytes() for path in paths.root.rglob("*") if path.is_file()
    } == before


@pytest.mark.parametrize(
    "damage",
    [
        "role",
        "schema",
        "layers",
        "source",
        "notice",
        "directions",
        "physical",
        "config",
        "partial-provenance",
    ],
)
def test_invalid_base_refuses_before_registry_or_receipt_mutation(
    base_input: tuple[ProjectPaths, Path, Path],
    damage: str,
) -> None:
    """Actual producer/source/config/ordered-layer faults fail early, without pulls."""
    paths, selected, state = base_input
    base = record(decode(selected.read_text(encoding="utf-8")))
    if damage in {"role", "schema", "layers", "partial-provenance"}:
        faults: dict[str, tuple[str, Json]] = {
            "role": ("role", "application"),
            "schema": ("schema", 99),
            "layers": ("layers", ["sha256:" + "e" * 64]),
            "partial-provenance": ("source_kind", "worktree"),
        }
        field, value = faults[damage]
        base[field] = value
        save(selected, base)
    elif damage == "notice":
        save(
            paths.root / str(base["stock"]),
            {"schema": 2, "entries": {"/OTHER": {"type": 32768, "size": 12}}},
        )
    elif damage == "directions":
        (paths.root / "SOURCE.md").unlink()
    elif damage == "source":
        (paths.root / "build-assets/publication-sources.json").unlink()
    elif damage == "physical":
        layer = record(sequence(base["physical_layers"])[0])
        (paths.root / str(layer["path"])).write_bytes(b"changed")
    else:
        (selected.parent / "verification/image-config.json").write_text(
            "{}", encoding="utf-8"
        )
    before = state.read_bytes()
    publisher = StockPublisher(
        paths=paths, output=selected.parent, runner=ProcessRegistry(state)
    )
    with pytest.raises((ValueError, TypeError, OSError)):
        publisher.publish_stock_base(selected=selected)
    assert state.read_bytes() == before
    assert not (selected.parent / "base-publication-manifest.json").exists()


@pytest.mark.parametrize("changed", [False, True])
def test_selected_dependency_recipe_must_match_its_declared_source_route(
    base_input: tuple[ProjectPaths, Path, Path],
    *,
    changed: bool,
) -> None:
    """Selected built recipe bytes, not today's checkout, identify dependency source."""
    paths, selected, _ = base_input
    base = record(decode(selected.read_text(encoding="utf-8")))
    selection = profile_selection(
        "batocera-v43.1-generic"
        if record(base["selection"])["release"] == "43.1"
        else "batocera-v44-v3"
    )
    policy_path = paths.root / "build-assets/publication-sources.json"
    policy = record(decode(policy_path.read_text(encoding="utf-8")))
    entries = record(policy["selections"])
    entry = record(entries[selection.profile])
    entry.update(
        dependency_directions="SOURCE.md",
        dependency_archive_url="https://example.invalid/selected-nixpkgs.tar.gz",
    )
    entries[selection.profile] = entry
    policy["selections"] = entries
    save(policy_path, policy)
    recipe = paths.root / "selected-bridge.nix"
    url = (
        "https://example.invalid/wrong-nixpkgs.tar.gz"
        if changed
        else "https://example.invalid/selected-nixpkgs.tar.gz"
    )
    recipe.write_text(
        'builtins.fetchTarball { url = "' + url + '"; }', encoding="utf-8"
    )
    stock = record(
        decode((paths.root / str(base["stock"])).read_text(encoding="utf-8"))
    )
    if changed:
        with pytest.raises(
            ValueError, match="Selected dependency source recipe disagrees"
        ):
            source_preflight(
                paths=paths,
                producer={**base, **record(selection.record()), "role": "application"},
                stock=stock,
                dependency_recipe=recipe,
            )
    else:
        result = source_preflight(
            paths=paths,
            producer={**base, **record(selection.record()), "role": "application"},
            stock=stock,
            dependency_recipe=recipe,
        )
        assert (
            result["dependency_archive_url"]
            == "https://example.invalid/selected-nixpkgs.tar.gz"
        )
