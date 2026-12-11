"""Search an approved SearXNG instance and read approved public text sources."""

import http.client
import ipaddress
import json
import math
import re
import socket
import ssl
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from datetime import UTC, datetime
from functools import partial
from html.parser import HTMLParser
from socket import socket as Socket
from threading import BoundedSemaphore, Event, Thread, Timer
from time import monotonic
from urllib.parse import SplitResult, quote, urlencode, urljoin, urlsplit

from pydantic import AwareDatetime

from .contracts import (
    Contract, ErrorCode, Failure, RuntimeFailure, SearchHit, SearchRequest, SearchResponse, Text,
)


_SEARCH_MAX_BYTES = 1024 * 1024
_SOURCE_MAX_BYTES = 512 * 1024
_MAX_EVIDENCE_CHARS = 4000
_MAX_URL_CHARS = 4096
_DNS_SLOTS = BoundedSemaphore(8)
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_LOCAL_SEARXNG_ENDPOINT = re.compile(r"http://127\.0\.0\.1:(?P<port>[1-9][0-9]{0,4})/search")
_IPV6_UNICAST = ipaddress.IPv6Network("2000::/3")
_IPV6_DOCUMENTATION = ipaddress.IPv6Network("3fff::/20")
_IPV4_PROTOCOL_ASSIGNMENTS = ipaddress.IPv4Network("192.0.0.0/24")
_IPV4_DEPRECATED_RELAY = ipaddress.IPv4Network("192.88.99.0/24")


class PublicEvidence(Contract):
    """Bounded, untrusted text with the URL and time of retrieval."""

    url: Text
    evidence: Text
    retrieved_at: AwareDatetime
    license: Text | None = None


def _failure(code: ErrorCode, message: str, *, retryable: bool = False) -> RuntimeFailure:
    return RuntimeFailure(Failure(code=code, message=message, retryable=retryable))


def _host_name(value: str) -> str:
    host = value.encode("idna").decode("ascii").lower()
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or labels[-1].isdigit() or not all(
        _HOST_LABEL.fullmatch(label) for label in labels
    ):
        raise ValueError("A fully qualified DNS hostname is required")
    return host


def _https_url(value: str) -> SplitResult:
    value.encode("utf-8")
    if len(value) > _MAX_URL_CHARS or any(
        char == "\\" or char.isspace() or ord(char) < 32 or 127 <= ord(char) <= 159 for char in value
    ):
        raise ValueError("Invalid HTTPS URL")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.netloc.lower() not in {
        parsed.hostname, f"{parsed.hostname}:443",
    } or parsed.path.startswith("//"):
        raise ValueError("Invalid HTTPS URL")
    return parsed._replace(netloc=_host_name(parsed.hostname))


def _remaining(deadline: float) -> float:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    return remaining


def _is_public_address(value: str) -> bool:
    address = ipaddress.ip_address(value)
    if not address.is_global or address.is_multicast or address.is_reserved:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        return (address in _IPV6_UNICAST and address not in _IPV6_DOCUMENTATION
                and address.sixtofour is None and address.teredo is None)
    return address not in _IPV4_PROTOCOL_ASSIGNMENTS and address not in _IPV4_DEPRECATED_RELAY


def _resolve(host: str, deadline: float):
    # The system DNS resolver has no per-call deadline. Bound both the caller's wait
    # and the number of outstanding lookups if the system resolver stalls.
    if not _DNS_SLOTS.acquire(timeout=_remaining(deadline)):
        raise TimeoutError
    result = Future()

    def lookup():
        try:
            result.set_result(socket.getaddrinfo(f"{host}.", 443, type=socket.SOCK_STREAM))
        except Exception as error:
            result.set_exception(error)
        finally:
            _DNS_SLOTS.release()

    try:
        Thread(target=lookup, daemon=True).start()
    except RuntimeError as error:
        _DNS_SLOTS.release()
        raise OSError from error

    records = result.result(timeout=_remaining(deadline))
    if not records:
        raise OSError
    addresses = [(family, kind, proto, peer) for family, kind, proto, _, peer in records]
    if any(not _is_public_address(peer[0]) for _, _, _, peer in addresses):
        raise _failure(ErrorCode.INVALID_INPUT, "El dominio no se resuelve únicamente a IP públicas.")
    return addresses


def _connect(host: str, deadline: float) -> ssl.SSLSocket:
    addresses = _resolve(host, deadline)
    context = ssl.create_default_context()
    last_error = None
    for family, kind, proto, peer in addresses:
        transport = socket.socket(family, kind, proto)
        try:
            transport.settimeout(_remaining(deadline))
            transport.connect(peer)
            transport.settimeout(_remaining(deadline))
            # Establish TCP to the validated numeric address, and verify TLS for the URL hostname.
            return context.wrap_socket(transport, server_hostname=host)
        except OSError as error:
            transport.close()
            last_error = error
    raise last_error


