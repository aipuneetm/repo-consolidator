from datetime import datetime

from consolidator import packer
from consolidator.settings import DEFAULT_SETTINGS


def make_repo(root):
    files = {
        "pom.xml": "<project/>",
        "src/main/java/com/acme/App.java": "class App {}\r\n",
        "src/main/resources/application.YML": "server:\n  port: 8080",
        "README.md": "\ufeff# Readme",
        "notes.TXT": "caf\xe9".encode("cp1252"),  # not UTF-8
        "target/classes/App.class": b"\xca\xfe\xba\xbe",
        "target/generated.java": "should be skipped",
        "node_modules/x/package.json": "{}",
        "Build/out.xml": "<skipped/>",  # excluded dir, different case
        "lib/data.bin": b"\x00\x01",
        "binary.json": b"{\x00}",  # right extension but binary
        "script.py": "print('not in extension list')",
    }
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding="utf-8", newline="")
    return root


def settings_for(tmp_path):
    s = dict(DEFAULT_SETTINGS)
    s["packed_folder"] = str(tmp_path / "packed")
    return s


def test_collect_files_filters_extensions_and_excluded_dirs(tmp_path):
    repo = make_repo(tmp_path / "svc")
    files = packer.collect_files(repo, DEFAULT_SETTINGS["extensions"], DEFAULT_SETTINGS["excluded_dirs"])
    assert files == [
        "README.md",
        "binary.json",
        "notes.TXT",
        "pom.xml",
        "src/main/java/com/acme/App.java",
        "src/main/resources/application.YML",
    ]


def test_pack_repo_output(tmp_path):
    repo = make_repo(tmp_path / "svc")
    when = datetime(2026, 12, 13, 17, 30, 5)
    result = packer.pack_repo(repo, "PAY/svc", "svc", settings_for(tmp_path), commit="abc123 (2026-12-01)", now=when)
    assert result.ok, result.message
    assert result.file_count == 5
    assert result.skipped == [("svc/binary.json", "binary file")]
    out = tmp_path / "packed" / "svc-all-20261213-173005.txt"
    assert result.output_file == str(out)
    text = out.read_text(encoding="utf-8")
    assert "# PACKED REPOSITORY: PAY/svc" in text
    assert "Commit: abc123 (2026-12-01)" in text
    assert "Files: 5" in text
    assert "FILE: svc/src/main/java/com/acme/App.java\n" + "=" * 80 + "\nclass App {}\n" in text
    assert "END OF FILE: svc/src/main/java/com/acme/App.java" in text
    assert "class App {}\r" not in text  # line endings normalised
    assert "\ufeff" not in text  # BOM removed
    assert "café" in text  # cp1252 file still readable
    assert "should be skipped" not in text
    assert "<skipped/>" not in text
    assert "not in extension list" not in text
    # table of contents lists every packed file
    toc = text.split("TABLE OF CONTENTS\n")[1].split("\n\n")[0].splitlines()
    assert toc == ["svc/README.md", "svc/notes.TXT", "svc/pom.xml",
                   "svc/src/main/java/com/acme/App.java", "svc/src/main/resources/application.YML"]


def test_pack_missing_folder(tmp_path):
    result = packer.pack_repo(tmp_path / "nope", "PAY/nope", "nope", settings_for(tmp_path))
    assert not result.ok


def test_find_latest_pack(tmp_path):
    folder = tmp_path / "packed"
    folder.mkdir()
    for name in ["svc-all-20261201-090000.txt", "svc-all-20261213-170000.txt",
                 "svc-api-all-20261231-000000.txt", "svc-all-bad.txt"]:
        (folder / name).write_text("x")
    path, when = packer.find_latest_pack(folder, "svc")
    assert path.name == "svc-all-20261213-170000.txt"
    assert when == datetime(2026, 12, 13, 17, 0, 0)
    assert packer.find_latest_pack(folder, "other") is None
    assert packer.find_latest_pack(tmp_path / "missing", "svc") is None


def test_file_name_is_windows_safe():
    name = packer.packed_file_name("svc", datetime(2026, 1, 2, 3, 4, 5))
    assert name == "svc-all-20260102-030405.txt"
    assert not any(c in name for c in '<>:"/\\|?*')


def test_windows_long_path(monkeypatch):
    assert packer.windows_long_path("/a/b") == "/a/b" or packer.os.name == "nt"
    monkeypatch.setattr(packer.os, "name", "nt")
    monkeypatch.setattr(packer.os.path, "abspath", lambda p: p)
    assert packer.windows_long_path(r"C:\repos\x") == "\\\\?\\C:\\repos\\x"
    assert packer.windows_long_path("\\\\?\\C:\\x") == "\\\\?\\C:\\x"
    assert packer.windows_long_path(r"\\server\share\x") == "\\\\?\\UNC\\server\\share\\x"
