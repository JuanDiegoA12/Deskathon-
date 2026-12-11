import io
import socket
from datetime import UTC
from threading import Event
from urllib.parse import parse_qs
from uuid import uuid4

import pytest

from timba.contracts import ErrorCode, RuntimeFailure, SearchProvider, SearchRequest


@pytest.fixture
def research_module():
    from timba import public_research

    return public_research


class FixtureSocket:
    def __init__(self, wire_response):
        self.wire_response = wire_response
        self.sent = bytearray()
        self.peer = None
        self.shutdown_signal = Event()

    def connect(self, address):
        self.peer = address

    def sendall(self, data):
        self.sent.extend(data)

    def makefile(self, mode):
        return io.BytesIO(self.wire_response)

    def settimeout(self, timeout):
        pass

    def close(self):
        pass

    def shutdown(self, how):
        self.shutdown_signal.set()


@pytest.fixture
def network(monkeypatch):
    def install(status=200, media="application/json", body=b"", *, headers=b"", addresses=None):
        addresses = ["93.184.216.34"] if addresses is None else addresses
        wire_response = (
            f"HTTP/1.1 {status} Test\r\nContent-Type: {media}\r\n".encode()
            + headers + b"\r\n" + body
        )
        connection = FixtureSocket(wire_response)
        events = []

        def resolve(host, port, *, type):
            events.append(("dns", host, port))
            return [
                (socket.AF_INET6, type, socket.IPPROTO_TCP, "", (ip, port, 0, 0))
                if ":" in ip else (socket.AF_INET, type, socket.IPPROTO_TCP, "", (ip, port))
                for ip in addresses
            ]

        def open_socket(family, kind, proto):
            events.append(("socket", family, kind, proto))
            return connection

        class FixtureTLS:
            def wrap_socket(self, sock, *, server_hostname):
                events.append(("tls", server_hostname, sock.peer))
                return sock

        monkeypatch.setattr("socket.getaddrinfo", resolve)
        monkeypatch.setattr("socket.socket", open_socket)
        monkeypatch.setattr("ssl.create_default_context", FixtureTLS)
        return connection, events

    return install


