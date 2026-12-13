"""
Packing: put all relevant source files of one repo into a single .txt file.

Output file name:  <repo>-all-<YYYYMMDD-HHMMSS>.txt   (in the packed folder)

Layout of the packed file (plain text, easy for an LLM to read):

    ################################################################################
    # PACKED REPOSITORY: PAY/payment-service
    # Branch: master   Commit: a1b2c3d (2026-12-01)
    # Packed at: 2026-12-13 17:30:05   Files: 42
    # Every file below starts with a "FILE: <full path>" header line and ends
    # with an "END OF FILE: <full path>" line. Paths start with the repo name.
    ################################################################################

    TABLE OF CONTENTS
    payment-service/pom.xml
    payment-service/src/main/java/com/acme/pay/PaymentService.java
    ...

    ================================================================================
    FILE: payment-service/pom.xml
    ================================================================================
    <file content>
    ======================== END OF FILE: payment-service/pom.xml ========================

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
            if os.path.splitext(name)[1].lower() in extensions:
                rel = name if rel_root == "." else os.path.join(rel_root, name)
                found.append(rel.replace("\\", "/"))
    return sorted(found)


def read_text_file(path):
    """Read a file as text. Returns None if it looks binary.

    UTF-8 is tried first; files saved in another encoding (for example
    Windows-1252) are read with Latin-1 so no character is lost or crashes.
    """
    with open(windows_long_path(path), "rb") as f:
        data = f.read()
    if b"\x00" in data:
        return None
    if data.startswith(b"\xef\xbb\xbf"):  # UTF-8 byte order mark
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def render_file_block(display_path, content):
    """Text block for one file, with clear start and end markers."""
    if content and not content.endswith("\n"):
        content += "\n"
    return (
        f"{SEPARATOR}\n"
        f"FILE: {display_path}\n"
        f"{SEPARATOR}\n"
        f"{content}"
        f"{'=' * 24} END OF FILE: {display_path} {'=' * 24}\n\n"
    )


def render_header(repo_key, branch, commit, packed_at, paths):
    lines = [
        BANNER,
        f"# PACKED REPOSITORY: {repo_key}",
        f"# Branch: {branch}   Commit: {commit or 'unknown'}",
        f"# Packed at: {packed_at:%Y-%m-%d %H:%M:%S}   Files: {len(paths)}",
        '# Every file below starts with a "FILE: <full path>" header line and ends',
        '# with an "END OF FILE: <full path>" line. Paths start with the repo name.',
        BANNER,
        "",
        "TABLE OF CONTENTS",
        *paths,
        "",
        "",
    ]
    return "\n".join(lines)


def packed_file_name(repo, when):
    return f"{repo}-all-{when.strftime(TIMESTAMP_FORMAT)}.txt"


def find_latest_pack(packed_folder, repo):
    """Return (Path, datetime) of the newest packed file of a repo, or None."""
    folder = Path(packed_folder)
    if not folder.is_dir():
        return None
    pattern = re.compile(rf"^{re.escape(repo)}-all-(\d{{8}}-\d{{6}})\.txt$")
    latest = None
    for item in folder.iterdir():
        match = pattern.match(item.name)
        if match:
            when = datetime.strptime(match.group(1), TIMESTAMP_FORMAT)
            if latest is None or when > latest[1]:
                latest = (item, when)
    return latest


def pack_repo(repo_dir, repo_key, repo_name, settings, commit="", now=None):
    """Pack one cloned repo into <packed_folder>/<repo>-all-<datetime>.txt."""
    repo_dir = Path(repo_dir)
    if not repo_dir.is_dir():
        return PackResult(False, f"Repo folder not found: {repo_dir}. Clone it first.")

    now = now or datetime.now()
    paths = collect_files(repo_dir, settings["extensions"], settings["excluded_dirs"])
    out_dir = Path(settings["packed_folder"])
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / packed_file_name(repo_name, now)

    blocks, packed_paths, skipped = [], [], []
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
        blocks.append(render_file_block(display_path, content))
        packed_paths.append(display_path)

    with open(windows_long_path(out_file), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_header(repo_key, settings["branch"], commit, now, packed_paths))
        for block in blocks:
            f.write(block)

    size_kb = out_file.stat().st_size / 1024
    message = f"Packed {len(packed_paths)} files into {out_file.name} ({size_kb:,.0f} KB)"
    if skipped:
        message += f"; skipped {len(skipped)}"
    return PackResult(True, message, str(out_file), len(packed_paths), skipped)
