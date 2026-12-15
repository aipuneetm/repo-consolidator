"""
Routes pack: a second, smaller file per repo with only the Apache Camel route files.

In a large repo the files that define the Camel routes (and so the APIs and
message flows) are lost among thousands of other files. This pack puts just
those files together, so they can be uploaded to an AI tool next to the full
pack.

Output file:  <packed_folder>/<PROJECT>/<repo>-routes-<YYYYMMDD-HHMMSS>.txt
The full pack (<repo>-all-...) is not changed by this module.

A file is a "route file" when it is not in a skipped folder (same
settings["excluded_dirs"] as the full pack), not test code (see below), and

  EITHER it is inside a folder named in settings["route_folders"] (default
  'route' and 'routes', anywhere on the path, any case) and its extension is
  one the full pack uses (settings["extensions"]); in our repos the routes
  usually live in such folders,

  OR ALL of these are true:
    * its extension is in settings["route_extensions"] (default .java .xml
      .yaml .yml, so README/.adoc docs that mention routes are left out) and it
      is not in a skipped folder (same settings["excluded_dirs"] as the full pack)
    * it is not test code (a folder named 'test' or 'tests' on its path), when
      settings["route_skip_tests"] is true
    * its name matches one of settings["route_file_patterns"]
      (e.g. "*.camel.yaml"), OR its content contains one of
      settings["route_markers"] (e.g. "RouteBuilder", "<camelContext", "- from:")

Each file block in the routes pack says why the file was picked
("matched: @GetMapping"), which helps when tuning the rules in Settings.
"""

import fnmatch
from datetime import datetime
from pathlib import Path

from consolidator import packer

KIND = "routes"

# Default rules: Apache Camel routes, in every Camel DSL. They are copied into
# settings.json and can be edited on the Settings page. Markers are plain text
# (case-sensitive), not regular expressions. A marker can be part of a longer
# word, so "RouteBuilder" also finds classes that extend a company base class
# such as "BaseRouteBuilder".
DEFAULT_ROUTE_MARKERS = [
    # Java DSL: classes that build routes (RouteBuilder, EndpointRouteBuilder,
    # LambdaRouteBuilder, RouteConfigurationBuilder, RoutesBuilder, ...)
    "RouteBuilder",
    "RoutesBuilder",
    "RouteConfigurationBuilder",
    # Java DSL: a route start, e.g. from("jms:queue:orders"), also in classes
    # whose base class has another name
    'from("',
    # XML DSL (Spring XML, Blueprint, routes XML files)
    "<camelContext",
    "<routeContext",
    "<routeConfiguration",
    "<routeTemplate",
    "<routes",
    "<route ",
    "<route>",
    "<rests",
    "<rest ",
    # YAML DSL
    "- route:",
    "- from:",
    "- rest:",
    "- routeTemplate:",
    "- routeConfiguration:",
]

# Only these file types are searched for routes (documentation is left out).
DEFAULT_ROUTE_EXTENSIONS = [".java", ".xml", ".yaml", ".yml"]

# File names that are always route files (Camel JBang / Camel K naming).
DEFAULT_ROUTE_FILE_PATTERNS = [
    "*.camel.xml",
    "*.camel.yaml",
    "*.camel.yml",
]

# Every packed file inside a folder with one of these names is a route file.
DEFAULT_ROUTE_FOLDERS = ["route", "routes"]

TEST_FOLDERS = {"test", "tests"}


def route_folder_of(rel_path, route_folders):
    """The route folder a file is in, e.g. 'routes' for 'src/main/resources/routes/a.xml', or ''."""
    wanted = {f.lower() for f in route_folders}
    for part in rel_path.split("/")[:-1]:
        if part.lower() in wanted:
            return part
    return ""


def is_test_path(rel_path):
    """True if any folder on the path is named 'test' or 'tests' (e.g. src/test/java/...)."""
    return any(part.lower() in TEST_FOLDERS for part in rel_path.split("/")[:-1])


def route_match_reason(rel_path, content, markers, name_patterns):
    """Why a file counts as a route file, e.g. 'name *.wsdl' or '@GetMapping'.

    Returns '' when it is not a route file.
    """
    name = rel_path.rsplit("/", 1)[-1]
    for pattern in name_patterns:
        if fnmatch.fnmatch(name.lower(), pattern.lower()):
            return f"file name {pattern}"
    for marker in markers:
        if marker and marker in content:
            return marker
    return ""


