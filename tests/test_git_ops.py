from consolidator import git_ops
from consolidator.repo_list import RepoRef
from consolidator.settings import DEFAULT_SETTINGS


def test_clone_url_default_pattern():
    s = dict(DEFAULT_SETTINGS, bitbucket_base_url="https://bitbucket.acme.com/")
    assert git_ops.build_clone_url(s, RepoRef("PAY", "svc")) == "https://bitbucket.acme.com/scm/pay/svc.git"


def test_clone_then_update(test_settings, fake_bitbucket):
    ref = RepoRef("PAY", "svc")
    fake_bitbucket.create("PAY", "svc", {"A.java": "v1"})
    path = git_ops.local_repo_path(test_settings, ref)
    assert not git_ops.is_cloned(path)

    r = git_ops.clone_repo(test_settings, ref)
    assert r.ok, r.output
    assert (path / "A.java").read_text() == "v1"
    assert git_ops.current_commit(path)

    # second clone is refused
    assert not git_ops.clone_repo(test_settings, ref).ok

    fake_bitbucket.commit("PAY", "svc", {"A.java": "v2", "B.java": "new"}, "second")
    r = git_ops.update_repo(test_settings, ref)
    assert r.ok, r.output
    assert (path / "A.java").read_text() == "v2"
    assert (path / "B.java").exists()


def test_clone_missing_repo_fails_cleanly(test_settings):
    r = git_ops.clone_repo(test_settings, RepoRef("PAY", "does-not-exist"))
    assert not r.ok
    assert "Clone failed" in r.message
    assert r.output  # git's own error text is kept for troubleshooting


def test_update_not_cloned(test_settings):
    assert not git_ops.update_repo(test_settings, RepoRef("PAY", "svc")).ok


def test_update_stops_on_conflicting_local_change(test_settings, fake_bitbucket):
    ref = RepoRef("PAY", "svc")
    fake_bitbucket.create("PAY", "svc", {"A.java": "v1"})
    assert git_ops.clone_repo(test_settings, ref).ok
    path = git_ops.local_repo_path(test_settings, ref)
    (path / "A.java").write_text("local edit")
    fake_bitbucket.commit("PAY", "svc", {"A.java": "v2"}, "second")
    r = git_ops.update_repo(test_settings, ref)
    assert not r.ok
    assert (path / "A.java").read_text() == "local edit"  # never overwritten


def test_clone_refuses_non_git_folder(test_settings, fake_bitbucket):
    ref = RepoRef("PAY", "svc")
    fake_bitbucket.create("PAY", "svc", {"A.java": "v1"})
    path = git_ops.local_repo_path(test_settings, ref)
    path.mkdir(parents=True)
    (path / "stray.txt").write_text("x")
    r = git_ops.clone_repo(test_settings, ref)
    assert not r.ok and "not a git repo" in r.message


def test_git_missing(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(git_ops.subprocess, "run", boom)
    ok, out = git_ops.run_git(["status"])
    assert not ok and "git was not found" in out