def test_search_returns_bounded_deduplicated_results(research_module, network, monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:8080")
    connection, events = network(body=b"""{"results":[
        {"url":"https://tax.example/a", "title":"<b>Regla A</b>", "content":"Base &amp; tasa"},
        {"url":"https://tax.example/a", "title":"Duplicado"},
        {"url":"https://tax.example/b", "title":"Regla B"}
    ]}""")
    provider = research_module.SearxngSearchProvider("https://search.example/search")
    assert isinstance(provider, SearchProvider)

    result = provider.search(SearchRequest(operation_id=uuid4(), query="regla & tasa", limit=1))

    assert [(hit.url, hit.title, hit.excerpt) for hit in result.hits] == [
        ("https://tax.example/a", "Regla A", "Base & tasa"),
    ]
    header, form = bytes(connection.sent).split(b"\r\n\r\n", 1)
    assert header.startswith(b"POST /search HTTP/1.1\r\nHost: search.example\r\n")
    assert parse_qs(form.decode()) == {"q": ["regla & tasa"], "format": ["json"]}
    assert events == [
        ("dns", "search.example.", 443),
        ("socket", socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP),
        ("tls", "search.example", ("93.184.216.34", 443)),
    ]


def test_search_empty_results_are_successful(research_module, network):
    network(body=b'{"results": []}')
    provider = research_module.SearxngSearchProvider("https://search.example/search")

    assert provider.search(SearchRequest(operation_id=uuid4(), query="norma")).hits == []


@pytest.mark.parametrize(
    ("status", "body", "code", "retryable"),
    [
        (200, b'{"results":"unknown"}', ErrorCode.INVALID_OUTPUT, False),
        (200, b'{"results":[{"title":"Missing source"}]}', ErrorCode.INVALID_OUTPUT, False),
        (200, b'{"results":[],"unresponsive_engines":[["engine","timeout"]]}', ErrorCode.UNAVAILABLE, True),
        (301, b"", ErrorCode.INVALID_OUTPUT, False),
        (403, b"", ErrorCode.UNAVAILABLE, False),
        (429, b"", ErrorCode.QUOTA_EXHAUSTED, True),
        (503, b"", ErrorCode.UNAVAILABLE, True),
    ],
)
def test_search_failure_reports_safe_code(research_module, network, status, body, code, retryable):
    _, events = network(status=status, body=body, headers=b"Location: https://another.example/\r\n")
    provider = research_module.SearxngSearchProvider("https://search.example/search")

    with pytest.raises(RuntimeFailure) as captured:
        provider.search(SearchRequest(operation_id=uuid4(), query="consulta reservada"))

    assert captured.value.failure.code == code
    assert captured.value.failure.retryable is retryable
    assert "consulta reservada" not in str(captured.value)
    assert [event for event in events if event[0] == "dns"] == [("dns", "search.example.", 443)]


@pytest.mark.parametrize(
    "endpoint",
    ["", "http://search.example/search", "https://search.example:8443/search",
     "https://user@search.example/search", "https://search.example/search?format=json",
     "http://127.0.0.1:8888/search"],
)
def test_search_requires_an_explicit_secure_endpoint(research_module, network, endpoint):
    _, events = network()

    with pytest.raises(RuntimeFailure) as captured:
        research_module.SearxngSearchProvider(endpoint)

    assert captured.value.failure.code == ErrorCode.INVALID_INPUT
    assert not events


def test_local_search_connects_to_the_numeric_peer_and_keeps_results_public(research_module, network, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:8080")
    connection, events = network(body=b"""{"results":[
        {"url":"http://127.0.0.1:8888/search", "title":"Local"},
        {"url":"https://tax.example/a", "title":"Regla"}
    ]}""")
    provider = research_module.SearxngSearchProvider("http://127.0.0.1:8888/search", allow_local=True)

    result = provider.search(SearchRequest(operation_id=uuid4(), query="regla & tasa"))

    assert [hit.url for hit in result.hits] == ["https://tax.example/a"]
    assert connection.peer == ("127.0.0.1", 8888)
    assert events == [("socket", socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)]
    header, form = bytes(connection.sent).split(b"\r\n\r\n", 1)
    assert header.startswith(b"POST /search HTTP/1.1\r\nHost: 127.0.0.1:8888\r\n")
    assert parse_qs(form.decode()) == {"q": ["regla & tasa"], "format": ["json"]}


@pytest.mark.parametrize(
    "endpoint",
    ["http://localhost:8888/search", "http://192.168.1.2:8888/search", "http://127.0.0.2:8888/search",
     "http://127.0.0.1/search", "http://127.0.0.1:0/search", "http://127.0.0.1:65536/search",
     "http://127.0.0.1:8888/", "http://127.0.0.1:8888/search?", "http://127.0.0.1:8888/search#",
     "http://user@127.0.0.1:8888/search", "https://127.0.0.1:8888/search"],
)
def test_local_search_requires_exact_loopback_endpoint(research_module, network, endpoint):
    _, events = network()

    with pytest.raises(RuntimeFailure) as captured:
        research_module.SearxngSearchProvider(endpoint, allow_local=True)

    assert captured.value.failure.code == ErrorCode.INVALID_INPUT
    assert not events


@pytest.mark.parametrize(
    ("status", "media", "headers"),
    [
        (302, "application/json", b"Location: https://tax.example/a\r\n"),
        (200, "text/html", b""),
        (200, "application/json", b"Content-Length: 1048577\r\n"),
    ],
)
def test_local_search_keeps_response_limits(research_module, network, status, media, headers):
    _, events = network(status=status, media=media, headers=headers)
    provider = research_module.SearxngSearchProvider("http://127.0.0.1:8888/search", allow_local=True)

    with pytest.raises(RuntimeFailure) as captured:
        provider.search(SearchRequest(operation_id=uuid4(), query="norma"))

    assert captured.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert events == [("socket", socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)]


def test_public_reader_extracts_text_and_declared_license(research_module, network):
    connection, _ = network(media="text/html; charset=UTF-8", body=b"""
        <html><head><title>Site</title><link rel="license" href="/terms"></head>
        <body><main><h1>Norma</h1><p>Tasa &amp; base</p><script>script content</script>
        <style>stylesheet</style><template>hidden template</template><p>Final</p></main></body></html>
    """)
    reader = research_module.PublicSourceReader(["tax.example"])

    result = reader.read("https://tax.example/regs#notice")

    assert result.url == "https://tax.example/regs#notice"
    assert result.evidence == "Norma Tasa & base Final"
    assert result.license == "https://tax.example/terms"
    assert result.retrieved_at.tzinfo == UTC
    assert bytes(connection.sent).startswith(b"GET /regs HTTP/1.1\r\n")


def test_public_reader_keeps_license_unknown_without_declaration(research_module, network):
    network(media="text/plain", body=b"Published material\n\nNo terms indicated")

    result = research_module.PublicSourceReader(["tax.example"]).read("https://tax.example/regs")

    assert result.evidence == "Published material No terms indicated"
    assert result.license is None


@pytest.mark.parametrize(
    "url",
    ["http://tax.example/regs", "https://different.example/regs",
     "https://docs.tax.example/regs", "https://tax.example:8080/regs",
     "http://127.0.0.1:8888/search"],
)
def test_public_reader_checks_exact_https_host_before_dns(research_module, network, url):
    _, events = network()

    with pytest.raises(RuntimeFailure) as captured:
        research_module.PublicSourceReader(["tax.example"]).read(url)

    assert captured.value.failure.code == ErrorCode.INVALID_INPUT
    assert not events


@pytest.mark.parametrize(
    "addresses",
    [["127.0.0.1"], ["93.184.216.34", "10.0.0.5"], ["224.0.0.1"], ["192.88.99.1"], ["3fff::1"]],
)
def test_public_reader_rejects_nonpublic_dns_before_connect(research_module, network, addresses):
    _, events = network(addresses=addresses)

    with pytest.raises(RuntimeFailure) as captured:
        research_module.PublicSourceReader(["tax.example"]).read("https://tax.example/regs")

    assert captured.value.failure.code == ErrorCode.INVALID_INPUT
    assert events == [("dns", "tax.example.", 443)]


@pytest.mark.parametrize(
    ("media", "body", "headers"),
    [
        ("text/plain", b"a" * (512 * 1024 + 1), b""),
        ("text/plain", b"a", b"Content-Length: 900000\r\n"),
        ("text/plain", b"a", b"Content-Encoding: gzip\r\n"),
        ("application/pdf", b"binary material", b""),
    ],
)
def test_public_reader_limits_body_types_and_sizes(research_module, network, media, body, headers):
    network(media=media, body=body, headers=headers)

    with pytest.raises(RuntimeFailure) as captured:
        research_module.PublicSourceReader(["tax.example"]).read("https://tax.example/regs")

    assert captured.value.failure.code == ErrorCode.INVALID_OUTPUT


def test_dns_failure_maps_to_unavailable(research_module, monkeypatch):
    def unavailable(*args, **kwargs):
        raise socket.gaierror("internal resolver information")

    monkeypatch.setattr(socket, "getaddrinfo", unavailable)

    with pytest.raises(RuntimeFailure) as captured:
        research_module.PublicSourceReader(["tax.example"]).read("https://tax.example/regs")

    assert captured.value.failure.code == ErrorCode.UNAVAILABLE
    assert captured.value.failure.retryable
    assert "internal resolver information" not in str(captured.value)


def test_request_timeout_covers_waiting_for_dns(research_module, monkeypatch):
    blocked = Event()

    def resolve(*args, **kwargs):
        assert blocked.wait(1), "resolver was left running by the test"
        return []

    monkeypatch.setattr(socket, "getaddrinfo", resolve)

    try:
        with pytest.raises(RuntimeFailure) as captured:
            research_module.PublicSourceReader(["tax.example"]).read("https://tax.example/regs", timeout=0.02)
    finally:
        blocked.set()

    assert captured.value.failure.code == ErrorCode.TIMEOUT
    assert captured.value.failure.retryable


@pytest.mark.parametrize("local_search", [False, True])
def test_request_timeout_interrupts_wait_for_headers(research_module, network, monkeypatch, local_search):
    connection, _ = network()
    monkeypatch.setattr(research_module, "Socket", FixtureSocket)

    def stalled_headers(mode):
        assert connection.shutdown_signal.wait(1), "The transport kept waiting for the server"
        return io.BytesIO()

    monkeypatch.setattr(connection, "makefile", stalled_headers)
    with pytest.raises(RuntimeFailure) as captured:
        if local_search:
            provider = research_module.SearxngSearchProvider("http://127.0.0.1:8888/search", allow_local=True)
            provider.search(SearchRequest(operation_id=uuid4(), query="norma", timeout_seconds=0.05))
        else:
            research_module.PublicSourceReader(["tax.example"]).read("https://tax.example/regs", timeout=0.05)

    assert captured.value.failure.code == ErrorCode.TIMEOUT
