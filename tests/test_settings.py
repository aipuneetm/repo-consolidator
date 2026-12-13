import json

from consolidator import settings as s


def test_load_creates_file_with_defaults(settings_file):
    loaded = s.load_settings()
    assert settings_file.exists()
    assert loaded["branch"] == "master"
    assert ".java" in loaded["extensions"] and ".kts" in loaded["extensions"]
    assert "target" in loaded["excluded_dirs"] and ".git" in loaded["excluded_dirs"]


def test_missing_keys_filled_and_unknown_dropped(settings_file):
    settings_file.write_text(json.dumps({"branch": "main", "junk": 1}), encoding="utf-8")
    loaded = s.load_settings()
    assert loaded["branch"] == "main"
    assert "junk" not in loaded
    assert loaded["packed_folder"] == s.DEFAULT_SETTINGS["packed_folder"]


def test_parse_list_and_normalize():
    assert s.parse_list("a\n b ,c\n\na") == ["a", "b", "c"]
    assert s.normalize_extensions(["JAVA", ".Xml", "", "java"]) == [".java", ".xml"]
