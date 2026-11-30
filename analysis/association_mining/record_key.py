"""
Stable product join key for Pipeline B.

The Products_json dataset uses two inconsistent record_id schemes:
  - 94 products share the same record_id across all 3 tiers (e.g. 'BO-X-Y')
  - 87 products have tier-suffixed record_ids (e.g. 'BO-X-Y__T1', '__T2', '__T3')

Using record_id as a join key fails for the 87-product group.  The correct
join key is the folder path relative to Products_json/ (see CLAUDE.md §Known
inconsistencies).

This module builds a ProductKey (the folder path) and provides helpers to
join tier files for the same product.
"""

from __future__ import annotations

import pathlib
import json
from dataclasses import dataclass, field

from analysis.association_mining import config_loader


# ---------------------------------------------------------------------------
# ProductKey
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProductKey:
    """Stable identifier derived from folder path, independent of record_id."""
    material_class: str    # 'base_oil', 'additive_package', 'additive_component', ...
    supplier:       str    # folder name under Products_json/<Class>/
    product_id:     str    # innermost folder name

    @property
    def folder_path(self) -> str:
        """Relative path: '<ClassFolder>/<supplier>/<product_id>'"""
        return f"{_CLASS_FOLDER[self.material_class]}/{self.supplier}/{self.product_id}"

    def __str__(self) -> str:
        return f"{self.material_class}::{self.supplier}/{self.product_id}"


# Class <-> folder maps, loaded from config/class_registry.json (see
# config_loader.py). Adding a 4th material_class only needs a new entry in
# that JSON file plus its json_templates/ file(s) -- nothing here needs to
# change for the default (module-level) case.
_CLASS_FOLDER: dict[str, str] = config_loader.class_folder_map()
_FOLDER_CLASS: dict[str, str] = config_loader.folder_class_map()


def key_from_path(
    json_path: pathlib.Path, root: pathlib.Path,
    config_dir: pathlib.Path | str | None = None,
) -> ProductKey:
    """Derive a ProductKey from the file path alone (no JSON read required).

    *root* is the Products_json directory. *config_dir* overrides the
    class_registry.json location (used by tests to add a fake class without
    touching the real config/).
    Path structure: <root>/<ClassFolder>/<supplier>/<product_id>/<file>.json
    """
    rel = json_path.relative_to(root)
    parts = rel.parts  # (ClassFolder, supplier, product_id, filename)
    if len(parts) < 4:
        raise ValueError(f"Unexpected path depth: {json_path}")
    class_folder, supplier, product_id = parts[0], parts[1], parts[2]
    folder_class = _FOLDER_CLASS if config_dir is None else config_loader.folder_class_map(config_dir)
    mat_class = folder_class.get(class_folder)
    if mat_class is None:
        raise ValueError(f"Unrecognised class folder: {class_folder!r}")
    return ProductKey(
        material_class=mat_class,
        supplier=supplier,
        product_id=product_id,
    )


# ---------------------------------------------------------------------------
# Tier grouping
# ---------------------------------------------------------------------------

@dataclass
class TierGroup:
    """All tier files for one product, keyed by tier number."""
    key:   ProductKey
    tiers: dict[int, pathlib.Path] = field(default_factory=dict)

    def tier_path(self, tier: int) -> pathlib.Path | None:
        return self.tiers.get(tier)

    def load_tier(self, tier: int) -> dict | None:
        p = self.tiers.get(tier)
        if p is None:
            return None
        return json.loads(p.read_bytes())

    def load_all(self) -> dict[int, dict]:
        return {t: json.loads(p.read_bytes()) for t, p in sorted(self.tiers.items())}


#: Allowed `reason` values for GroupingException.
GROUPING_EXCEPTION_REASONS = frozenset({
    "unknown_class_folder",
    "bad_path_depth",
    "invalid_json",
    "missing_tier",
    "non_integer_tier",
    "duplicate_product_tier",
})


@dataclass(frozen=True)
class GroupingException:
    """One file that group_by_product() could not place, or a duplicate it refused."""
    file: str      # path of the file that triggered the exception
    reason: str     # one of GROUPING_EXCEPTION_REASONS
    details: str    # human-readable explanation


