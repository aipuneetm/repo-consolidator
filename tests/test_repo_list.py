from consolidator.repo_list import RepoRef, parse_line, parse_repo_list


def test_plain_project_repo():
    assert parse_line("PAY/payment-service") == RepoRef("PAY", "payment-service")


def test_forgiving_formats():
    expected = RepoRef("PAY", "payment-service")
    for line in [
        "  PAY/payment-service  ",
        "- PAY/payment-service",
        "* `PAY/payment-service`",
        "1. PAY/payment-service",
        "2) PAY/payment-service.git",
        "PAY\\payment-service",
        '"PAY/payment-service",',
        "https://bitbucket.acme.com/projects/PAY/repos/payment-service/browse",
        "https://bitbucket.acme.com/projects/PAY/repos/payment-service",
        "https://bitbucket.acme.com/scm/PAY/payment-service.git",
        "ssh://git@bitbucket.acme.com:7999/PAY/payment-service.git",
    ]:
        assert parse_line(line) == expected, line


def test_rejects_bad_lines():
    for line in ["just-a-name", "a/b/c", "../etc/passwd", "PAY/..", "PAY/ repo", "PAY/re po"]:
        assert parse_line(line) is None, line


def test_parse_list_skips_blank_comments_and_duplicates():
    text = "# from copilot\nPAY/a\n\nPAY/a\nCORE/b\nnonsense line\n"
    repos, errors = parse_repo_list(text)
    assert repos == [RepoRef("PAY", "a"), RepoRef("CORE", "b")]
    assert errors == ["nonsense line"]
