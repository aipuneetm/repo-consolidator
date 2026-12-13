"""Shared test fixtures: temporary settings and a fake 'Bitbucket' made of local bare git repos."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from consolidator import settings as settings_module  # noqa: E402


def git(*args, cwd=None):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings_module, "SETTINGS_FILE", path)
    return path


@pytest.fixture
def fake_bitbucket(tmp_path):
    """Create bare repos at <tmp>/server/<PROJECT>/<repo>.git with a master branch.

    Returns a helper object with the server URL and a function to push new commits.
    """
    server = tmp_path / "server"
    work = tmp_path / "authoring"

    class Server:
        base_url = server.as_uri()

        def create(self, project, repo, files):
            bare = server / project / f"{repo}.git"
            bare.mkdir(parents=True)
            git("init", "--bare", "-q", "-b", "master", str(bare))
            src = work / project / repo
            src.mkdir(parents=True)
            git("init", "-q", "-b", "master", cwd=src)
            git("config", "user.email", "t@example.com", cwd=src)
            git("config", "user.name", "Test", cwd=src)
            git("remote", "add", "origin", str(bare), cwd=src)
            self.commit(project, repo, files, "initial")
            return bare

        def commit(self, project, repo, files, message):
            src = work / project / repo
            for rel, content in files.items():
                p = src / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    p.write_bytes(content)
                else:
                    p.write_text(content, encoding="utf-8")
            git("add", "-A", cwd=src)
            git("commit", "-q", "-m", message, cwd=src)
            git("push", "-q", "origin", "master", cwd=src)

    return Server()


@pytest.fixture
def test_settings(tmp_path, fake_bitbucket, settings_file):
    s = dict(settings_module.DEFAULT_SETTINGS)
    s.update(
        clone_base_folder=str(tmp_path / "clones"),
        packed_folder=str(tmp_path / "packed"),
        bitbucket_base_url=fake_bitbucket.base_url,
        clone_url_pattern="{base_url}/{project}/{repo}.git",
        git_timeout_seconds=60,
    )
    settings_module.save_settings(s, settings_file)
    return s
