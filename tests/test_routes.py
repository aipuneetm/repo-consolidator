"""Tests for the routes pack (<repo>-routes-<datetime>.txt)."""

from datetime import datetime
from pathlib import Path

from consolidator import packer, routes
from consolidator.settings import DEFAULT_SETTINGS

FILES = {
    # Camel route files
    "src/main/java/com/acme/OrderRoute.java":
        "public class OrderRoute extends RouteBuilder {\n  public void configure() { from(\"jms:orders\").to(\"direct:x\"); }\n}\n",
    "src/main/java/com/acme/BillingRoutes.java":
        "public class BillingRoutes extends EndpointRouteBuilder {\n  public void configure() { from(jms(\"billing\")).log(\"b\"); }\n}\n",
    "src/main/java/com/acme/AuditFlow.java":  # company base class with another name
        "public class AuditFlow extends AcmeBaseFlow {\n  void configure() { from(\"seda:audit\").to(\"log:a\"); }\n}\n",
    "src/main/java/com/acme/rest/RestApi.java":
        "public class RestApi extends RouteBuilder {\n  public void configure() { rest(\"/orders\").get().to(\"direct:list\"); }\n}\n",
    "src/main/resources/META-INF/spring/camel-context.xml":
        "<beans><camelContext id=\"c\"><route><from uri=\"timer:t\"/></route></camelContext></beans>\n",
    "src/main/resources/routes/orders.xml":
        "<routes xmlns=\"http://camel.apache.org/schema/spring\"><route id=\"o\"/></routes>\n",
    "src/main/resources/OSGI-INF/blueprint/bp.xml":
        "<blueprint><camelContext xmlns=\"http://camel.apache.org/schema/blueprint\"/></blueprint>\n",
    "src/main/resources/camel/routes.yaml": "- route:\n    from:\n      uri: timer:yaml\n",
    "src/main/resources/camel/payments.yml": "- from:\n    uri: jms:pay\n    steps: []\n",
    "integration/shipping.camel.xml": "<!-- loaded by camel jbang -->\n",
    # in a route/routes folder: always included, even without a marker
    "src/main/java/com/acme/route/OrderMapper.java": "public class OrderMapper { }\n",
    "config/Routes/endpoints.properties": "orders.in=jms:queue:orders\n",  # own folder: Windows ignores case
    "src/main/resources/routes/route.cfg": "timeout=30\n",
    "src/test/resources/routes/test-route.xml": "<!-- test, skipped -->\n",  # test folder wins
    "src/main/resources/myroutes/other.xml": "<config/>\n",  # not a route folder name
    "src/main/resources/routes/logo.png": "png",  # type not packed
    "README.md": "Our routes: class X extends RouteBuilder, from(\"jms:a\")\n",  # docs left out
    # NOT route files
    "pom.xml": "<project><dependency>camel-core</dependency></project>\n",
    "src/main/java/com/acme/Order.java": "public class Order { String id; }\n",
    "src/main/java/com/acme/web/Api.java": "@RestController\npublic class Api {}\n",
    "src/main/java/com/acme/OrderProcessor.java": "public class OrderProcessor implements Processor { }\n",
    "src/main/resources/application.yml": "camel:\n  springboot:\n    name: svc\n",
    "src/main/resources/application.properties": "route.orders.uri=jms:orders\n",
    "src/main/resources/wsdl/Billing.wsdl": "<definitions/>\n",
    "src/test/java/com/acme/OrderRouteTest.java":
        "class OrderRouteTest extends CamelTestSupport { RouteBuilder r = new RouteBuilder() {}; }\n",
    "target/classes/Gen.java": "class Gen extends RouteBuilder {}\n",
    "src/main/java/com/acme/Script.groovy": "class G extends RouteBuilder {}\n",  # extension not packed
}


def make_repo(root):
    for rel, content in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode("utf-8"))
    return root


