"""
Settings for Repo Consolidator.

All settings live in one JSON file, ``settings.json``, next to ``app.py``.
The file is created with the defaults below the first time the app runs.
You can edit it on the Settings page of the web app, or by hand in any
text editor (stop the app first).

Setting keys (see DEFAULT_SETTINGS):
    clone_base_folder   Folder where repos are cloned. Each repo goes to
                        <clone_base_folder>/<project>/<repo>
    packed_folder       Folder where packed .txt files are written, as
                        <packed_folder>/<PROJECT>/<repo>-all-<datetime>.txt
    bitbucket_base_url  Base URL of the Bitbucket server,
                        e.g. https://bitbucket.mycompany.com
    clone_url_pattern   How the git clone URL is built. Placeholders:
                        {base_url}, {project}, {project_lower}, {repo}
    branch              Branch to clone / update. Always "master" in our org.
    extensions          File extensions that are packed (lower case, with dot).
    excluded_dirs       Folder names that are never packed (build output etc).
    replace_old_packs   true: after a successful pack, delete that repo's older
                        <repo>-all-*.txt files so only the newest is kept.
                        false: keep every pack.
    git_timeout_seconds Max seconds a single git command may run.
    route_markers       Routes pack: text that marks a file as a Camel route file
                        (e.g. "RouteBuilder", "<camelContext", "- from:").
    route_file_patterns Routes pack: file names that are always route files
                        (e.g. "*.camel.yaml").
    route_skip_tests    Routes pack: leave out files under 'test'/'tests' folders.
    route_folders       Routes pack: folder names (default route, routes); every
                        file of a routes-pack type inside such a folder is taken.
    route_extensions    Routes pack: its own list of file types (separate from
                        "extensions", which is for the full pack only).
    endpoint_file_patterns  Endpoints pack: file names to pack (default
                        "*Endpoint.java", any upper/lower case).
    routes_endpoints_projects  Projects for which "Pack routes" and "Pack
                        endpoints" are offered (default SPL). Empty = all.
    last_repo_list      The repo list last pasted on the home page (kept so
                        the page shows it again after a restart).
"""

import json
import os
from pathlib import Path

from consolidator.endpoints import DEFAULT_ENDPOINT_FILE_PATTERNS
from consolidator.routes import (
    DEFAULT_ROUTE_EXTENSIONS,
    DEFAULT_ROUTE_FILE_PATTERNS,
    DEFAULT_ROUTE_FOLDERS,
    DEFAULT_ROUTE_MARKERS,
)

# Folder that contains app.py (one level above this package).
APP_DIR = Path(__file__).resolve().parent.parent

# Location of the settings file. Can be overridden with the environment
# variable REPO_CONSOLIDATOR_SETTINGS (used by the tests).
SETTINGS_FILE = Path(
    os.environ.get("REPO_CONSOLIDATOR_SETTINGS", APP_DIR / "settings.json")
)

_HOME = Path.home()

DEFAULT_SETTINGS = {
    "clone_base_folder": str(_HOME / "RepoConsolidator" / "clones"),
    "packed_folder": str(_HOME / "RepoConsolidator" / "packed"),
    "bitbucket_base_url": "https://bitbucket.mycompany.com",
    "clone_url_pattern": "{base_url}/scm/{project_lower}/{repo}.git",
    "branch": "master",
    "extensions": [
        ".java", ".xml", ".yml", ".yaml", ".properties", ".json", ".md",
        ".txt", ".adoc", ".vm", ".conf", ".cfg", ".sql", ".xsd", ".wsdl",
        ".gradle", ".kts", ".jsp", ".py", ".js", ".ts", ".sh", ".groovy",
        ".ini", ".env", ".csv", ".kt", ".ftl", ".jrxml", ".tsx", ".cbl",
        ".rpg",
    ],
    "excluded_dirs": [
        ".git", ".svn", ".hg", ".idea", ".vscode", ".settings", ".gradle",
        ".mvn", "target", "build", "out", "bin", "dist", "node_modules",
        "__pycache__", ".venv", "venv",
    ],
    "replace_old_packs": True,
    "git_timeout_seconds": 900,
    "route_markers": list(DEFAULT_ROUTE_MARKERS),
    "route_file_patterns": list(DEFAULT_ROUTE_FILE_PATTERNS),
    "route_skip_tests": True,
    "route_extensions": list(DEFAULT_ROUTE_EXTENSIONS),
    "route_folders": list(DEFAULT_ROUTE_FOLDERS),
    "endpoint_file_patterns": list(DEFAULT_ENDPOINT_FILE_PATTERNS),
    "routes_endpoints_projects": ["SPL"],
    "last_repo_list": "",
}

# Keys whose value is a list of strings (edited as one item per line / comma).
LIST_KEYS = ("extensions", "excluded_dirs", "route_markers", "route_file_patterns", "route_extensions", "route_folders",
             "endpoint_file_patterns", "routes_endpoints_projects")


def load_settings(path=None):
    """Read settings from disk, filling any missing key with its default.

    If the file does not exist yet it is created with the defaults.
    """
    path = Path(path or SETTINGS_FILE)
    settings = dict(DEFAULT_SETTINGS)
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            stored = json.load(f)
        settings.update({k: v for k, v in stored.items() if k in DEFAULT_SETTINGS})
    else:
        save_settings(settings, path)
    return settings


def save_settings(settings, path=None):
    """Write settings to disk as readable, indented JSON."""
    path = Path(path or SETTINGS_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


def parse_list(text, split_commas=True):
    """Turn text with one item per line (or comma separated) into a clean list.

    Empty items are dropped and duplicates removed, keeping the order.
    With split_commas=False only new lines separate items (used for route
    markers, which may contain commas).
    """
    items = []
    if split_commas:
        text = text.replace(",", "\n")
    for part in text.splitlines():
        part = part.strip()
        if part and part not in items:
            items.append(part)
    return items


def normalize_extensions(extensions):
    """Make every extension lower case and start with a dot: 'JAVA' -> '.java'."""
    result = []
    for ext in extensions:
        ext = ext.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = "." + ext
        if ext not in result:
            result.append(ext)
    return result
