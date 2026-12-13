"""
Parsing the repo list that the analyst pastes into the home page.

Expected format: one repo per line as ``PROJECT/repo``, for example::

    PAY/payment-service
    PAY/payment-api
    CORE/common-utils

To be forgiving with text copied from Copilot, the parser also accepts:
    * bullets and numbering:   "- PAY/payment-service", "1. PAY/payment-service"
    * backticks or quotes:     "`PAY/payment-service`"
    * a trailing ".git":       "PAY/payment-service.git"
    * full Bitbucket URLs:     ".../projects/PAY/repos/payment-service/browse"
                               ".../scm/pay/payment-service.git"
Blank lines and lines starting with '#' are ignored.
Anything else that cannot be understood is reported back as an error line.
"""

import re
from dataclasses import dataclass

# Project keys and repo names may only use these characters. This also
# protects against odd input such as "../" ending up in a folder path.
_NAME = r"[A-Za-z0-9][A-Za-z0-9._~-]*"

_PLAIN = re.compile(rf"^(?P<project>{_NAME})/(?P<repo>{_NAME})$")
_BROWSE_URL = re.compile(rf"/projects/(?P<project>{_NAME})/repos/(?P<repo>{_NAME})(/|$)")
_SCM_URL = re.compile(rf"/scm/(?P<project>{_NAME})/(?P<repo>{_NAME})$")


@dataclass(frozen=True)
class RepoRef:
    """One repository, identified by its Bitbucket project key and repo name."""

    project: str
    repo: str

    @property
    def key(self):
        """Text form 'PROJECT/repo', used as an id in the web page."""
        return f"{self.project}/{self.repo}"


def _clean_line(line):
    line = line.strip()
    line = re.sub(r"^([-*+•]|\d+[.)])\s+", "", line)  # bullets / numbering
    line = line.strip("`'\" \t,;")
    return line


def _strip_git_suffix(name):
    return name[:-4] if name.lower().endswith(".git") else name


def parse_line(line):
    """Parse one line. Returns a RepoRef, or None if the line is not a repo."""
    text = _clean_line(line)
    if "://" in text or text.startswith("git@"):
        text = text.split("?")[0].split("#")[0].rstrip("/")
        for pattern in (_BROWSE_URL, _SCM_URL):
            match = pattern.search(_strip_git_suffix(text))
            if match:
                return RepoRef(match["project"], _strip_git_suffix(match["repo"]))
        # git@host:project/repo.git style
        tail = _strip_git_suffix(text.rsplit(":", 1)[-1])
        match = _PLAIN.match("/".join(tail.split("/")[-2:]))
        return RepoRef(match["project"], match["repo"]) if match else None

    text = text.replace("\\", "/").strip("/")
    match = _PLAIN.match(text)
    if not match:
        return None
    repo = _strip_git_suffix(match["repo"])
    if not repo or ".." in repo or ".." in match["project"]:
        return None
    return RepoRef(match["project"], repo)


def parse_repo_list(text):
    """Parse the pasted text.

    Returns (repos, errors):
        repos   list of RepoRef, duplicates removed, in pasted order
        errors  list of the lines that could not be understood
    """
    repos, errors = [], []
    for raw in text.splitlines():
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        ref = parse_line(raw)
        if ref is None:
            errors.append(raw.strip())
        elif ref not in repos:
            repos.append(ref)
    return repos, errors