def _connect_loopback(port: int, deadline: float) -> Socket:
    transport = socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)
    try:
        transport.settimeout(_remaining(deadline))
        transport.connect(("127.0.0.1", port))
        return transport
    except OSError:
        transport.close()
        raise


def _interrupt(transport: Socket, expired: Event):
    expired.set()
    try:
        # Abort the underlying stream without changing SSL state while the caller reads.
        Socket.shutdown(transport, socket.SHUT_RDWR)
    except OSError:
        pass


def _check_status(status: int):
    if 200 <= status < 300:
        return
    if 300 <= status < 400:
        raise _failure(ErrorCode.INVALID_OUTPUT, "El servidor respondió con una redirección.")
    if status == 429:
        raise _failure(ErrorCode.QUOTA_EXHAUSTED, "El servidor limitó las solicitudes.", retryable=True)
    if status in {408, 504}:
        raise TimeoutError
    raise _failure(ErrorCode.UNAVAILABLE, "El servidor rechazó la solicitud.", retryable=status >= 500)


def _fetch(
    url: SplitResult, *, connect: Callable[[float], Socket], timeout: float, max_bytes: int,
    media_types: tuple[str, ...],
    form: dict[str, str] | None = None,
) -> tuple[bytes, str, str]:
    deadline = monotonic() + timeout
    target = quote(url.path or "/", safe="/%:@!$&'()*+,;=")
    if url.query:
        target += "?" + quote(url.query, safe="/%?:@!$&'()*+,;=")
    headers = {"Accept": ", ".join(media_types), "Accept-Encoding": "identity", "Connection": "close"}
    body = None
    if form is not None:
        body = urlencode(form).encode("ascii")
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    connection = http.client.HTTPConnection(url.netloc)
    connection.auto_open = False
    timer = None
    expired = Event()
    try:
        transport = connect(deadline)
        connection.sock = transport
        # Also bound the full exchange when intermediate reads keep resetting the socket timeout.
        timer = Timer(_remaining(deadline), _interrupt, args=(transport, expired))
        timer.daemon = True
        timer.start()
        connection.request("POST" if form is not None else "GET", target, body=body, headers=headers)
        with connection.getresponse() as response:
            _check_status(response.status)
            media = response.headers.get_content_type()
            encoding = response.getheader("Content-Encoding", "identity").strip().lower()
            if not response.getheader("Content-Type") or media not in media_types or encoding != "identity":
                raise _failure(ErrorCode.INVALID_OUTPUT, "El tipo de contenido recibido no está permitido.")
            length = response.length
            if length is not None and length > max_bytes:
                raise _failure(ErrorCode.INVALID_OUTPUT, "El contenido recibido supera el tamaño permitido.")
            contents = response.read(max_bytes + 1)
            _remaining(deadline)
            if len(contents) > max_bytes or (length is not None and len(contents) != length):
                raise _failure(ErrorCode.INVALID_OUTPUT, "El tamaño del contenido recibido no es válido.")
            return contents, media, response.headers.get_content_charset() or "utf-8"
    except (OSError, http.client.HTTPException) as error:
        if isinstance(error, TimeoutError) or expired.is_set() or monotonic() >= deadline:
            raise _failure(ErrorCode.TIMEOUT, "Se agotó el tiempo de la solicitud.", retryable=True) from None
        raise _failure(ErrorCode.UNAVAILABLE, "No se pudo conectar con el servidor.", retryable=True) from None
    finally:
        if timer is not None:
            timer.cancel()
        connection.close()


class _VisibleText(HTMLParser):
    _IGNORE = {"head", "noscript", "script", "style", "template", "title"}
    _SEPARATORS = {"article", "br", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "p", "section", "td", "th"}

    def __init__(self, source_url: str | None = None):
        super().__init__(convert_charrefs=True)
        self.source_url = source_url
        self.licenses: set[str] = set()
        self.parts: list[str] = []
        self.ignored_tags: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self._IGNORE:
            self.ignored_tags.append(tag)
        elif tag in self._SEPARATORS and not self.ignored_tags:
            self.parts.append(" ")
        if self.source_url is not None and tag in {"a", "link"} and (
            not self.ignored_tags or self.ignored_tags == ["head"]
        ):
            attributes = dict(attrs)
            href = attributes.get("href")
            if href and "license" in (attributes.get("rel") or "").lower().split():
                try:
                    license_url = _https_url(urljoin(self.source_url, href)).geturl()
                except ValueError:
                    return
                self.licenses.add(license_url)

    def handle_endtag(self, tag):
        if self.ignored_tags and tag == self.ignored_tags[-1]:
            self.ignored_tags.pop()
        elif tag in self._SEPARATORS and not self.ignored_tags:
            self.parts.append(" ")

    def handle_data(self, value):
        if not self.ignored_tags:
            self.parts.append(value)

    @property
    def text(self) -> str:
        return _normalize_text("".join(self.parts))


def _normalize_text(value: str) -> str:
    return " ".join(value.split()).encode("utf-8", errors="replace").decode("utf-8")