def render_routes_header(repo_key, branch, commit, packed_at, file_count, line_count):
    lines = [
        packer.BANNER,
        f"# CAMEL ROUTE FILES OF REPOSITORY: {repo_key}",
        f"# Branch: {branch}   Commit: {commit or 'unknown'}",
        f"# Packed at: {packed_at:%Y-%m-%d %H:%M:%S}   Files: {file_count}   Lines: {line_count}",
        "# This file holds only the files that define Apache Camel routes (Java, XML",
        "# and YAML DSL). The complete code of the repo is in the separate file",
        f"# {repo_key.split('/')[-1]}-all-<datetime>.txt.",
        '# Every file starts with "FILE: <full path>" and the reason it was picked',
        '# ("matched: ..."), and ends with "END OF FILE: <full path>".',
        packer.BANNER,
        "",
        "",
    ]
    return "\n".join(lines)


def pack_routes(repo_dir, project, repo_name, settings, commit="", now=None):
    """Write <packed_folder>/<PROJECT>/<repo>-routes-<datetime>.txt. Returns a packer.PackResult."""
    repo_dir = Path(repo_dir)
    repo_key = f"{project}/{repo_name}"
    if not repo_dir.is_dir():
        return packer.PackResult(False, f"Repo folder not found: {repo_dir}. Clone it first.")

    now = now or datetime.now()
    markers = settings.get("route_markers", DEFAULT_ROUTE_MARKERS)
    name_patterns = settings.get("route_file_patterns", DEFAULT_ROUTE_FILE_PATTERNS)
    skip_tests = settings.get("route_skip_tests", True)
    extensions = settings.get("route_extensions", DEFAULT_ROUTE_EXTENSIONS)
    route_folders = settings.get("route_folders", DEFAULT_ROUTE_FOLDERS)
    folder_extensions = settings["extensions"]  # everything the full pack takes

    blocks, packed_paths, skipped = [], [], []
    total_lines = 0
    all_extensions = list(dict.fromkeys([*extensions, *folder_extensions]))
    for rel in packer.collect_files(repo_dir, all_extensions, settings["excluded_dirs"]):
        if skip_tests and is_test_path(rel):
            continue
        ext = ("." + rel.rsplit(".", 1)[-1].lower()) if "." in rel.rsplit("/", 1)[-1] else ""
        folder = route_folder_of(rel, route_folders)
        in_route_folder = bool(folder) and ext in {e.lower() for e in folder_extensions}
        if not in_route_folder and ext not in {e.lower() for e in extensions}:
            continue
        display_path = f"{repo_name}/{rel}"
        try:
            content = packer.read_text_file(repo_dir / rel)
        except OSError as exc:
            skipped.append((display_path, f"could not read: {exc}"))
            continue
        if content is None:
            continue  # binary
        if in_route_folder:
            reason = f"in folder {folder}/"
        else:
            reason = route_match_reason(rel, content, markers, name_patterns)
        if not reason:
            continue
        total_lines += packer.count_lines(content)
        block = packer.render_file_block(display_path, content)
        # Add the reason right under the FILE: line.
        first_line_end = block.index("\n", len(packer.SEPARATOR) + 1)
        block = block[:first_line_end] + f"\nmatched: {reason}" + block[first_line_end:]
        blocks.append(block)
        packed_paths.append(display_path)

    if not packed_paths:
        return packer.PackResult(
            True,
            "No Camel route files found, so no routes file was written. "
            "If this repo does have routes, add a word that appears in them under "
            "'Route file markers' in Settings.",
            skipped=skipped,
        )

    out_dir = packer.project_pack_folder(settings, project)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / packer.packed_file_name(repo_name, now, KIND)
    with open(packer.windows_long_path(out_file), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_routes_header(repo_key, settings["branch"], commit, now, len(packed_paths), total_lines))
        for block in blocks:
            f.write(block)
        f.write(packer.render_file_list(packed_paths))

    size_kb = out_file.stat().st_size / 1024
    message = (f"Packed {len(packed_paths)} route files, {total_lines:,} lines, "
               f"into {out_file.name} ({size_kb:,.0f} KB)")
    if skipped:
        message += f"; skipped {len(skipped)}"
    if settings.get("replace_old_packs", True):
        removed, errors = packer.remove_old_packs(out_dir, repo_name, out_file, KIND)
        if removed:
            message += f"; replaced {len(removed)} older routes file(s)"
        if errors:
            message += "; " + "; ".join(errors)
    return packer.PackResult(True, message, str(out_file), len(packed_paths), skipped, total_lines)
