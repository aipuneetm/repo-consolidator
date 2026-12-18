"""Tests for the endpoints pack (<repo>-endpoints-<datetime>.txt)."""

from datetime import datetime
from pathlib import Path

from consolidator import endpoints, packer
from consolidator.settings import DEFAULT_SETTINGS

SPRING_WS = '''package com.spl.orders.ws;

import org.springframework.ws.server.endpoint.annotation.*;

@Endpoint
public class OrderEndpoint {
    private static final String NAMESPACE_URI = "http://spl.com/orders/v1";

    @PayloadRoot(namespace = NAMESPACE_URI, localPart = "GetOrderRequest")
    @ResponsePayload
    public GetOrderResponse getOrder(@RequestPayload GetOrderRequest request) { return null; }

    // @PayloadRoot(localPart = "OldRequest")  <- commented out, must not be listed
    @PayloadRoot(
        namespace = NAMESPACE_URI,
        localPart = "CancelOrderRequest")
    public void cancel(@RequestPayload CancelOrderRequest request) { }
}
'''

CAMEL = '''package com.spl.camel;

/** Sends to the SPL queue. This class is used by the order routes. */
@UriEndpoint(firstVersion = "1.0", scheme = "splqueue", title = "SPL Queue",
             syntax = "splqueue:queueName", category = {Category.MESSAGING})
public class SplQueueEndpoint extends DefaultEndpoint {
    @UriParam(description = "The class in charge of retries")
    private String brokerUrl = "tcp://broker.spl.local:61616";
}
'''

ROUTE_URIS = '''package com.spl.billing;

public class BillingEndpoint {
    public static final String IN = "jms:queue:spl.billing.in";
    public static final String OUT = "cxf:bean:billingService?dataFormat=PAYLOAD";
    public static final String DIRECT = "direct:billing";
}
'''

JAXRS = '''package com.spl.rest;

@Path("/customers")
@Produces(MediaType.APPLICATION_JSON)
public class CustomerEndpoint {
    @GET
    @Path("/{id}")
    public Customer get(@PathParam("id") String id) { return null; }
}
'''

SPRING_MVC = '''package com.spl.web;

@RestController
@RequestMapping("/api/invoices")
public class InvoiceEndpoint {
    @GetMapping("/{id}") public Invoice get(@PathVariable String id) { return null; }
    @PostMapping(value = "/", consumes = "application/json") public void add(Invoice i) { }
}
'''

JAXWS = '''package com.spl.soap;

@WebService(serviceName = "PaymentService", targetNamespace = "http://spl.com/pay")
public class PaymentEndpoint {
    @WebMethod(operationName = "pay") public String pay(String id) { return id; }
}
'''

FILES = {
    "orders/src/main/java/com/spl/orders/ws/OrderEndpoint.java": SPRING_WS,
    "camel/src/main/java/com/spl/camel/SplQueueEndpoint.java": CAMEL,
    "billing/src/main/java/com/spl/billing/BillingEndpoint.java": ROUTE_URIS,
    "rest/src/main/java/com/spl/rest/CustomerEndpoint.java": JAXRS,
    "web/src/main/java/com/spl/web/InvoiceEndpoint.java": SPRING_MVC,
    "soap/src/main/java/com/spl/soap/PaymentEndpoint.java": JAXWS,
    "legacy/src/main/java/com/spl/legacy/legacyendpoint.java": "class legacyendpoint {}\n",  # any case
    # NOT endpoint files
    "orders/src/main/java/com/spl/orders/ws/EndpointConfig.java": "@Configuration class EndpointConfig {}\n",
    "orders/src/main/java/com/spl/orders/Order.java": "class Order {}\n",
    "orders/src/test/java/com/spl/orders/ws/OrderEndpointTest.java": "class OrderEndpointTest {}\n",
    "orders/src/test/java/com/spl/orders/ws/MockEndpoint.java": "class MockEndpoint {}\n",  # test folder
    "orders/target/generated/GenEndpoint.java": "class GenEndpoint {}\n",  # skipped folder
    "orders/src/main/resources/OrderEndpoint.xml": "<x/>\n",  # not .java
}


def make_repo(root):
    for rel, content in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode("utf-8"))
    return root


def settings_for(tmp_path, **extra):
    return dict(DEFAULT_SETTINGS, packed_folder=str(tmp_path / "packed"), **extra)


def endpoint_list(text):
    return text.split("# ENDPOINT LIST (")[1].split(packer.SEPARATOR)[0]