def settings_for(tmp_path, **extra):
    return dict(DEFAULT_SETTINGS, packed_folder=str(tmp_path / "packed"), **extra)


EXPECTED = [
    "svc/config/Routes/endpoints.properties",
    "svc/integration/shipping.camel.xml",
    "svc/src/main/java/com/acme/AuditFlow.java",
    "svc/src/main/java/com/acme/BillingRoutes.java",
    "svc/src/main/java/com/acme/OrderRoute.java",
    "svc/src/main/java/com/acme/rest/RestApi.java",
    "svc/src/main/java/com/acme/route/OrderMapper.java",
    "svc/src/main/resources/META-INF/spring/camel-context.xml",
    "svc/src/main/resources/OSGI-INF/blueprint/bp.xml",
    "svc/src/main/resources/camel/payments.yml",
    "svc/src/main/resources/camel/routes.yaml",
    "svc/src/main/resources/routes/orders.xml",
    "svc/src/main/resources/routes/route.cfg",
]


def listed_files(text):
    return text.split("# LIST OF PACKED FILES")[1].split(packer.BANNER + "\n")[1].splitlines()


def test_routes_pack_picks_only_route_files(tmp_path):
    repo = make_repo(tmp_path / "svc")
    when = datetime(2026, 12, 15, 10, 0, 0)
    r = routes.pack_routes(repo, "PAY", "svc", settings_for(tmp_path), commit="abc", now=when)
    assert r.ok, r.message
    out = tmp_path / "packed" / "PAY" / "svc-routes-20261215-100000.txt"
    assert r.output_file == str(out)
    text = out.read_text(encoding="utf-8")
    assert listed_files(text) == EXPECTED
    assert "# CAMEL ROUTE FILES OF REPOSITORY: PAY/svc" in text
    # contents are there, with the reason each file was picked
    assert 'from("jms:orders")' in text
    assert "FILE: svc/src/main/java/com/acme/OrderRoute.java   (3 lines)\nmatched: " in text
    assert "matched: RouteBuilder" in text
    assert "matched: from(\"" in text
    assert "matched: <camelContext" in text
    assert "matched: - route:" in text and "matched: - from:" in text
    assert "matched: file name *.camel.xml" in text
    assert "FILE: svc/src/main/java/com/acme/route/OrderMapper.java   (1 lines)\nmatched: in folder route/" in text
    assert "orders.in=jms:queue:orders" in text and "matched: in folder Routes/" in text
    # not route files
    for word in ["camel-core", "class Order {", "@RestController", "implements Processor", "springboot",
                 "route.orders.uri", "<definitions/>", "CamelTestSupport", "class Gen", "class G "]:
        assert word not in text, word


def test_full_pack_is_unchanged_by_routes_pack(tmp_path):
    repo = make_repo(tmp_path / "svc")
    s = settings_for(tmp_path)
    full = packer.pack_repo(repo, "PAY", "svc", s, now=datetime(2026, 12, 15, 9, 0, 0))
    before = Path(full.output_file).read_bytes()
    routes.pack_routes(repo, "PAY", "svc", s, now=datetime(2026, 12, 15, 10, 0, 0))
    routes.pack_routes(repo, "PAY", "svc", s, now=datetime(2026, 12, 15, 11, 0, 0))
    folder = tmp_path / "packed" / "PAY"
    # routes repack replaced only the older routes file, never the full pack
    assert sorted(p.name for p in folder.iterdir()) == ["svc-all-20261215-090000.txt", "svc-routes-20261215-110000.txt"]
    assert Path(full.output_file).read_bytes() == before
    # and a full repack never deletes the routes file
    packer.pack_repo(repo, "PAY", "svc", s, now=datetime(2026, 12, 15, 12, 0, 0))
    assert sorted(p.name for p in folder.iterdir()) == ["svc-all-20261215-120000.txt", "svc-routes-20261215-110000.txt"]
    assert packer.find_latest_pack(folder, "svc")[0].name == "svc-all-20261215-120000.txt"
    assert packer.find_latest_pack(folder, "svc", "routes")[0].name == "svc-routes-20261215-110000.txt"


