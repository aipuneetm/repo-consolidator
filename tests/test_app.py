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
    # offer the routes/endpoints packs for every project in this test (default is SPL only)
    settings_module.save_settings(dict(settings_module.load_settings(), routes_endpoints_projects=[]))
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
    assert page.count("Never") == 4  # only the "Routes file" and "Endpoints file" cells: not packed yet
    packed_root = Path(test_settings["packed_folder"])
    # packs are in a sub-folder per project, like the clones
    assert sorted(p.name for p in packed_root.iterdir()) == ["CORE", "PAY"]
    pay_files = list((packed_root / "PAY").iterdir())
    core_files = list((packed_root / "CORE").iterdir())
    assert len(pay_files) == 1 and pay_files[0].name.startswith("payment-service-all-")
    assert len(core_files) == 1 and core_files[0].name.startswith("common-utils-all-")
    pay = pay_files[0].read_text(encoding="utf-8")
    assert "FILE: payment-service/src/main/java/com/acme/New.java" in pay
    assert "skip me" not in pay
    assert "# PACKED REPOSITORY: PAY/payment-service" in pay
    assert "class Pay {}" in pay and "class New {}" in pay and "<project/>" in pay

    # the "view" link shows the packed file in the browser
    pay_name = pay_files[0].name
    assert f"/packed/PAY/{pay_name}" in page
    view = c.get(f"/packed/PAY/{pay_name}")
    assert view.status_code == 200 and "class New {}" in view.get_data(as_text=True)
    assert c.get(f"/packed/CORE/{pay_name}").status_code == 404
    assert c.get("/packed/PAY/nope.txt").status_code == 404
    assert c.get("/packed/../settings.json").status_code == 404
    assert c.get("/packed/PAY/..%2F..%2Fsettings.json").status_code == 404

    # packing again replaces the old pack: still exactly one file per repo
    import time
    time.sleep(1.1)  # packed file names have one-second resolution
    c.post("/action", data={"action": "pack", "target": "PAY/payment-service"})
    result = webapp.LAST_RESULTS[0]
    assert result["ok"] and "replaced 1 older pack(s)" in result["message"], result["message"]
    pay_files = [p.name for p in (packed_root / "PAY").iterdir()]
    assert len(pay_files) == 1 and pay_files[0] != pay_name
    assert len(list((packed_root / "CORE").iterdir())) == 1

    # "Pack routes" writes a separate routes file next to the full pack
    fake_bitbucket.commit("PAY", "payment-service",
                          {"src/main/java/com/acme/PayRoute.java": "class PayRoute extends RouteBuilder { void configure() { from(\"jms:pay\"); } }"}, "api")
    c.post("/action", data={"action": "update", "target": "PAY/payment-service"})
    c.post("/action", data={"action": "routes", "target": "all"})
    results = {r["repo"]: r for r in webapp.LAST_RESULTS}
    assert results["PAY/payment-service"]["ok"] and "Packed 1 route files" in results["PAY/payment-service"]["message"]
    assert "No Camel route files found" in results["CORE/common-utils"]["message"]
    names = sorted(p.name for p in (packed_root / "PAY").iterdir())
    assert len(names) == 2 and names[0].startswith("payment-service-all-") and names[1].startswith("payment-service-routes-")
    page = c.get("/").get_data(as_text=True)
    assert f"/packed/PAY/{names[1]}" in page
    routes_text = c.get(f"/packed/PAY/{names[1]}").get_data(as_text=True)
    assert "class PayRoute extends RouteBuilder" in routes_text and "class Pay {}" not in routes_text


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

    assert s["route_skip_tests"] is False
    assert s["route_markers"] == []

    c.post("/settings", data={"replace_old_packs": "1", "extensions": ".java", "excluded_dirs": "",
                              "route_skip_tests": "1", "route_markers": "@A, with comma\n@B",
                              "route_file_patterns": "*.wsdl, *Api.java", "route_extensions": "JAVA\nxml", "route_folders": "route\ncamel-routes"})
    s = settings_module.load_settings()
    assert s["replace_old_packs"] is True and s["route_skip_tests"] is True
    assert s["route_markers"] == ["@A, with comma", "@B"]
    assert s["route_file_patterns"] == ["*.wsdl", "*Api.java"]
    assert s["route_extensions"] == [".java", ".xml"]
    assert s["route_folders"] == ["route", "camel-routes"]

    c.post("/settings", data={"reset": "1"})
    s = settings_module.load_settings()
    assert s["extensions"] == settings_module.DEFAULT_SETTINGS["extensions"]