def _excerpt(value: str, limit: int) -> str:
    parser = _VisibleText()
    parser.feed(value[:limit * 4])
    parser.close()
    return parser.text[:limit]


def _search_hits(contents: bytes, limit: int) -> list[SearchHit]:
    try:
        response = json.loads(contents)
    except (ValueError, RecursionError):
        response = None
    results = response.get("results") if isinstance(response, dict) else None
    if not isinstance(results, list):
        raise _failure(ErrorCode.INVALID_OUTPUT, "SearXNG no devolvió una lista de resultados JSON.")
    if not results and response.get("unresponsive_engines"):
        raise _failure(ErrorCode.UNAVAILABLE, "SearXNG indicó motores de búsqueda sin respuesta.", retryable=True)

    hits = []
    urls = set()
    for result in results:
        if not isinstance(result, dict) or not isinstance(result.get("url"), str):
            continue
        try:
            url = _https_url(result["url"]).geturl()
        except ValueError:
            continue
        if url in urls or not isinstance(result.get("title"), str):
            continue
        title = _excerpt(result["title"], 200)
        if not title:
            continue
        content = result.get("content")
        excerpt = _excerpt(content, 1000) if isinstance(content, str) else ""
        hits.append(SearchHit(url=url, title=title, excerpt=excerpt))
        urls.add(url)
        if len(hits) == limit:
            break
    if results and not hits:
        raise _failure(ErrorCode.INVALID_OUTPUT, "SearXNG devolvió resultados sin fuentes HTTPS utilizables.")
    return hits


class SearxngSearchProvider:
    """SearXNG JSON adapter for an instance explicitly approved by the operator."""

    def __init__(self, endpoint: str, *, allow_local: bool = False):
        local = _LOCAL_SEARXNG_ENDPOINT.fullmatch(endpoint) if allow_local is True else None
        self._connect: Callable[[float], Socket]
        if local and (port := int(local["port"])) <= 65535:
            self._endpoint = urlsplit(endpoint)
            self._connect = partial(_connect_loopback, port)
            return
        try:
            self._endpoint = _https_url(endpoint)
            if "?" in endpoint or "#" in endpoint:
                raise ValueError("Unexpected search endpoint parameters")
        except ValueError:
            message = "Configura una URL HTTPS de SearXNG sin parámetros."
            if allow_local is True:
                message = "Configura una URL HTTPS de SearXNG sin parámetros o http://127.0.0.1:<puerto>/search."
            raise _failure(ErrorCode.INVALID_INPUT, message) from None
        self._connect = partial(_connect, self._endpoint.netloc)

    def search(self, request: SearchRequest) -> SearchResponse:
        contents, _, _ = _fetch(
            self._endpoint, connect=self._connect, timeout=request.timeout_seconds, max_bytes=_SEARCH_MAX_BYTES,
            media_types=("application/json",), form={"q": request.query, "format": "json"},
        )
        return SearchResponse(hits=_search_hits(contents, request.limit))


class PublicSourceReader:
    """Retrieve bounded text from an exact allowlist of DNS hostnames."""

    def __init__(self, allowed_hosts: Iterable[str]):
        try:
            self._allowed_hosts = frozenset(_host_name(host) for host in allowed_hosts)
        except ValueError:
            raise _failure(ErrorCode.INVALID_INPUT, "Configura nombres de dominio completos para la lectura.") from None

    def read(self, url: str, *, timeout: float = 10) -> PublicEvidence:
        try:
            parsed = _https_url(url)
        except ValueError:
            raise _failure(ErrorCode.INVALID_INPUT, "La dirección de la fuente debe ser una URL HTTPS válida.") from None
        if parsed.netloc not in self._allowed_hosts:
            raise _failure(ErrorCode.INVALID_INPUT, "El dominio no está autorizado para la lectura.")
        if not math.isfinite(timeout) or not 0 < timeout <= 3600:
            raise _failure(ErrorCode.INVALID_INPUT, "El tiempo de lectura debe estar entre 0 y 3600 segundos.")
        contents, media, charset = _fetch(
            parsed, connect=partial(_connect, parsed.netloc), timeout=timeout,
            max_bytes=_SOURCE_MAX_BYTES, media_types=("text/html", "text/plain"),
        )
        try:
            text = contents.decode(charset, errors="replace")
        except (LookupError, UnicodeError):
            raise _failure(ErrorCode.INVALID_OUTPUT, "La fuente usa una codificación de texto incompatible.") from None
        license_url = None
        if media == "text/html":
            parser = _VisibleText(parsed.geturl())
            parser.feed(text)
            parser.close()
            evidence = parser.text
            if len(parser.licenses) == 1:
                license_url = parser.licenses.pop()
        else:
            evidence = _normalize_text(text)
        if not evidence:
            raise _failure(ErrorCode.INVALID_OUTPUT, "La fuente no contiene texto disponible.")
        return PublicEvidence(
            url=parsed.geturl(), evidence=evidence[:_MAX_EVIDENCE_CHARS],
            retrieved_at=datetime.now(UTC), license=license_url,
        )