def test_include_tests_when_setting_off(tmp_path):
    repo = make_repo(tmp_path / "svc")
    r = routes.pack_routes(repo, "PAY", "svc", settings_for(tmp_path, route_skip_tests=False))
    assert "svc/src/test/java/com/acme/OrderRouteTest.java" in listed_files(Path(r.output_file).read_text(encoding="utf-8"))


def test_custom_marker(tmp_path):
    repo = tmp_path / "svc"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "Flow.java").write_bytes(b"@MyCompanyEndpoint\nclass Flow {}\n")
    s = settings_for(tmp_path)
    r = routes.pack_routes(repo, "PAY", "svc", s)
    assert r.ok and not r.output_file and "No Camel route files found" in r.message
    assert not (tmp_path / "packed" / "PAY").exists()
    r = routes.pack_routes(repo, "PAY", "svc", dict(s, route_markers=["@MyCompanyEndpoint"]))
    assert "class Flow {}" in Path(r.output_file).read_text(encoding="utf-8")


def test_is_test_path():
    assert routes.is_test_path("src/test/java/A.java")
    assert routes.is_test_path("module/Tests/A.java")
    assert not routes.is_test_path("src/main/java/test.java")
    assert not routes.is_test_path("src/main/java/testing/A.java")


def test_missing_repo(tmp_path):
    assert not routes.pack_routes(tmp_path / "nope", "PAY", "nope", settings_for(tmp_path)).ok


def test_route_extensions_setting(tmp_path):
    repo = make_repo(tmp_path / "svc")
    r = routes.pack_routes(repo, "PAY", "svc", settings_for(tmp_path, route_extensions=[".java", ".md"]))
    files = listed_files(Path(r.output_file).read_text(encoding="utf-8"))
    assert "svc/README.md" in files
    assert all(f.endswith((".java", ".md")) or routes.route_folder_of(f, ["route", "routes"]) for f in files)


def test_route_folders_setting(tmp_path):
    repo = make_repo(tmp_path / "svc")
    r = routes.pack_routes(repo, "PAY", "svc", settings_for(tmp_path, route_folders=["myroutes"]))
    files = listed_files(Path(r.output_file).read_text(encoding="utf-8"))
    assert "svc/src/main/resources/myroutes/other.xml" in files
    assert "svc/config/Routes/endpoints.properties" not in files
    assert "svc/src/main/java/com/acme/route/OrderMapper.java" not in files
    assert "svc/src/main/resources/routes/orders.xml" in files  # still found by its <routes marker


def test_route_folder_of():
    assert routes.route_folder_of("src/main/resources/routes/a.xml", ["route", "routes"]) == "routes"
    assert routes.route_folder_of("com/acme/ROUTE/A.java", ["route"]) == "ROUTE"
    assert routes.route_folder_of("routes.xml", ["routes"]) == ""  # a file name, not a folder
    assert routes.route_folder_of("src/myroutes/a.xml", ["routes"]) == ""


def test_routes_pack_ignores_normal_pack_extensions(tmp_path):
    """Types only in the normal pack's list (e.g. .js, .py) never go into the routes pack, even in routes/."""
    repo = tmp_path / "svc"
    (repo / "routes").mkdir(parents=True)
    (repo / "routes" / "a.xml").write_bytes(b"<x/>")
    (repo / "routes" / "helper.js").write_bytes(b"from('x')")
    (repo / "routes" / "tool.py").write_bytes(b"x = 1")
    s = settings_for(tmp_path)
    assert ".js" in s["extensions"] and ".js" not in s["route_extensions"]
    r = routes.pack_routes(repo, "PAY", "svc", s)
    assert listed_files(Path(r.output_file).read_text(encoding="utf-8")) == ["svc/routes/a.xml"]
