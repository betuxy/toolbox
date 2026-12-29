"""Merge and normalize filters for the betuxy.toolbox.vector role.

vector_merge_by_name
    Merges layered lists of objects (``<var>_default``, ``<var>``,
    ``<var>_additional``) by their ``name`` field: later layers are merged
    recursively into earlier entries with the same name (dicts merge, lists and
    scalars are replaced), new names are appended. Order of first appearance
    is kept.

vector_resolve_presets
    Turns the merged preset list into the list of active, fully resolved
    presets: built-in definitions overlaid with the inventory entry, custom
    presets validated, disabled presets removed.
"""

import copy
import re

from ansible.errors import AnsibleFilterError

NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")

# Keys an inventory preset entry may carry.
PRESET_KEYS = {
    "name",
    "enabled",
    "description",
    "groups",
    "containers",
    "journald_skip",
    "sources",
    "vrl",
    "drop_on_abort",
    "transform",
}


def _deep_merge(base, override):
    """Return base merged with override: dicts recursively, everything else replaced."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _check_name(entry, where):
    if not isinstance(entry, dict):
        raise AnsibleFilterError(f"{where}: every entry must be a dict, got {entry!r}")
    name = entry.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise AnsibleFilterError(
            f"{where}: entry needs a 'name' matching {NAME_RE.pattern}, got {entry!r}"
        )
    return name


def vector_merge_by_name(layers, what="list"):
    """Merge a list of layers (each a list of dicts with 'name') by name."""
    if not isinstance(layers, list):
        raise AnsibleFilterError(f"{what}: expected a list of layers, got {layers!r}")
    merged = {}
    for index, layer in enumerate(layers):
        if layer is None:
            continue
        if not isinstance(layer, list):
            raise AnsibleFilterError(
                f"{what}: layer {index} must be a list of objects, got {layer!r}"
            )
        for entry in layer:
            name = _check_name(entry, what)
            merged[name] = _deep_merge(merged.get(name, {}), entry)
    return list(merged.values())


def vector_resolve_presets(presets, builtins):
    """Resolve merged inventory presets against the built-in definitions."""
    if not isinstance(builtins, dict):
        raise AnsibleFilterError("vector_resolve_presets: builtins must be a dict")
    resolved = []
    for entry in presets:
        name = _check_name(entry, "vector_presets")
        unknown = set(entry) - PRESET_KEYS
        if unknown:
            raise AnsibleFilterError(
                f"vector_presets[{name}]: unknown keys {sorted(unknown)} "
                f"(allowed: {sorted(PRESET_KEYS)})"
            )
        enabled = entry.get("enabled", True)
        if not isinstance(enabled, bool):
            raise AnsibleFilterError(
                f"vector_presets[{name}]: 'enabled' must be true or false, got {enabled!r}"
            )
        if not enabled:
            continue

        if name in builtins:
            if "vrl" in entry:
                raise AnsibleFilterError(
                    f"vector_presets[{name}]: the VRL of a built-in preset cannot be "
                    "replaced from the inventory - change it in the role, or define a "
                    "custom preset with another name"
                )
            preset = _deep_merge(builtins[name], entry)
            preset["builtin"] = True
        else:
            preset = copy.deepcopy(entry)
            preset["builtin"] = False
            if not isinstance(preset.get("vrl"), str) or not preset["vrl"].strip():
                raise AnsibleFilterError(
                    f"vector_presets[{name}]: not a built-in preset, so it needs 'vrl' "
                    f"(built-in presets: {sorted(builtins)})"
                )

        sources = preset.get("sources")
        if not isinstance(sources, dict) or not sources:
            raise AnsibleFilterError(
                f"vector_presets[{name}]: 'sources' must be a non-empty dict"
            )
        bad = [s for s in sources if not isinstance(s, str) or not NAME_RE.match(s)]
        if bad:
            raise AnsibleFilterError(
                f"vector_presets[{name}]: invalid source names {bad} "
                f"(must match {NAME_RE.pattern})"
            )
        for key in ("groups", "containers", "journald_skip"):
            if not isinstance(preset.get(key, []), list):
                raise AnsibleFilterError(
                    f"vector_presets[{name}]: '{key}' must be a list"
                )
        if not isinstance(preset.get("transform", {}), dict):
            raise AnsibleFilterError(
                f"vector_presets[{name}]: 'transform' must be a dict"
            )
        preset.pop("enabled", None)
        resolved.append(preset)
    return resolved


class FilterModule:
    def filters(self):
        return {
            "vector_merge_by_name": vector_merge_by_name,
            "vector_resolve_presets": vector_resolve_presets,
        }
