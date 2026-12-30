"""Merges the shared Claude Code settings from a claude-private clone into settings.json.

Run as `python3 claude_settings_merge.py <clone path> <settings path>`.
"""

import json
import os
import sys
from pathlib import Path

type JSON = dict[str, JSON] | list[JSON] | str | int | float | bool | None

RECORD_FILE_NAME = ".shared-settings-applied.json"
BACKUP_SUFFIX = ".pre-merge"


class SettingsConflictError(Exception):
    """Two shared settings files give one key different values or types."""


def merge_shared_settings(clone_path: Path, settings_path: Path, home_path: Path) -> None:
    """Merges the clone's shared settings into the settings file, keeping its local settings.

    Without the clone's `settings/base.json`, prints a note and leaves the settings file alone.

    Combines `settings/base.json` with every `settings/employers/*.json`, replacing `$HOME` in
    their strings with `home_path`. A shared value overwrites the local one, unless the user changed
    the local one since the last merge and the shared value is still the one that merge applied;
    local keys and array items stay. What a previous merge applied and the shared files no longer hold is removed,
    using a record kept beside the settings file. When anything changes, the previous settings
    are kept beside the file with a `.pre-merge` suffix.

    Raises:
        SettingsConflictError: Two shared files give one key different values or types.
    """
    base_file_path = clone_path / "settings" / "base.json"
    fragment_file_paths = sorted((clone_path / "settings" / "employers").glob("*.json"))
    record_file_path = settings_path.with_name(RECORD_FILE_NAME)

    if not base_file_path.exists():
        print(f"{base_file_path} not found; leaving {settings_path} unchanged", file=sys.stderr)
        return

    layer_by_file_path = {
        file_path: json.loads(file_path.read_text())
        for file_path in [base_file_path, *fragment_file_paths]
    }
    _check_layer_conflicts(layer_by_file_path)
    shared_settings = {
        key: _expand_home(value, home_path)
        for key, value in _combine_layers(list(layer_by_file_path.values())).items()
    }

    local_settings = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    applied_settings = (
        json.loads(record_file_path.read_text()) if record_file_path.exists() else {}
    )

    merged_settings = _overlay_settings(
        _remove_applied_settings(local_settings, applied_settings),
        _remove_locally_overridden_settings(shared_settings, local_settings, applied_settings),
    )

    if merged_settings == local_settings and shared_settings == applied_settings:
        return

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    if settings_path.exists():
        _write_json_atomically(settings_path.with_name(settings_path.name + BACKUP_SUFFIX), local_settings)
    _write_json_atomically(settings_path, merged_settings)
    _write_json_atomically(record_file_path, shared_settings)


# Maps each key path to its value, or to `dict` or `list` for a nested object or an array, so two
# layers can be compared key path by key path.
def _flatten_layer(
    layer: dict[str, JSON], key_path: tuple[str, ...] = ()
) -> dict[tuple[str, ...], JSON | type]:
    value_by_key_path: dict[tuple[str, ...], JSON | type] = {}
    for key, value in layer.items():
        if isinstance(value, dict):
            value_by_key_path[(*key_path, key)] = dict
            value_by_key_path |= _flatten_layer(value, (*key_path, key))
        elif isinstance(value, list):
            value_by_key_path[(*key_path, key)] = list
        else:
            value_by_key_path[(*key_path, key)] = value
    return value_by_key_path


def _check_layer_conflicts(layer_by_file_path: dict[Path, dict[str, JSON]]) -> None:
    flattened_layer_by_file_path = {
        file_path: _flatten_layer(layer) for file_path, layer in layer_by_file_path.items()
    }
    file_paths = list(flattened_layer_by_file_path)

    for later_index, later_file_path in enumerate(file_paths):
        for earlier_file_path in file_paths[:later_index]:
            earlier_layer = flattened_layer_by_file_path[earlier_file_path]
            later_layer = flattened_layer_by_file_path[later_file_path]
            for key_path in earlier_layer.keys() & later_layer.keys():
                earlier_value = earlier_layer[key_path]
                later_value = later_layer[key_path]
                if earlier_value != later_value:
                    raise SettingsConflictError(
                        f"{'.'.join(key_path)} is {_describe(earlier_value)} in {earlier_file_path}"
                        f" but {_describe(later_value)} in {later_file_path}"
                    )


