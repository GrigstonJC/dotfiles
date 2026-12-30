import json
from pathlib import Path

import pytest

from claude_settings_merge import (
    RECORD_FILE_NAME,
    SettingsConflictError,
    merge_shared_settings,
)

HOME_PATH = Path("/home/someone")


def build_clone(
    clone_path: Path, base: dict[str, object], fragment_by_name: dict[str, dict[str, object]] | None = None
) -> Path:
    (clone_path / "settings" / "employers").mkdir(parents=True)
    (clone_path / "settings" / "base.json").write_text(json.dumps(base))
    for name, fragment in (fragment_by_name or {}).items():
        (clone_path / "settings" / "employers" / f"{name}.json").write_text(json.dumps(fragment))
    return clone_path


def read_json(file_path: Path) -> dict[str, object]:
    return json.loads(file_path.read_text())


class TestMergeSharedSettings:
    def test_leaves_settings_unchanged_without_a_base_file(self, tmp_path: Path):
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"theme": "dark"}')
        expected_settings = {"theme": "dark"}
        merge_shared_settings(tmp_path / "missing-clone", settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_reports_a_missing_base_file(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
        settings_path = tmp_path / "settings.json"
        expected_message = (
            f"{tmp_path / 'missing-clone' / 'settings' / 'base.json'} not found;"
            f" leaving {settings_path} unchanged\n"
        )
        merge_shared_settings(tmp_path / "missing-clone", settings_path, HOME_PATH)
        assert capsys.readouterr().err == expected_message

    def test_writes_the_base_when_there_are_no_local_settings(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "settings.json"
        expected_settings = {"model": "opus"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_creates_the_settings_directory_when_it_is_missing(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "missing" / "settings.json"
        expected_settings = {"model": "opus"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_combines_a_fragment_with_the_base(self, tmp_path: Path):
        clone_path = build_clone(
            tmp_path / "clone",
            {"enabledPlugins": {"a@m": True}, "permissions": {"deny": ["x"]}},
            {"work": {"enabledPlugins": {"b@m": True}, "permissions": {"deny": ["y"]}}},
        )
        settings_path = tmp_path / "settings.json"
        expected_settings = {
            "enabledPlugins": {"a@m": True, "b@m": True},
            "permissions": {"deny": ["x", "y"]},
        }
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_expands_home_in_shared_strings(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"statusLine": {"command": "bash $HOME/s.sh"}})
        settings_path = tmp_path / "settings.json"
        expected_settings = {"statusLine": {"command": "bash /home/someone/s.sh"}}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_overwrites_a_local_scalar_with_the_shared_scalar(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"env": {"MODEL": "new"}})
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"env": {"MODEL": "old"}}')
        expected_settings = {"env": {"MODEL": "new"}}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_keeps_a_local_key_the_base_lacks(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"theme": "dark"}')
        expected_settings = {"theme": "dark", "model": "opus"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_keeps_a_local_array_item_the_base_lacks(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"hooks": {"SessionStart": [{"command": "pull"}]}})
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"hooks": {"SessionStart": [{"command": "herdr"}]}}')
        expected_settings = {"hooks": {"SessionStart": [{"command": "pull"}, {"command": "herdr"}]}}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_removes_an_array_item_dropped_from_the_base_since_the_last_merge(self, tmp_path: Path):
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"permissions": {"deny": ["local"]}}')
        merge_shared_settings(
            build_clone(tmp_path / "first", {"permissions": {"deny": ["x", "y"]}}), settings_path, HOME_PATH
        )
        expected_settings = {"permissions": {"deny": ["x", "local"]}}
        merge_shared_settings(
            build_clone(tmp_path / "second", {"permissions": {"deny": ["x"]}}), settings_path, HOME_PATH
        )
        assert read_json(settings_path) == expected_settings

    def test_removes_a_key_dropped_from_the_base_since_the_last_merge(self, tmp_path: Path):
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"enabledPlugins": {"local@m": true}}')
        merge_shared_settings(
            build_clone(tmp_path / "first", {"enabledPlugins": {"a@m": True, "b@m": True}}),
            settings_path,
            HOME_PATH,
        )
        expected_settings = {"enabledPlugins": {"local@m": True, "a@m": True}}
        merge_shared_settings(
            build_clone(tmp_path / "second", {"enabledPlugins": {"a@m": True}}), settings_path, HOME_PATH
        )
        assert read_json(settings_path) == expected_settings

    def test_removes_the_settings_of_a_fragment_deleted_since_the_last_merge(self, tmp_path: Path):
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(
            build_clone(tmp_path / "first", {"model": "opus"}, {"work": {"enabledPlugins": {"w@m": True}}}),
            settings_path,
            HOME_PATH,
        )
        expected_settings = {"model": "opus"}
        merge_shared_settings(build_clone(tmp_path / "second", {"model": "opus"}), settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_keeps_a_scalar_changed_locally_after_the_base_drops_it(self, tmp_path: Path):
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(build_clone(tmp_path / "first", {"model": "opus"}), settings_path, HOME_PATH)
        settings_path.write_text('{"model": "sonnet"}')
        expected_settings = {"model": "sonnet"}
        merge_shared_settings(build_clone(tmp_path / "second", {}), settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_keeps_a_scalar_changed_locally_since_the_last_merge(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        settings_path.write_text('{"model": "sonnet"}')
        expected_settings = {"model": "sonnet"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_keeps_a_nested_scalar_changed_locally_since_the_last_merge(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"env": {"MODEL": "opus", "REGION": "east"}})
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        settings_path.write_text('{"env": {"MODEL": "sonnet", "REGION": "east"}}')
        expected_settings = {"env": {"MODEL": "sonnet", "REGION": "east"}}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_applies_a_shared_scalar_changed_since_the_last_merge_over_a_local_change(self, tmp_path: Path):
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(build_clone(tmp_path / "first", {"model": "opus"}), settings_path, HOME_PATH)
        settings_path.write_text('{"model": "sonnet"}')
        expected_settings = {"model": "haiku"}
        merge_shared_settings(build_clone(tmp_path / "second", {"model": "haiku"}), settings_path, HOME_PATH)
        assert read_json(settings_path) == expected_settings

    def test_records_the_shared_value_when_a_local_change_is_kept(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        settings_path.write_text('{"model": "sonnet"}')
        expected_record = {"model": "opus"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(tmp_path / RECORD_FILE_NAME) == expected_record

    def test_records_the_shared_settings_it_applied(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"}, {"work": {"theme": "dark"}})
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"effortLevel": "high"}')
        expected_record = {"model": "opus", "theme": "dark"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(tmp_path / RECORD_FILE_NAME) == expected_record

    def test_backs_up_the_local_settings_it_replaces(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"model": "sonnet"}')
        expected_backup = {"model": "sonnet"}
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert read_json(tmp_path / "settings.json.pre-merge") == expected_backup

    def test_second_merge_leaves_the_settings_unchanged(self, tmp_path: Path):
        clone_path = build_clone(
            tmp_path / "clone", {"model": "opus", "hooks": {"SessionStart": [{"command": "pull"}]}}
        )
        settings_path = tmp_path / "settings.json"
        settings_path.write_text('{"theme": "dark", "hooks": {"SessionStart": [{"command": "herdr"}]}}')
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        expected_contents = settings_path.read_text()
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert settings_path.read_text() == expected_contents

    def test_second_merge_that_changes_nothing_writes_no_backup(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"model": "opus"})
        settings_path = tmp_path / "settings.json"
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        merge_shared_settings(clone_path, settings_path, HOME_PATH)
        assert "settings.json.pre-merge" not in {path.name for path in tmp_path.iterdir()}

    def test_rejects_two_layers_that_set_one_key_to_different_scalars(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"env": {"MODEL": "a"}}, {"work": {"env": {"MODEL": "b"}}})
        with pytest.raises(SettingsConflictError, match=r"env\.MODEL is 'a' in .*base\.json but 'b' in .*work\.json"):
            merge_shared_settings(clone_path, tmp_path / "settings.json", HOME_PATH)

    def test_rejects_two_layers_that_set_one_key_to_different_types(self, tmp_path: Path):
        clone_path = build_clone(tmp_path / "clone", {"env": {"MODEL": "a"}}, {"work": {"env": "b"}})
        with pytest.raises(SettingsConflictError, match=r"env is an object in .*base\.json but 'b' in .*work\.json"):
            merge_shared_settings(clone_path, tmp_path / "settings.json", HOME_PATH)