def test_same_repo_name_in_two_projects(test_settings, fake_bitbucket):
    fake_bitbucket.create("PAY", "utils", {"A.java": "class PayUtil {}"})
    fake_bitbucket.create("CORE", "utils", {"A.java": "class CoreUtil {}"})
    c = client()
    c.post("/repos", data={"repo_list": "PAY/utils\nCORE/utils"})
    c.post("/action", data={"action": "clone", "target": "all"})
    c.post("/action", data={"action": "pack", "target": "all"})
    assert all(r["ok"] for r in webapp.LAST_RESULTS), webapp.LAST_RESULTS
    root = Path(test_settings["packed_folder"])
    (pay,), (core,) = list((root / "PAY").iterdir()), list((root / "CORE").iterdir())
    assert "class PayUtil {}" in pay.read_text(encoding="utf-8")
    assert "class CoreUtil {}" in core.read_text(encoding="utf-8")


def test_endpoints_pack_only_for_spl(test_settings, fake_bitbucket):
    endpoint = (
        "package com.acme.ws;\n"
        "@Endpoint\n"
        "public class OrderEndpoint {\n"
        "  private static final String NS = \"http://acme.com/orders\";\n"
        "  @PayloadRoot(namespace = NS, localPart = \"GetOrderRequest\")\n"
        "  @ResponsePayload\n"
        "  public GetOrderResponse getOrder(@RequestPayload GetOrderRequest r) { return null; }\n"
        "}\n"
    )
    files = {"src/main/java/com/acme/ws/OrderEndpoint.java": endpoint,
             "src/main/java/com/acme/route/OrderRoute.java": "class OrderRoute extends RouteBuilder {}",
             "src/main/java/com/acme/Order.java": "class Order {}"}
    fake_bitbucket.create("SPL", "orders", files)
    fake_bitbucket.create("PAY", "billing", files)
    c = client()
    c.post("/repos", data={"repo_list": "SPL/orders\nPAY/billing"})
    c.post("/action", data={"action": "clone", "target": "all"})
    page = c.get("/").get_data(as_text=True)
    assert page.count('value="endpoints"') == 2  # SPL row button + the "for all" button
    assert page.count('value="routes"') == 2
    assert "set up for project(s) SPL only" in page

    # "for all" only handles SPL repos
    c.post("/action", data={"action": "endpoints", "target": "all"})
    assert [r["repo"] for r in webapp.LAST_RESULTS] == ["SPL/orders"]
    assert webapp.LAST_RESULTS[0]["ok"], webapp.LAST_RESULTS[0]["message"]
    assert "Packed 1 endpoint files" in webapp.LAST_RESULTS[0]["message"]
    c.post("/action", data={"action": "routes", "target": "all"})
    assert [r["repo"] for r in webapp.LAST_RESULTS] == ["SPL/orders"]

    # a direct request for another project is refused
    c.post("/action", data={"action": "endpoints", "target": "PAY/billing"})
    assert not webapp.LAST_RESULTS[0]["ok"] and "only set up for project(s) SPL" in webapp.LAST_RESULTS[0]["message"]
    root = Path(test_settings["packed_folder"])
    assert not (root / "PAY").exists()

    names = sorted(p.name for p in (root / "SPL").iterdir())
    assert [n.split("-")[1] for n in names] == ["endpoints", "routes"]
    page = c.get("/").get_data(as_text=True)
    assert f"/packed/SPL/{names[0]}" in page
    text = c.get(f"/packed/SPL/{names[0]}").get_data(as_text=True)
    assert "# ENDPOINT LIST (1 files)" in text
    assert '@PayloadRoot(namespace = NS, localPart = "GetOrderRequest")' in text
    assert "class Order {}" not in text

    # project list is editable: lower case works, empty means all projects
    c.post("/settings", data={"routes_endpoints_projects": "spl\npay", "extensions": ".java"})
    c.post("/action", data={"action": "endpoints", "target": "PAY/billing"})
    assert webapp.LAST_RESULTS[0]["ok"]