class StrictGroupingError(RuntimeError):
    """Raised by group_by_product(..., strict=True) when any exception occurred."""

    def __init__(self, exceptions: list[GroupingException]):
        self.exceptions = exceptions
        super().__init__(
            f"{len(exceptions)} grouping exception(s): "
            + "; ".join(f"{e.reason} ({e.file})" for e in exceptions)
        )


def group_by_product(
    root: pathlib.Path, strict: bool = False,
    config_dir: pathlib.Path | str | None = None,
) -> tuple[dict[ProductKey, TierGroup], list[GroupingException]]:
    """Scan Products_json and return one TierGroup per unique product folder.

    Reads *tier* from inside each JSON (not from the filename), so both
    file-naming conventions are handled correctly.

    Returns (groups, exceptions). Every file that can't be placed, and every
    duplicate (product, tier) pair, is recorded in *exceptions* instead of
    being silently dropped or silently overwritten; the first file seen for
    a given (product, tier) is kept. If strict=True, raises
    StrictGroupingError when *exceptions* is non-empty.

    *config_dir* overrides the class_registry.json location (used by tests
    to prove a 4th material_class needs only a config entry, no code
    change); the default (None) uses config/class_registry.json.
    """
    groups: dict[ProductKey, TierGroup] = {}
    exceptions: list[GroupingException] = []
    folder_class = _FOLDER_CLASS if config_dir is None else config_loader.folder_class_map(config_dir)

    for json_file in sorted(root.rglob("*.json")):
        rel = json_file.relative_to(root)
        parts = rel.parts  # (ClassFolder, supplier, product_id, ..., filename)
        if len(parts) < 4:
            exceptions.append(GroupingException(
                file=str(json_file), reason="bad_path_depth",
                details=f"expected <class>/<supplier>/<product_id>/<file>.json "
                        f"under {root}, got {len(parts)} path part(s): {rel}",
            ))
            continue

        class_folder = parts[0]
        mat_class = folder_class.get(class_folder)
        if mat_class is None:
            exceptions.append(GroupingException(
                file=str(json_file), reason="unknown_class_folder",
                details=f"unrecognised class folder {class_folder!r}",
            ))
            continue

        key = ProductKey(material_class=mat_class, supplier=parts[1], product_id=parts[2])

        try:
            data = json.loads(json_file.read_bytes())
        except (json.JSONDecodeError, OSError) as exc:
            exceptions.append(GroupingException(
                file=str(json_file), reason="invalid_json", details=str(exc),
            ))
            continue

        tier = data.get("tier")
        if tier is None:
            exceptions.append(GroupingException(
                file=str(json_file), reason="missing_tier",
                details="JSON has no 'tier' key",
            ))
            continue
        try:
            tier_int = int(tier)
        except (TypeError, ValueError):
            exceptions.append(GroupingException(
                file=str(json_file), reason="non_integer_tier",
                details=f"tier={tier!r} is not an integer",
            ))
            continue

        if key not in groups:
            groups[key] = TierGroup(key=key)
        existing = groups[key].tiers.get(tier_int)
        if existing is not None:
            exceptions.append(GroupingException(
                file=str(json_file), reason="duplicate_product_tier",
                details=f"{key} tier {tier_int} already has {existing}; "
                        f"keeping {existing}, not overwriting with {json_file}",
            ))
            continue  # keep the first file seen; never silently overwrite

        groups[key].tiers[tier_int] = json_file

    if strict and exceptions:
        raise StrictGroupingError(exceptions)

    return groups, exceptions


# ---------------------------------------------------------------------------
# record_id → ProductKey  (for cross-reference only; not for joining)
# ---------------------------------------------------------------------------

def strip_tier_suffix(record_id: str) -> str:
    """Remove __T1, __T2, __T3 suffixes to get the base record_id."""
    for suffix in ("__T1", "__T2", "__T3"):
        if record_id.endswith(suffix):
            return record_id[: -len(suffix)]
    return record_id
