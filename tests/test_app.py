"""End-to-end tests through the web app, using the Flask test client."""

from pathlib import Path

import app as webapp
from consolidator import settings as settings_module


def client():
    webapp.app.config["TESTING"] = True
    return webapp.app.test_client()


def test_full_flow(test_settings, fake_bitbucket):
    fake_bitbucket.create("PAY", "payment-service", {
        "pom.xml": "<project/>",
        "src/main/java/com/acme/Pay.java": "class Pay {}",
        "target/out.java": "skip me",
    })
    fake_bitbucket.create("CORE", "common-utils", {"build.gradle": "apply plugin: 'java'"})
    c = client()

    page = c.get("/").get_data(as_text=True)
    assert "Repo list" in page

    c.post("/repos", data={"repo_list": "- PAY/payment-service\nCORE/common-utils\nnot a repo"})
    page = c.get("/").get_data(as_text=True)
    assert "PAY/payment-service" in page and "CORE/common-utils" in page
    assert "Not cloned" in page and "Never" in page
    assert "<code>not a repo</code>" in page

    # Clone one repo, then "clone all missing" clones the other
    c.post("/action", data={"action": "clone", "target": "PAY/payment-service"})
    page = c.get("/").get_data(as_text=True)
    assert "OK: Cloned master" in page
    c.post("/action", data={"action": "clone", "target": "all"})
    page = c.get("/").get_data(as_text=True)
    assert "CORE/common-utils" in page and "FAILED" not in page
    assert "Not cloned" not in page

    # Update all
    fake_bitbucket.commit("PAY", "payment-service", {"src/main/java/com/acme/New.java": "class New {}"}, "add New")
    c.post("/action", data={"action": "update", "target": "all"})
    page = c.get("/").get_data(as_text=True)
    assert page.count("OK: Updated to latest master") == 2

    # Pack all
    c.post("/action", data={"action": "pack", "target": "all"})
    page = c.get("/").get_data(as_text=True)
    assert page.count("OK: Packed") == 2
    assert "Never" not in page
    packed = sorted(Path(test_settings["packed_folder"]).iterdir())
    names = [p.name for p in packed]
    assert any(n.startswith("payment-service-all-") for n in names)
    assert any(n.startswith("common-utils-all-") for n in names)
    pay = next(p for p in packed if p.name.startswith("payment-service")).read_text(encoding="utf-8")
    assert "FILE: payment-service/src/main/java/com/acme/New.java" in pay
    assert "skip me" not in pay
    assert "# PACKED REPOSITORY: PAY/payment-service" in pay
    assert "class Pay {}" in pay and "class New {}" in pay and "<project/>" in pay

    # the "view" link shows the packed file in the browser
    pay_name = next(p for p in packed if p.name.startswith("payment-service")).name
    assert f"/packed/{pay_name}" in page
    view = c.get(f"/packed/{pay_name}")
    assert view.status_code == 200 and "class New {}" in view.get_data(as_text=True)
    assert c.get("/packed/../settings.json").status_code == 404
    assert c.get("/packed/nope.txt").status_code == 404

    # packing again replaces the old pack: still exactly one file per repo
    import time
    time.sleep(1.1)  # packed file names have one-second resolution
    c.post("/action", data={"action": "pack", "target": "PAY/payment-service"})
    result = webapp.LAST_RESULTS[0]
    assert result["ok"] and "replaced 1 older pack(s)" in result["message"], result["message"]
    names = sorted(p.name for p in Path(test_settings["packed_folder"]).iterdir())
    assert len(names) == 2 and pay_name not in names


def test_settings_page_saves(test_settings, settings_file):
    c = client()
    assert "Clone base folder" in c.get("/settings").get_data(as_text=True)
    c.post("/settings", data={
        "clone_base_folder": "C:\\repos",
        "packed_folder": "C:\\packed",
        "bitbucket_base_url": "https://bb.acme.com",
        "clone_url_pattern": "{base_url}/scm/{project_lower}/{repo}.git",
        "branch": "master",
        "extensions": "JAVA\n.xml, sql",
        "excluded_dirs": "target\nbuild",
        "git_timeout_seconds": "120",
    })
    s = settings_module.load_settings()
    assert s["clone_base_folder"] == "C:\\repos"
    assert s["extensions"] == [".java", ".xml", ".sql"]
    assert s["excluded_dirs"] == ["target", "build"]
    assert s["git_timeout_seconds"] == 120
    assert s["replace_old_packs"] is False  # checkbox not ticked in this form post

    c.post("/settings", data={"replace_old_packs": "1", "extensions": ".java", "excluded_dirs": ""})
    assert settings_module.load_settings()["replace_old_packs"] is True

    c.post("/settings", data={"reset": "1"})
    s = settings_module.load_settings()
    assert s["extensions"] == settings_module.DEFAULT_SETTINGS["extensions"]


def test_duplicate_repo_names_warning(test_settings):
    c = client()
    c.post("/repos", data={"repo_list": "PAY/utils\nCORE/utils"})
    assert "same repo name is used in more than one project" in c.get("/").get_data(as_text=True)
