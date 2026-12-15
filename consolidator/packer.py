"""
Packing: put all relevant source files of one repo into a single .txt file.

Output file:  <packed_folder>/<PROJECT>/<repo>-all-<YYYYMMDD-HHMMSS>.txt
(the same PROJECT sub-folder layout as the clone folder)

Layout of the packed file (plain text, easy for an LLM to read):

    ################################################################################
    # PACKED REPOSITORY: PAY/payment-service
    # Branch: master   Commit: a1b2c3d (2026-12-01)
    # Packed at: 2026-12-13 17:30:05   Files: 42   Lines: 5120
    # Every file below starts with a "FILE: <full path>" header line and ends
    # with an "END OF FILE: <full path>" line. Paths start with the repo name.
    # A list of all packed files is at the very end of this file.
    ################################################################################

    ================================================================================
    FILE: payment-service/pom.xml   (35 lines)
    ================================================================================
    <file content>
    ======================== END OF FILE: payment-service/pom.xml ========================

    ...more files...

    ################################################################################
    # LIST OF PACKED FILES (42)
    ################################################################################
    payment-service/pom.xml
    ...

The file contents come first and the list of file names comes last on purpose:
some AI tools only read the start of a large file, and for a big repo a list of
thousands of names at the top would fill that space with names instead of code.

Paths always use forward slashes '/', also on Windows, so the folder
hierarchy reads the same for everyone.

Which files are packed:
    * extension (lower case) is in settings["extensions"]
    * no folder on the way is in settings["excluded_dirs"]
    * the file is text (files containing NUL bytes are treated as binary and skipped)

The work is split into small steps (collect_files -> render_file_block ->
write) so that splitting large repos into several parts can be added later
without changing the rest.
"""

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

SEPARATOR = "=" * 80
BANNER = "#" * 80
TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"  # no ':' so the name is valid on Windows


@dataclass
class PackResult:
    ok: bool
    message: str
    output_file: str = ""
    file_count: int = 0
    skipped: list = field(default_factory=list)  # (path, reason)
    line_count: int = 0


def windows_long_path(path):
    """On Windows, prefix absolute paths with \\\\?\\ so files deeper than
    260 characters can still be opened. Does nothing on other systems."""
    path = str(path)
    if os.name == "nt" and not path.startswith("\\\\?\\"):
        path = os.path.abspath(path)
        if path.startswith("\\\\"):  # network share \\server\share
            return "\\\\?\\UNC\\" + path[2:]
        return "\\\\?\\" + path
    return path


def file_extension(name):
    """Lower-case extension of a file name, with the dot: 'App.JAVA' -> '.java'.

    A file whose whole name is an extension, such as '.env', counts as that
    extension ('.env'), so it can be packed by listing '.env'.
    """
    ext = os.path.splitext(name)[1]
    if not ext and name.startswith(".") and name.count(".") == 1:
        ext = name
    return ext.lower()


def collect_files(repo_dir, extensions, excluded_dirs):
    """Return the relative paths (with '/') of all files to pack, sorted."""
    repo_dir = Path(repo_dir)
    extensions = {e.lower() for e in extensions}
    excluded = {d.lower() for d in excluded_dirs}
    found = []
    for root, dirs, files in os.walk(windows_long_path(repo_dir)):
        # Remove excluded folders in place so os.walk does not enter them.
        dirs[:] = sorted(d for d in dirs if d.lower() not in excluded)
        rel_root = os.path.relpath(root, windows_long_path(repo_dir))
        for name in sorted(files):
            if file_extension(name) in extensions:
                rel = name if rel_root == "." else os.path.join(rel_root, name)
                found.append(rel.replace("\\", "/"))
    return sorted(found)


def read_text_file(path):
    """Read a file as text. Returns None if it looks binary.

    UTF-16 files (some Windows tools save .sql or .xml this way) are
    recognised by their byte order mark. Otherwise UTF-8 is tried first;
    files saved in another encoding (for example Windows-1252) are read with
    Latin-1 so no character is lost or crashes.
    """
    with open(windows_long_path(path), "rb") as f:
        data = f.read()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
        return text.replace("\r\n", "\n").replace("\r", "\n")
    if b"\x00" in data:
        return None
    if data.startswith(b"\xef\xbb\xbf"):  # UTF-8 byte order mark
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def count_lines(content):
    """Number of lines in a text, e.g. 'a\nb' -> 2, '' -> 0."""
    if not content:
        return 0
    return content.count("\n") + (0 if content.endswith("\n") else 1)


def render_file_block(display_path, content):
    """Text block for one file, with clear start and end markers."""
    lines = count_lines(content)
    if content and not content.endswith("\n"):
        content += "\n"
    if not content.strip():
        content = "(this file is empty)\n"
    return (
        f"{SEPARATOR}\n"
        f"FILE: {display_path}   ({lines} lines)\n"
        f"{SEPARATOR}\n"
        f"{content}"
        f"{'=' * 24} END OF FILE: {display_path} {'=' * 24}\n\n"
    )