def _describe(value: JSON | type) -> str:
    if value is dict:
        return "an object"
    if value is list:
        return "an array"
    return repr(value)


def _combine_layers(layers: list[dict[str, JSON]]) -> dict[str, JSON]:
    combined_settings: dict[str, JSON] = {}
    for layer in layers:
        # Layers agree on every scalar by now, so overlaying the combined settings onto the next
        # layer only decides array order: the base's items come first.
        combined_settings = _overlay_settings(layer, combined_settings)
    return combined_settings


def _expand_home(value: JSON, home_path: Path) -> JSON:
    if isinstance(value, dict):
        return {key: _expand_home(nested_value, home_path) for key, nested_value in value.items()}
    if isinstance(value, list):
        return [_expand_home(nested_value, home_path) for nested_value in value]
    if isinstance(value, str):
        return value.replace("$HOME", str(home_path))
    return value


# Removes from the settings what the shared settings applied last time, so an entry dropped from
# the shared settings disappears on the next merge. A scalar changed locally since is kept.
def _remove_applied_settings(
    settings: dict[str, JSON], applied_settings: dict[str, JSON]
) -> dict[str, JSON]:
    remaining_settings: dict[str, JSON] = {}
    for key, value in settings.items():
        applied_value = applied_settings.get(key)
        if key not in applied_settings:
            remaining_settings[key] = value
        elif isinstance(value, dict) and isinstance(applied_value, dict):
            if remaining_object := _remove_applied_settings(value, applied_value):
                remaining_settings[key] = remaining_object
        elif isinstance(value, list) and isinstance(applied_value, list):
            if remaining_items := [item for item in value if item not in applied_value]:
                remaining_settings[key] = remaining_items
        elif value != applied_value:
            remaining_settings[key] = value
    return remaining_settings


# Removes from the shared settings each scalar the user changed locally since the last merge,
# while the shared value stayed the same, so the local change wins until the shared value changes.
def _remove_locally_overridden_settings(
    shared_settings: dict[str, JSON], local_settings: dict[str, JSON], applied_settings: dict[str, JSON]
) -> dict[str, JSON]:
    remaining_settings: dict[str, JSON] = {}
    for key, shared_value in shared_settings.items():
        local_value = local_settings.get(key)
        applied_value = applied_settings.get(key)
        if isinstance(shared_value, dict) and isinstance(local_value, dict) and isinstance(applied_value, dict):
            remaining_settings[key] = _remove_locally_overridden_settings(shared_value, local_value, applied_value)
        elif (
            not isinstance(shared_value, (dict, list))
            and key in local_settings
            and key in applied_settings
            and shared_value == applied_value
            and local_value != applied_value
        ):
            continue
        else:
            remaining_settings[key] = shared_value
    return remaining_settings


def _overlay_settings(settings: dict[str, JSON], overlay_settings: dict[str, JSON]) -> dict[str, JSON]:
    merged_settings = dict(settings)
    for key, overlay_value in overlay_settings.items():
        value = settings.get(key)
        if isinstance(value, dict) and isinstance(overlay_value, dict):
            merged_settings[key] = _overlay_settings(value, overlay_value)
        elif isinstance(value, list) and isinstance(overlay_value, list):
            merged_settings[key] = overlay_value + [item for item in value if item not in overlay_value]
        else:
            merged_settings[key] = overlay_value
    return merged_settings


def _write_json_atomically(file_path: Path, settings: dict[str, JSON]) -> None:
    temporary_file_path = file_path.with_name(file_path.name + ".tmp")
    temporary_file_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    os.replace(temporary_file_path, file_path)


if __name__ == "__main__":
    merge_shared_settings(Path(sys.argv[1]), Path(sys.argv[2]), Path.home())
