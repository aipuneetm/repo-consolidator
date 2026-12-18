"""
Repo Consolidator - web app entry point.

Start it with:   python app.py          (or double-click run.bat on Windows)
Then open:       http://127.0.0.1:5000  (opens automatically)

Pages:
    /           Paste the repo list, see clone/pack status, run Clone, Update, Pack.
    /settings   Folders, Bitbucket URL, branch, file extensions, excluded folders.

The web server only listens on this computer (127.0.0.1); nobody else on the
network can open it. All the real work is in the 'consolidator' package:
    consolidator/settings.py   read/write settings.json
    consolidator/repo_list.py  understand the pasted repo list
    consolidator/git_ops.py    git clone / update
    consolidator/packer.py     pack a repo into one .txt file
"""

import argparse
import os
import threading
import webbrowser
from datetime import datetime

from pathlib import Path

from flask import Flask, Response, abort, redirect, render_template, request, url_for

from consolidator import endpoints, git_ops, packer, routes
from consolidator.repo_list import parse_repo_list
from consolidator.settings import (
    DEFAULT_SETTINGS,
    load_settings,
    normalize_extensions,
    parse_list,
    save_settings,
)

app = Flask(__name__)

# Results of the last button press, shown at the top of the home page.
# The app is used by one person on their own computer, so a simple
# in-memory list is enough.
LAST_RESULTS = []


def repo_status(settings, ref):
    """Everything the home page shows for one repo."""
    path = git_ops.local_repo_path(settings, ref)
    cloned = git_ops.is_cloned(path)
    pack_folder = packer.project_pack_folder(settings, ref.project)
    latest = packer.find_latest_pack(pack_folder, ref.repo)
    latest_routes = packer.find_latest_pack(pack_folder, ref.repo, routes.KIND)
    latest_endpoints = packer.find_latest_pack(pack_folder, ref.repo, endpoints.KIND)
    return {
        "key": ref.key,
        "project": ref.project,
        "repo": ref.repo,
        "path": str(path),
        "url": git_ops.build_clone_url(settings, ref),
        "cloned": cloned,
        "commit": git_ops.current_commit(path) if cloned else "",
        "last_pack": latest[1].strftime("%Y-%m-%d %H:%M:%S") if latest else "",
        "last_pack_file": latest[0].name if latest else "",
        "last_routes": latest_routes[1].strftime("%Y-%m-%d %H:%M:%S") if latest_routes else "",
        "last_routes_file": latest_routes[0].name if latest_routes else "",
        "last_endpoints": latest_endpoints[1].strftime("%Y-%m-%d %H:%M:%S") if latest_endpoints else "",
        "last_endpoints_file": latest_endpoints[0].name if latest_endpoints else "",
        "special_packs": special_packs_allowed(settings, ref),
    }


# Actions that are only offered for the projects in settings["routes_endpoints_projects"].
SPECIAL_ACTIONS = ("routes", "endpoints")


def special_packs_allowed(settings, ref):
    """True if 'Pack routes' and 'Pack endpoints' apply to this repo's project.

    Projects are compared without regard to upper/lower case. An empty list
    in settings means: all projects.
    """
    projects = {p.lower() for p in settings.get("routes_endpoints_projects", [])}
    return not projects or ref.project.lower() in projects


def run_action(settings, action, ref):
    """Run one action ('clone', 'update', 'pack', 'routes' or 'endpoints') for one repo.

    Returns a dict with keys: repo, action, ok, message, output.
    """
    if action == "clone":
        r = git_ops.clone_repo(settings, ref)
        return {"ok": r.ok, "message": r.message, "output": r.output}
    if action == "update":
        r = git_ops.update_repo(settings, ref)
        return {"ok": r.ok, "message": r.message, "output": r.output}
    if action == "pack":
        path = git_ops.local_repo_path(settings, ref)
        commit = git_ops.current_commit(path) if git_ops.is_cloned(path) else ""
        r = packer.pack_repo(path, ref.project, ref.repo, settings, commit=commit)
        output = r.output_file
        if r.skipped:
            output += "\nSkipped files:\n" + "\n".join(f"  {p}  ({why})" for p, why in r.skipped)
        return {"ok": r.ok, "message": r.message, "output": output}
    if action in SPECIAL_ACTIONS and not special_packs_allowed(settings, ref):
        allowed = ", ".join(settings.get("routes_endpoints_projects", []))
        return {"ok": False, "output": "",
                "message": f"'{action}' is only set up for project(s) {allowed} (see Settings)."}
    if action == "endpoints":
        path = git_ops.local_repo_path(settings, ref)
        commit = git_ops.current_commit(path) if git_ops.is_cloned(path) else ""
        r = endpoints.pack_endpoints(path, ref.project, ref.repo, settings, commit=commit)
        output = r.output_file
        if r.skipped:
            output += "\nSkipped files:\n" + "\n".join(f"  {p}  ({why})" for p, why in r.skipped)
        return {"ok": r.ok, "message": r.message, "output": output}
    if action == "routes":
        path = git_ops.local_repo_path(settings, ref)
        commit = git_ops.current_commit(path) if git_ops.is_cloned(path) else ""
        r = routes.pack_routes(path, ref.project, ref.repo, settings, commit=commit)
        output = r.output_file
        if r.skipped:
            output += "\nSkipped files:\n" + "\n".join(f"  {p}  ({why})" for p, why in r.skipped)
        return {"ok": r.ok, "message": r.message, "output": output}
    return {"ok": False, "message": f"Unknown action: {action}", "output": ""}