def test_endpoints_pack(tmp_path):
    repo = make_repo(tmp_path / "spl-app")
    r = endpoints.pack_endpoints(repo, "SPL", "spl-app", settings_for(tmp_path), commit="abc",
                                 now=datetime(2026, 12, 18, 9, 0, 0))
    assert r.ok, r.message
    assert r.file_count == 7
    out = tmp_path / "packed" / "SPL" / "spl-app-endpoints-20261218-090000.txt"
    assert r.output_file == str(out)
    text = out.read_text(encoding="utf-8")
    assert "# ENDPOINT FILES OF REPOSITORY: SPL/spl-app" in text
    lst = endpoint_list(text)
    assert lst.startswith("7 files)")
    # Spring WS: class, @Endpoint, both @PayloadRoot (multi-line joined), namespace constant
    assert "  class: OrderEndpoint" in lst
    assert "  @Endpoint\n" in lst
    assert '  @PayloadRoot(namespace = NAMESPACE_URI, localPart = "GetOrderRequest")' in lst
    assert '  @PayloadRoot( namespace = NAMESPACE_URI, localPart = "CancelOrderRequest")' in lst
    assert "OldRequest" not in lst  # commented-out code is ignored
    assert "  uri: http://spl.com/orders/v1" in lst
    # Camel component endpoint with nested braces
    assert '@UriEndpoint(firstVersion = "1.0", scheme = "splqueue", title = "SPL Queue", ' \
           'syntax = "splqueue:queueName", category = {Category.MESSAGING})' in lst
    assert "  uri: tcp://broker.spl.local:61616" in lst
    assert "  class: SplQueueEndpoint" in lst  # not words from comments or strings
    # Camel endpoint URI constants
    for uri in ["jms:queue:spl.billing.in", "cxf:bean:billingService?dataFormat=PAYLOAD", "direct:billing"]:
        assert f"  uri: {uri}" in lst
    # JAX-RS, Spring MVC, JAX-WS
    assert '  @Path("/customers")' in lst and '  @Path("/{id}")' in lst and "  @GET" in lst
    assert '  @RequestMapping("/api/invoices")' in lst and '  @GetMapping("/{id}")' in lst
    assert "@PathVariable" not in lst
    assert '  @WebService(serviceName = "PaymentService", targetNamespace = "http://spl.com/pay")' in lst
    # full source of each file follows the list
    assert "FILE: spl-app/orders/src/main/java/com/spl/orders/ws/OrderEndpoint.java   (" in text
    assert "public void cancel(@RequestPayload CancelOrderRequest request)" in text
    assert "class legacyendpoint {}" in text
    for not_wanted in ["EndpointConfig", "class Order {}", "OrderEndpointTest", "MockEndpoint",
                       "GenEndpoint", "<x/>"]:
        assert not_wanted not in text, not_wanted


def test_replaces_only_older_endpoints_files(tmp_path):
    repo = make_repo(tmp_path / "spl-app")
    s = settings_for(tmp_path)
    folder = tmp_path / "packed" / "SPL"
    folder.mkdir(parents=True)
    for name in ["spl-app-all-20261201-000000.txt", "spl-app-routes-20261201-000000.txt",
                 "spl-app-endpoints-20261201-000000.txt", "other-endpoints-20261201-000000.txt"]:
        (folder / name).write_text("old")
    r = endpoints.pack_endpoints(repo, "SPL", "spl-app", s, now=datetime(2026, 12, 18, 9, 0, 0))
    assert "replaced 1 older endpoints file(s)" in r.message
    assert sorted(p.name for p in folder.iterdir()) == [
        "other-endpoints-20261201-000000.txt", "spl-app-all-20261201-000000.txt",
        "spl-app-endpoints-20261218-090000.txt", "spl-app-routes-20261201-000000.txt"]


def test_no_endpoint_files(tmp_path):
    repo = tmp_path / "svc"
    repo.mkdir()
    (repo / "A.java").write_bytes(b"class A {}")
    r = endpoints.pack_endpoints(repo, "SPL", "svc", settings_for(tmp_path))
    assert r.ok and not r.output_file and "No endpoint files" in r.message
    assert not (tmp_path / "packed").exists()


def test_custom_patterns(tmp_path):
    repo = make_repo(tmp_path / "spl-app")
    r = endpoints.pack_endpoints(repo, "SPL", "spl-app",
                                 settings_for(tmp_path, endpoint_file_patterns=["*Config.java"]))
    assert r.file_count == 1
    assert "class: EndpointConfig" in Path(r.output_file).read_text(encoding="utf-8")


def test_missing_repo(tmp_path):
    assert not endpoints.pack_endpoints(tmp_path / "nope", "SPL", "nope", settings_for(tmp_path)).ok
