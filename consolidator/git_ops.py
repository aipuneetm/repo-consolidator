"""
Git operations: check, clone and update a repo.

The app runs the normal ``git`` command installed on the computer, so it uses
whatever access the analyst already has to Bitbucket (single sign-on through
Git Credential Manager, or SSH keys). The app never asks for or stores
passwords.

Every command is run with an argument list (no shell), with a timeout, and
returns a GitResult that holds the full command output for troubleshooting.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GitResult:
    ok: bool
    message: str  # short, human readable summary
    output: str = ""  # full git output, shown in the page for troubleshooting


def build_clone_url(settings, ref):
    """Build the clone URL for a repo from the settings pattern.

    Default pattern: {base_url}/scm/{project_lower}/{repo}.git
    which gives e.g. https://bitbucket.mycompany.com/scm/pay/payment-service.git
    """
    return settings["clone_url_pattern"].format(
        base_url=settings["bitbucket_base_url"].rstrip("/"),
        project=ref.project,
        project_lower=ref.project.lower(),
        repo=ref.repo,
    )


def local_repo_path(settings, ref):
    """Where a repo is cloned: <clone_base_folder>/<project>/<repo>."""
    return Path(settings["clone_base_folder"]) / ref.project / ref.repo


def is_cloned(path):
    """True if the folder exists and is a git working copy."""
    return (Path(path) / ".git").exists()


def _git_env():
    env = dict(os.environ)
    # Never wait for a username/password typed in a console window that the
    # analyst cannot see. Git Credential Manager (SSO pop-up) still works.
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def run_git(args, cwd=None, timeout=900):
    """Run 'git <args>' and return (ok, combined output)."""
    # core.longpaths avoids "Filename too long" errors on Windows.
    cmd = ["git", "-c", "core.longpaths=true", *args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            env=_git_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError:
        return False, "git was not found. Install Git for Windows and make sure 'git' works in a command prompt."
    except subprocess.TimeoutExpired:
        return False, f"git did not finish within {timeout} seconds: {' '.join(cmd)}"
    output = f"$ {' '.join(cmd)}\n{proc.stdout.strip()}"
    return proc.returncode == 0, output


def current_commit(path):
    """Short commit hash and date of HEAD, e.g. 'a1b2c3d (2026-12-01)', or ''."""
    ok, out = run_git(["log", "-1", "--format=%h (%cs)"], cwd=path, timeout=60)
    return out.splitlines()[-1].strip() if ok else ""


def clone_repo(settings, ref):
    """Clone only the configured branch of the repo into its local folder."""
    path = local_repo_path(settings, ref)
    if is_cloned(path):
        return GitResult(False, f"Already cloned at {path}. Use Update instead.")
    if path.exists() and any(path.iterdir()):
        return GitResult(False, f"Folder {path} exists but is not a git repo. Move or delete it, then try again.")
    path.parent.mkdir(parents=True, exist_ok=True)
    url = build_clone_url(settings, ref)
    branch = settings["branch"]
    ok, out = run_git(
        ["clone", "--branch", branch, "--single-branch", url, str(path)],
        timeout=settings["git_timeout_seconds"],
    )
    if ok:
        return GitResult(True, f"Cloned {branch} to {path}", out)
    return GitResult(False, f"Clone failed for {url}", out)


def update_repo(settings, ref):
    """Bring an existing clone up to date with the latest remote branch.

    Runs: git checkout <branch>, then git pull --ff-only origin <branch>.
    '--ff-only' means local changes are never merged or overwritten; if the
    analyst edited files in the clone, the update stops with a clear error.
    """
    path = local_repo_path(settings, ref)
    if not is_cloned(path):
        return GitResult(False, f"Not cloned yet: {path}. Use Clone first.")
    branch = settings["branch"]
    timeout = settings["git_timeout_seconds"]
    outputs = []
    for args in (["checkout", branch], ["pull", "--ff-only", "origin", branch]):
        ok, out = run_git(args, cwd=path, timeout=timeout)
        outputs.append(out)
        if not ok:
            return GitResult(False, f"Update failed at 'git {' '.join(args)}'", "\n\n".join(outputs))
    return GitResult(True, f"Updated to latest {branch}: {current_commit(path)}", "\n\n".join(outputs))
