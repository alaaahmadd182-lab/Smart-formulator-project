"""
Config loader for Pipeline B (analysis/association_mining/config/).

Centralises every JSON config file so values that used to be hardcoded in
multiple .py files (class registry, wide-table property selection, element
list, package-type keywords, SAE grade vocabulary) live in one place and are
loaded the same way everywhere. A missing or malformed config file raises
ConfigError with a message naming the file and the problem -- callers should
not have to guess why a dict came back empty.

Two files (sae_grader.py's J300 bands, association_miner.py's TBN
thresholds) are deliberately NOT loaded through here: those modules
implement Phase 2 methodology and are off-limits pending the teammate's
agreement (see CLAUDE.md / task instructions, 2026-11-30 decision). Their
config files (sae_grades.json's 'j300_ht_bands_reference_only',
tbn_bands.json) exist for documentation and drift-checking only.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

DEFAULT_CONFIG_DIR = pathlib.Path(__file__).resolve().parent / "config"


class ConfigError(RuntimeError):
    """Raised when a config file is missing, unreadable, or malformed."""


def _load_json(config_dir: pathlib.Path, name: str) -> dict[str, Any]:
    path = config_dir / name
    if not path.is_file():
        raise ConfigError(f"Missing config file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Cannot read config file {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Malformed JSON in config file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Config file {path} must contain a JSON object, got {type(data).__name__}")
    return data


def _resolve_dir(config_dir: pathlib.Path | str | None) -> pathlib.Path:
    return pathlib.Path(config_dir) if config_dir is not None else DEFAULT_CONFIG_DIR


# ---------------------------------------------------------------------------
# class_registry.json
# ---------------------------------------------------------------------------

def load_class_registry(config_dir: pathlib.Path | str | None = None) -> dict[str, Any]:
    """Return {material_class: {folder, tier_scheme, tiers: {...}, ...}}."""
    data = _load_json(_resolve_dir(config_dir), "class_registry.json")
    for mat_class, entry in data.items():
        if mat_class.startswith("_"):
            continue
        if not isinstance(entry, dict) or "folder" not in entry:
            raise ConfigError(
                f"class_registry.json entry {mat_class!r} is missing required key 'folder'"
            )
    return {k: v for k, v in data.items() if not k.startswith("_")}


def class_folder_map(config_dir: pathlib.Path | str | None = None) -> dict[str, str]:
    """Return {material_class: folder_name}."""
    registry = load_class_registry(config_dir)
    return {mat_class: entry["folder"] for mat_class, entry in registry.items()}


def folder_class_map(config_dir: pathlib.Path | str | None = None) -> dict[str, str]:
    """Return {folder_name: material_class} (inverse of class_folder_map)."""
    return {folder: mat_class for mat_class, folder in class_folder_map(config_dir).items()}


# ---------------------------------------------------------------------------
# properties.json
# ---------------------------------------------------------------------------

def load_properties(config_dir: pathlib.Path | str | None = None) -> dict[str, list[dict]]:
    """Return {material_class: [property_spec, ...]} for the wide-table mapping."""
    data = _load_json(_resolve_dir(config_dir), "properties.json")
    out: dict[str, list[dict]] = {}
    for mat_class, specs in data.items():
        if mat_class.startswith("_"):
            continue
        if not isinstance(specs, list):
            raise ConfigError(
                f"properties.json entry {mat_class!r} must be a list of property specs"
            )
        for spec in specs:
            for required in ("prefix", "tier", "field_path", "kind"):
                if required not in spec:
                    raise ConfigError(
                        f"properties.json: {mat_class!r} property spec {spec!r} "
                        f"is missing required key {required!r}"
                    )
        out[mat_class] = specs
    return out


# ---------------------------------------------------------------------------
# elements.json
# ---------------------------------------------------------------------------

def load_elements(config_dir: pathlib.Path | str | None = None) -> dict[str, Any]:
    """Return {material_class: {tier, field_path, elements: [...]}}."""
    data = _load_json(_resolve_dir(config_dir), "elements.json")
    return {k: v for k, v in data.items() if not k.startswith("_")}


def element_list(material_class: str, config_dir: pathlib.Path | str | None = None) -> list[str]:
    entries = load_elements(config_dir)
    if material_class not in entries:
        raise ConfigError(f"elements.json has no entry for material_class {material_class!r}")
    elements = entries[material_class].get("elements")
    if not isinstance(elements, list) or not elements:
        raise ConfigError(f"elements.json entry {material_class!r} has no non-empty 'elements' list")
    return elements


# ---------------------------------------------------------------------------
# package_types.json
# ---------------------------------------------------------------------------

def load_package_types(config_dir: pathlib.Path | str | None = None) -> dict[str, Any]:
    """Return {categories: [...], keywords: {category: [kw, ...]}, ...}."""
    data = _load_json(_resolve_dir(config_dir), "package_types.json")
    if "categories" not in data or "keywords" not in data:
        raise ConfigError("package_types.json must have 'categories' and 'keywords' keys")
    return data


# ---------------------------------------------------------------------------
# sae_grades.json
# ---------------------------------------------------------------------------

def load_sae_grades(config_dir: pathlib.Path | str | None = None) -> dict[str, Any]:
    """Return {normalizer_overrides, observed_canonical_grades, j300_ht_bands_reference_only}."""
    data = _load_json(_resolve_dir(config_dir), "sae_grades.json")
    for required in ("normalizer_overrides", "observed_canonical_grades"):
        if required not in data:
            raise ConfigError(f"sae_grades.json is missing required key {required!r}")
    return data


# ---------------------------------------------------------------------------
# tbn_bands.json (reference only -- not wired into association_miner.py)
# ---------------------------------------------------------------------------

def load_tbn_bands(config_dir: pathlib.Path | str | None = None) -> dict[str, Any]:
    data = _load_json(_resolve_dir(config_dir), "tbn_bands.json")
    for required in ("tbn_low_max", "tbn_high_min"):
        if required not in data:
            raise ConfigError(f"tbn_bands.json is missing required key {required!r}")
    return data
