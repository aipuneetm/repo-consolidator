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
        "script.rb": "print('not in extension list')",
        "web/app.TSX": "export const App = () => null;",
        "web/.env": "API_URL=http://localhost",
        "legacy/PAYROLL.cbl": "IDENTIFICATION DIVISION.",
        "scripts/deploy.sh": "#!/bin/sh\necho deploy",
    }
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_bytes(content.encode("utf-8"))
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
        "legacy/PAYROLL.cbl",
        "notes.TXT",
        "pom.xml",
        "scripts/deploy.sh",
        "src/main/java/com/acme/App.java",
        "src/main/resources/application.YML",
        "web/.env",
        "web/app.TSX",
    ]


def test_pack_repo_output(tmp_path):
    repo = make_repo(tmp_path / "svc")
    when = datetime(2026, 12, 13, 17, 30, 5)
    result = packer.pack_repo(repo, "PAY", "svc", settings_for(tmp_path), commit="abc123 (2026-12-01)", now=when)
    assert result.ok, result.message
    assert result.file_count == 9
    assert result.line_count == 11
    assert result.skipped == [("svc/binary.json", "binary file")]
    out = tmp_path / "packed" / "PAY" / "svc-all-20261213-173005.txt"
    assert result.output_file == str(out)
    text = out.read_text(encoding="utf-8")
    assert "# PACKED REPOSITORY: PAY/svc" in text
    assert "Commit: abc123 (2026-12-01)" in text
    assert "Files: 9   Lines: 11" in text
    assert "FILE: svc/src/main/java/com/acme/App.java   (1 lines)\n" + "=" * 80 + "\nclass App {}\n" in text
    assert "END OF FILE: svc/src/main/java/com/acme/App.java" in text
    assert "class App {}\r" not in text  # line endings normalised
    assert "\ufeff" not in text  # BOM removed
    assert "café" in text  # cp1252 file still readable
    assert "should be skipped" not in text
    assert "<skipped/>" not in text
    assert "not in extension list" not in text
    # every file's CONTENT is in the pack, right after its own header
    for path, content in [("svc/pom.xml", "<project/>"), ("svc/README.md", "# Readme"),
                          ("svc/src/main/resources/application.YML", "server:\n  port: 8080")]:
        block = text.split(f"FILE: {path}   (")[1].split(f"END OF FILE: {path}")[0]
        assert content in block, path
    # contents come first; the list of file names is at the very end
    first_file = text.index("FILE: svc/")
    file_list = text.index("# LIST OF PACKED FILES (9)")
    assert first_file < 1000
    assert file_list > text.rindex("END OF FILE:")
    listed = text[file_list:].split(packer.BANNER + "\n")[1].splitlines()
    assert "API_URL=http://localhost" in text and "IDENTIFICATION DIVISION." in text
    assert listed == ["svc/README.md", "svc/legacy/PAYROLL.cbl", "svc/notes.TXT", "svc/pom.xml", "svc/scripts/deploy.sh",
                      "svc/src/main/java/com/acme/App.java", "svc/src/main/resources/application.YML", "svc/web/.env", "svc/web/app.TSX"]


def test_pack_missing_folder(tmp_path):
    result = packer.pack_repo(tmp_path / "nope", "PAY", "nope", settings_for(tmp_path))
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


def test_big_repo_contents_come_before_names(tmp_path):
    """A repo with many files: code must start right after the short header."""
    repo = tmp_path / "big"
    for i in range(2000):
        p = repo / "src" / f"pkg{i % 50}" / f"C{i}.java"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(f"public class C{i} {{\n    int v = {i};\n}}\n".encode())
    result = packer.pack_repo(repo, "PAY", "big", settings_for(tmp_path))
    assert result.ok and result.file_count == 2000 and result.line_count == 6000
    text = open(result.output_file, encoding="utf-8").read()
    head = text[:2000]
    assert "public class C" in head  # real code within the first 2 KB
    assert text.count("public class C") == 2000
    assert text.count("int v = ") == 2000


def test_utf16_file_is_read_not_skipped(tmp_path):
    repo = tmp_path / "svc"
    repo.mkdir()
    (repo / "schema.sql").write_bytes("CREATE TABLE t (id INT);\r\n".encode("utf-16"))
    result = packer.pack_repo(repo, "PAY", "svc", settings_for(tmp_path))
    assert result.ok and not result.skipped
    assert "CREATE TABLE t (id INT);\n" in open(result.output_file, encoding="utf-8").read()