def render_header(repo_key, branch, commit, packed_at, file_count, line_count):
    lines = [
        BANNER,
        f"# PACKED REPOSITORY: {repo_key}",
        f"# Branch: {branch}   Commit: {commit or 'unknown'}",
        f"# Packed at: {packed_at:%Y-%m-%d %H:%M:%S}   Files: {file_count}   Lines: {line_count}",
        '# Every file below starts with a "FILE: <full path>" header line and ends',
        '# with an "END OF FILE: <full path>" line. Paths start with the repo name.',
        "# A list of all packed files is at the very end of this file.",
        BANNER,
        "",
        "",
    ]
    return "\n".join(lines)


def render_file_list(paths):
    """List of all packed file names, written at the END of the packed file."""
    lines = [
        BANNER,
        f"# LIST OF PACKED FILES ({len(paths)})",
        BANNER,
        *paths,
        "",
    ]
    return "\n".join(lines)


def packed_file_name(repo, when, kind="all"):
    """'<repo>-<kind>-<YYYYMMDD-HHMMSS>.txt'. kind is 'all' (full pack) or 'routes'."""
    return f"{repo}-{kind}-{when.strftime(TIMESTAMP_FORMAT)}.txt"


def find_packs(packed_folder, repo, kind="all"):
    """Return [(Path, datetime), ...] of all packed files of one repo, oldest first.

    Only exact names '<repo>-<kind>-YYYYMMDD-HHMMSS.txt' match, so the packs of
    a repo called 'svc-api' are never mistaken for packs of 'svc', and a
    routes pack is never mistaken for a full pack.
    """
    folder = Path(packed_folder)
    if not folder.is_dir():
        return []
    pattern = re.compile(rf"^{re.escape(repo)}-{re.escape(kind)}-(\d{{8}}-\d{{6}})\.txt$")
    packs = []
    for item in folder.iterdir():
        match = pattern.match(item.name)
        if match and item.is_file():
            packs.append((item, datetime.strptime(match.group(1), TIMESTAMP_FORMAT)))
    return sorted(packs, key=lambda p: p[1])


def find_latest_pack(packed_folder, repo, kind="all"):
    """Return (Path, datetime) of the newest packed file of a repo, or None."""
    packs = find_packs(packed_folder, repo, kind)
    return packs[-1] if packs else None


def remove_old_packs(packed_folder, repo, keep_file, kind="all"):
    """Delete the older packed files of one repo, keeping keep_file.

    Returns (removed names, error messages). Other repos' files are never touched.
    """
    removed, errors = [], []
    keep = Path(keep_file).name
    for path, _ in find_packs(packed_folder, repo, kind):
        if path.name == keep:
            continue
        try:
            path.unlink()
            removed.append(path.name)
        except OSError as exc:  # e.g. the file is open in another program
            errors.append(f"could not delete {path.name}: {exc}")
    return removed, errors


def project_pack_folder(settings, project):
    """Folder for the packed files of one project: <packed_folder>/<PROJECT>."""
    return Path(settings["packed_folder"]) / project


def pack_repo(repo_dir, project, repo_name, settings, commit="", now=None):
    """Pack one cloned repo into <packed_folder>/<PROJECT>/<repo>-all-<datetime>.txt."""
    repo_dir = Path(repo_dir)
    repo_key = f"{project}/{repo_name}"
    if not repo_dir.is_dir():
        return PackResult(False, f"Repo folder not found: {repo_dir}. Clone it first.")

    now = now or datetime.now()
    paths = collect_files(repo_dir, settings["extensions"], settings["excluded_dirs"])
    out_dir = project_pack_folder(settings, project)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / packed_file_name(repo_name, now)

    blocks, packed_paths, skipped = [], [], []
    total_lines, empty_files = 0, 0
    for rel in paths:
        display_path = f"{repo_name}/{rel}"
        try:
            content = read_text_file(repo_dir / rel)
        except OSError as exc:
            skipped.append((display_path, f"could not read: {exc}"))
            continue
        if content is None:
            skipped.append((display_path, "binary file"))
            continue
        lines = count_lines(content)
        total_lines += lines
        if lines == 0:
            empty_files += 1
        blocks.append(render_file_block(display_path, content))
        packed_paths.append(display_path)

    with open(windows_long_path(out_file), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_header(repo_key, settings["branch"], commit, now, len(packed_paths), total_lines))
        for block in blocks:
            f.write(block)
        f.write(render_file_list(packed_paths))

    size_kb = out_file.stat().st_size / 1024
    message = (f"Packed {len(packed_paths)} files, {total_lines:,} lines of code, "
               f"into {out_file.name} ({size_kb:,.0f} KB)")
    if empty_files:
        message += f"; {empty_files} files are empty in the clone"
    if skipped:
        message += f"; skipped {len(skipped)}"
    ok = True
    if packed_paths and total_lines == 0:
        ok = False
        message += (". WARNING: every file in the clone is empty, so no code was packed. "
                    "Check the clone folder in Explorer: if the files are 0 KB, delete the folder and Clone again.")
    # Replace older packs of this repo only after a good new pack was written.
    if ok and settings.get("replace_old_packs", True):
        removed, errors = remove_old_packs(out_dir, repo_name, out_file)
        if removed:
            message += f"; replaced {len(removed)} older pack(s)"
        if errors:
            message += "; " + "; ".join(errors)
    return PackResult(ok, message, str(out_file), len(packed_paths), skipped, total_lines)