@app.route("/")
def index():
    settings = load_settings()
    repos, errors = parse_repo_list(settings["last_repo_list"])
    statuses = [repo_status(settings, ref) for ref in repos]
    return render_template(
        "index.html",
        settings=settings,
        repo_text=settings["last_repo_list"],
        statuses=statuses,
        errors=errors,
        results=LAST_RESULTS,
    )


@app.route("/repos", methods=["POST"])
def save_repo_list():
    settings = load_settings()
    settings["last_repo_list"] = request.form.get("repo_list", "")
    save_settings(settings)
    LAST_RESULTS.clear()
    return redirect(url_for("index"))


@app.route("/action", methods=["POST"])
def action():
    """Handle the Clone / Update / Pack buttons.

    Form fields:
        action  clone | update | pack | routes | endpoints
        target  'PROJECT/repo' for one repo, or 'all' for every repo in the list
                ('all' + clone only clones missing repos; update/pack only
                 handle repos that are already cloned)
    """
    settings = load_settings()
    action_name = request.form.get("action", "")
    target = request.form.get("target", "")
    repos, _ = parse_repo_list(settings["last_repo_list"])

    if target != "all":
        repos = [r for r in repos if r.key == target]
    else:
        cloned = {r.key for r in repos if git_ops.is_cloned(git_ops.local_repo_path(settings, r))}
        if action_name == "clone":
            repos = [r for r in repos if r.key not in cloned]
        else:
            repos = [r for r in repos if r.key in cloned]
        if action_name in SPECIAL_ACTIONS:  # "for all": only the projects they apply to
            repos = [r for r in repos if special_packs_allowed(settings, r)]

    LAST_RESULTS.clear()
    started = datetime.now().strftime("%H:%M:%S")
    for ref in repos:
        result = run_action(settings, action_name, ref)
        result.update(repo=ref.key, action=action_name, time=started)
        LAST_RESULTS.append(result)
    if not repos:
        LAST_RESULTS.append({
            "repo": "-", "action": action_name, "time": started, "ok": True,
            "message": "Nothing to do for this button.", "output": "",
        })
    return redirect(url_for("index"))


@app.route("/open-packed-folder", methods=["POST"])
def open_packed_folder():
    """Open the packed folder in Windows Explorer (Windows only)."""
    settings = load_settings()
    folder = settings["packed_folder"]
    os.makedirs(folder, exist_ok=True)
    if hasattr(os, "startfile"):
        os.startfile(folder)  # noqa: only exists on Windows
    return redirect(url_for("index"))


@app.route("/packed/<project>/<name>")
def view_packed(project, name):
    """Show a packed file (<packed_folder>/<PROJECT>/<name>) in the browser."""
    settings = load_settings()
    folder = Path(settings["packed_folder"]).resolve()
    path = (folder / project / name).resolve()
    # Only files directly inside a project folder of the packed folder.
    if path.parent.parent != folder or not path.name.endswith(".txt") or not path.is_file():
        abort(404)
    # Read the whole file and close it straight away (instead of streaming it),
    # so Windows never sees it as "in use" when a later pack replaces it.
    return Response(path.read_bytes(), mimetype="text/plain; charset=utf-8")


@app.route("/settings", methods=["GET", "POST"])
def settings_page():
    settings = load_settings()
    message = ""
    if request.method == "POST":
        if request.form.get("reset") == "1":
            keep = settings["last_repo_list"]
            settings = dict(DEFAULT_SETTINGS, last_repo_list=keep)
            message = "Settings reset to defaults."
        else:
            for key in ("clone_base_folder", "packed_folder", "bitbucket_base_url",
                        "clone_url_pattern", "branch"):
                value = request.form.get(key, "").strip()
                if value:
                    settings[key] = value
            settings["extensions"] = normalize_extensions(parse_list(request.form.get("extensions", "")))
            settings["excluded_dirs"] = parse_list(request.form.get("excluded_dirs", ""))
            # A checkbox is only sent by the browser when it is ticked.
            settings["replace_old_packs"] = request.form.get("replace_old_packs") == "1"
            settings["route_markers"] = parse_list(request.form.get("route_markers", ""), split_commas=False)
            settings["route_file_patterns"] = parse_list(request.form.get("route_file_patterns", ""))
            settings["route_skip_tests"] = request.form.get("route_skip_tests") == "1"
            settings["route_folders"] = parse_list(request.form.get("route_folders", ""))
            settings["endpoint_file_patterns"] = parse_list(request.form.get("endpoint_file_patterns", ""))
            settings["routes_endpoints_projects"] = parse_list(request.form.get("routes_endpoints_projects", ""))
            settings["route_extensions"] = normalize_extensions(parse_list(request.form.get("route_extensions", "")))
            try:
                settings["git_timeout_seconds"] = max(30, int(request.form.get("git_timeout_seconds", "900")))
            except ValueError:
                pass
            message = "Settings saved."
        save_settings(settings)
    return render_template("settings.html", settings=settings, message=message)


def main():
    parser = argparse.ArgumentParser(description="Repo Consolidator web app")
    parser.add_argument("--port", type=int, default=5000, help="port to listen on (default 5000)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser automatically")
    args = parser.parse_args()

    load_settings()  # creates settings.json with defaults on first run
    url = f"http://127.0.0.1:{args.port}"
    print(f"Repo Consolidator is running at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    main()