def test_all_empty_files_is_reported_as_failure(tmp_path):
    repo = tmp_path / "svc"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "A.java").write_bytes(b"")
    (repo / "pom.xml").write_bytes(b"")
    result = packer.pack_repo(repo, "PAY", "svc", settings_for(tmp_path))
    assert not result.ok
    assert "every file in the clone is empty" in result.message
    assert "(this file is empty)" in open(result.output_file, encoding="utf-8").read()


def test_count_lines():
    assert packer.count_lines("") == 0
    assert packer.count_lines("a") == 1
    assert packer.count_lines("a\nb\n") == 2


def test_repack_replaces_only_this_repos_old_packs(tmp_path):
    repo = make_repo(tmp_path / "svc")
    packed = tmp_path / "packed" / "PAY"
    packed.mkdir(parents=True)
    others = ["svc-api-all-20261201-090000.txt", "my-svc-all-20261201-090000.txt",
              "svc-all-notes.txt", "svc-all-20261201-090000.txt.bak", "other.txt"]
    for name in others + ["svc-all-20261201-090000.txt", "svc-all-20261210-120000.txt"]:
        (packed / name).write_text("old")
    result = packer.pack_repo(repo, "PAY", "svc", settings_for(tmp_path),
                              now=datetime(2026, 12, 14, 8, 0, 0))
    assert result.ok and "replaced 2 older pack(s)" in result.message
    assert sorted(p.name for p in packed.iterdir()) == sorted(others + ["svc-all-20261214-080000.txt"])


def test_repack_keeps_old_packs_when_setting_off(tmp_path):
    repo = make_repo(tmp_path / "svc")
    s = dict(settings_for(tmp_path), replace_old_packs=False)
    packer.pack_repo(repo, "PAY", "svc", s, now=datetime(2026, 12, 13, 8, 0, 0))
    packer.pack_repo(repo, "PAY", "svc", s, now=datetime(2026, 12, 14, 8, 0, 0))
    assert len(packer.find_packs(tmp_path / "packed" / "PAY", "svc")) == 2


def test_failed_pack_keeps_old_pack(tmp_path):
    packed = tmp_path / "packed" / "PAY"
    packed.mkdir(parents=True)
    (packed / "svc-all-20261201-090000.txt").write_text("good old pack")
    repo = tmp_path / "svc"
    repo.mkdir()
    (repo / "A.java").write_bytes(b"")  # empty clone -> pack reports failure
    result = packer.pack_repo(repo, "PAY", "svc", settings_for(tmp_path))
    assert not result.ok
    assert (packed / "svc-all-20261201-090000.txt").read_text() == "good old pack"


def test_packs_go_to_project_folder_and_never_replace_other_projects(tmp_path):
    """Same repo name in two projects: each gets its own folder and its own pack."""
    repo = make_repo(tmp_path / "svc")
    s = settings_for(tmp_path)
    a = packer.pack_repo(repo, "PAY", "svc", s, now=datetime(2026, 12, 14, 8, 0, 0))
    b = packer.pack_repo(repo, "CORE", "svc", s, now=datetime(2026, 12, 14, 9, 0, 0))
    assert a.output_file == str(tmp_path / "packed" / "PAY" / "svc-all-20261214-080000.txt")
    assert b.output_file == str(tmp_path / "packed" / "CORE" / "svc-all-20261214-090000.txt")
    assert "replaced" not in b.message
    assert (tmp_path / "packed" / "PAY" / "svc-all-20261214-080000.txt").exists()
    assert "# PACKED REPOSITORY: CORE/svc" in open(b.output_file, encoding="utf-8").read()


def test_default_extensions_list():
    """The prefilled list for the normal pack (as asked for, in this order)."""
    wanted = ("java xml yml yaml properties json md txt adoc vm conf cfg sql xsd wsdl gradle kts "
              "jsp py js ts sh groovy ini env csv kt ftl jrxml tsx cbl rpg").split()
    assert DEFAULT_SETTINGS["extensions"] == ["." + w for w in wanted]


def test_file_extension():
    assert packer.file_extension("App.JAVA") == ".java"
    assert packer.file_extension(".env") == ".env"
    assert packer.file_extension(".env.local") == ".local"
    assert packer.file_extension("Makefile") == ""
