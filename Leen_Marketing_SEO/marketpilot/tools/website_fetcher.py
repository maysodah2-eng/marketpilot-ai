"""Bounded public-website fetcher with DNS validation and pinned connections.

Only one HTTP(S) homepage request is made. Redirects are returned to the caller
but never followed. Connections are opened to an already validated numeric IP,
while HTTPS still verifies the profile hostname for SNI and certificates.
"""

from dataclasses import dataclass
import http.client
import ipaddress
from queue import Empty, Queue
import re
import socket
import ssl
from threading import BoundedSemaphore, Thread, Timer
import time
from urllib.parse import urlsplit


MAX_URL_LENGTH = 8192
MAX_RESPONSE_BYTES = 1_048_576
CONNECT_TIMEOUT_SECONDS = 3.0
DNS_TIMEOUT_SECONDS = 3.0
REQUEST_TIMEOUT_SECONDS = 12.0
MAX_CONCURRENT_DNS_RESOLUTIONS = 4
READ_TIMEOUT_SECONDS = 4.0
READ_CHUNK_BYTES = 16_384
ALLOWED_PORTS = {"http": 80, "https": 443}
_DOMAIN_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$", re.IGNORECASE)
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_HTML_TYPES = {"text/html", "application/xhtml+xml"}
_SAFE_RESPONSE_HEADERS = {
    "cache-control", "content-language", "content-length", "content-type",
    "etag", "last-modified", "permissions-policy", "referrer-policy",
    "strict-transport-security", "x-content-type-options", "x-robots-tag",
}
_IPV4_SPECIAL_NETWORKS = tuple(ipaddress.ip_network(item) for item in (
    "192.0.0.0/24",       # IETF protocol assignments
    "192.0.2.0/24",       # documentation
    "192.31.196.0/24",    # AS112 service
    "192.52.193.0/24",    # AMT service
    "192.88.99.0/24",     # deprecated 6to4 relay anycast
    "198.18.0.0/15",      # benchmarking
    "198.51.100.0/24",    # documentation
    "203.0.113.0/24",     # documentation
    "192.175.48.0/24",    # AS112 service
    "240.0.0.0/4",         # reserved/future use
))
_IPV6_SPECIAL_NETWORKS = tuple(ipaddress.ip_network(item) for item in (
    "64:ff9b::/96",       # well-known NAT64 prefix
    "64:ff9b:1::/48",     # local-use NAT64 prefix
    "100::/64",           # discard-only
    "2001::/23",          # IETF protocol assignments
    "2001:db8::/32",      # documentation
    "2002::/16",          # 6to4 transition addresses
    "3fff::/20",          # documentation
))
_BLOCKED_DOMAIN_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa", ".onion", ".test", ".example", ".invalid", ".arpa")
_DNS_WORKER_SLOTS = BoundedSemaphore(MAX_CONCURRENT_DNS_RESOLUTIONS)


class WebsiteFetchError(Exception):
    """Safe, non-sensitive fetch error suitable for structured API output."""

    def __init__(self, code, message, *, request_started=False):
        super().__init__(message)
        self.code = code
        self.public_message = message
        self.request_started = request_started


@dataclass(frozen=True)
class WebsiteFetchResult:
    source_url: str
    status_code: int
    content_type: str
    headers: dict
    body: bytes
    redirect_not_followed: bool


@dataclass(frozen=True)
class _Target:
    scheme: str
    host: str
    port: int
    authority: str
    request_target: str


def _parse_target(url):
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        raise WebsiteFetchError("invalid_url", "The configured website URL is invalid or too long.")
    if any(ord(char) <= 0x20 or ord(char) == 0x7F for char in url) or "\\" in url:
        raise WebsiteFetchError("invalid_url", "The configured website URL contains invalid characters.")
    try:
        parsed = urlsplit(url)
        scheme = parsed.scheme.lower()
        if scheme not in ALLOWED_PORTS or parsed.username is not None or parsed.password is not None:
            raise ValueError
        if not parsed.netloc or parsed.fragment or parsed.query or parsed.netloc.endswith(":"):
            raise ValueError
        raw_host = parsed.hostname
        explicit_port = parsed.port
    except (ValueError, UnicodeError):
        raise WebsiteFetchError("invalid_url", "The configured website URL is malformed or uses a disallowed scheme.")
    if not raw_host or "%" in raw_host:
        raise WebsiteFetchError("invalid_url", "The configured website URL has an invalid host.")
    expected_port = ALLOWED_PORTS[scheme]
    if explicit_port is not None and explicit_port != expected_port:
        raise WebsiteFetchError("disallowed_port", "Only the standard HTTP or HTTPS port is allowed.")
    port = expected_port

    try:
        host_ip = ipaddress.ip_address(raw_host)
        host = host_ip.compressed.lower()
    except ValueError:
        try:
            host = raw_host.rstrip(".").encode("idna").decode("ascii").lower()
        except (UnicodeError, ValueError):
            raise WebsiteFetchError("invalid_host", "The configured website host is invalid.")
        labels = host.split(".")
        if (len(host) > 253 or len(labels) < 2 or any(not _DOMAIN_LABEL.fullmatch(label) for label in labels)
                or labels[-1].isdigit()):
            raise WebsiteFetchError("invalid_host", "The configured website host is invalid.")
        if host == "localhost" or host.endswith(_BLOCKED_DOMAIN_SUFFIXES):
            raise WebsiteFetchError("blocked_host", "Local or internal website hosts are not allowed.")
    else:
        host = host_ip.compressed.lower()

    path = parsed.path or "/"
    if not path.startswith("/"):
        raise WebsiteFetchError("invalid_url", "The configured website path is invalid.")
    request_target = path + ("?" + parsed.query if parsed.query else "")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in request_target):
        raise WebsiteFetchError("invalid_url", "The configured website path contains invalid characters.")
    if ":" in host:
        host_header = f"[{host}]"
    else:
        host_header = host
    if explicit_port is not None:
        host_header = f"{host_header}:{port}"
    return _Target(scheme, host, port, host_header, request_target)


def _is_public_address(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv4Address):
        if any(ip in network for network in _IPV4_SPECIAL_NETWORKS):
            return False
    else:
        if ip.ipv4_mapped is not None or ip.sixtofour is not None or ip.teredo is not None:
            return False
        if any(ip in network for network in _IPV6_SPECIAL_NETWORKS):
            return False
    return bool(ip.is_global and not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_reserved or ip.is_unspecified
    ))


def _system_resolver(host):
    """Resolve both address families; callers must validate every returned IP."""
    records = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(record[4][0] for record in records))


def _resolve_with_timeout(resolver, host, timeout):
    worker_deadline = time.monotonic() + timeout
    if timeout <= 0 or not _DNS_WORKER_SLOTS.acquire(timeout=timeout):
        raise WebsiteFetchError("dns_timeout", "Website DNS resolution exceeded its time limit.")
    result_queue = Queue(maxsize=1)
    remaining = worker_deadline - time.monotonic()
    if remaining <= 0:
        _DNS_WORKER_SLOTS.release()
        raise WebsiteFetchError("dns_timeout", "Website DNS resolution exceeded its time limit.")

    def run_resolution():
        try:
            result_queue.put((True, resolver(host)))
        except Exception:
            result_queue.put((False, None))
        finally:
            _DNS_WORKER_SLOTS.release()

    worker = Thread(target=run_resolution, name="marketpilot-dns-resolution", daemon=True)
    try:
        worker.start()
    except Exception:
        _DNS_WORKER_SLOTS.release()
        raise WebsiteFetchError("dns_resolution_failed", "The website host could not be safely resolved.")
    remaining = worker_deadline - time.monotonic()
    if remaining <= 0:
        raise WebsiteFetchError("dns_timeout", "Website DNS resolution exceeded its time limit.")
    try:
        ok, addresses = result_queue.get(timeout=remaining)
    except Empty:
        raise WebsiteFetchError("dns_timeout", "Website DNS resolution exceeded its time limit.")
    if not ok:
        raise WebsiteFetchError("dns_resolution_failed", "The website host could not be safely resolved.")
    return addresses


def _validated_addresses(host, resolver, dns_timeout=DNS_TIMEOUT_SECONDS):
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        addresses = [literal.compressed]
    else:
        addresses = _resolve_with_timeout(resolver, host, dns_timeout)
    if not isinstance(addresses, (list, tuple)) or not addresses:
        raise WebsiteFetchError("dns_resolution_failed", "The website host returned no usable addresses.")
    normalized = []
    for address in addresses:
        try:
            candidate = ipaddress.ip_address(address).compressed
        except (TypeError, ValueError):
            raise WebsiteFetchError("dns_resolution_failed", "The website host returned an invalid address.")
        if not _is_public_address(candidate):
            raise WebsiteFetchError("blocked_destination", "The website resolves to a non-public or special-purpose address.")
        if candidate not in normalized:
            normalized.append(candidate)
    return normalized


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host=host, port=port, timeout=timeout)
        self.connect_address = address

    def connect(self):
        address = ipaddress.ip_address(self.connect_address)
        family = socket.AF_INET6 if isinstance(address, ipaddress.IPv6Address) else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        self.sock = sock  # Publish before connect so the deadline watchdog can close it.
        destination = (self.connect_address, self.port, 0, 0) if family == socket.AF_INET6 else (self.connect_address, self.port)
        try:
            sock.connect(destination)
        except Exception:
            sock.close()
            self.sock = None
            raise


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host=host, port=port, timeout=timeout, context=ssl.create_default_context())
        self.connect_address = address

    def connect(self):
        address = ipaddress.ip_address(self.connect_address)
        family = socket.AF_INET6 if isinstance(address, ipaddress.IPv6Address) else socket.AF_INET
        raw_socket = socket.socket(family, socket.SOCK_STREAM)
        raw_socket.settimeout(self.timeout)
        self.sock = raw_socket  # Lets the deadline watchdog interrupt TLS negotiation.
        destination = (self.connect_address, self.port, 0, 0) if family == socket.AF_INET6 else (self.connect_address, self.port)
        try:
            raw_socket.connect(destination)
            # The TCP peer is the pinned IP; TLS still authenticates the profile hostname.
            self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            self.sock = None
            raise


def _default_connection_factory(*, scheme, host, port, address, timeout):
    connection_class = _PinnedHTTPSConnection if scheme == "https" else _PinnedHTTPConnection
    return connection_class(host, port, address, timeout)


def _safe_response_headers(headers):
    safe = {}
    for name in _SAFE_RESPONSE_HEADERS:
        try:
            value = headers.get(name)
        except AttributeError:
            value = None
        if isinstance(value, str):
            clean = " ".join(value.replace("\r", " ").replace("\n", " ").split())
            if clean:
                safe[name] = clean[:512]
    return safe


def fetch_homepage(url, *, resolver=None, connection_factory=None, clock=None,
                   dns_timeout=DNS_TIMEOUT_SECONDS):
    """Fetch one bounded HTML page, using only a validated, pinned IP address.

    DNS and connection creation can be injected so tests never contact a real
    website. No cookies, authentication, proxies, redirects, or caller headers
    are accepted.
    """
    now = clock or time.monotonic
    deadline = now() + REQUEST_TIMEOUT_SECONDS
    target = _parse_target(url)
    dns_budget = min(dns_timeout, deadline - now())
    if dns_budget <= 0:
        raise WebsiteFetchError("request_timeout", "The website request exceeded its time limit.")
    addresses = _validated_addresses(target.host, resolver or _system_resolver, dns_timeout=dns_budget)
    address = addresses[0]  # Every DNS answer was checked; connect only to this numeric IP.
    remaining = deadline - now()
    if remaining <= 0:
        raise WebsiteFetchError("request_timeout", "The website request exceeded its time limit.")
    factory = connection_factory or _default_connection_factory
    try:
        connection = factory(
            scheme=target.scheme, host=target.host, port=target.port,
            address=address, timeout=min(CONNECT_TIMEOUT_SECONDS, remaining),
        )
    except Exception:
        raise WebsiteFetchError("connection_setup_failed", "A safe website connection could not be created.")

    response = None
    request_started = False
    watchdog = Timer(remaining, connection.close)
    watchdog.daemon = True
    watchdog.start()
    try:
        remaining = deadline - now()
        if remaining <= 0:
            raise WebsiteFetchError("request_timeout", "The website request exceeded its time limit.")
        request_started = True
        connection.request("GET", target.request_target, headers={
            "Host": target.authority,
            "User-Agent": "MarketPilot-Website-Audit/1.0",
            "Accept": "text/html, application/xhtml+xml;q=0.9",
            "Accept-Encoding": "identity",
            "Connection": "close",
        })
        remaining = deadline - now()
        if remaining <= 0:
            raise WebsiteFetchError("request_timeout", "The website request exceeded its time limit.", request_started=True)
        if getattr(connection, "sock", None) is not None:
            connection.sock.settimeout(min(READ_TIMEOUT_SECONDS, remaining))
        response = connection.getresponse()
        status_code = int(response.status)
        headers = _safe_response_headers(response.headers)
        content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if status_code in _REDIRECT_STATUSES:
            return WebsiteFetchResult(url, status_code, content_type, headers, b"", True)
        if status_code < 200 or status_code >= 300:
            return WebsiteFetchResult(url, status_code, content_type, headers, b"", False)
        if content_type not in _HTML_TYPES:
            raise WebsiteFetchError("unsupported_content_type", "The website response is not HTML.", request_started=True)
        # Content-Encoding is intentionally not in the response-header allowlist.
        raw_encoding = response.headers.get("Content-Encoding", "identity")
        if not isinstance(raw_encoding, str) or raw_encoding.lower().strip() not in ("", "identity"):
            raise WebsiteFetchError("unsupported_content_encoding", "Compressed website responses are not accepted.", request_started=True)
        raw_length = response.headers.get("Content-Length")
        if raw_length is not None:
            try:
                declared_length = int(raw_length)
            except (TypeError, ValueError):
                raise WebsiteFetchError("invalid_content_length", "The website response has an invalid size header.", request_started=True)
            if declared_length < 0 or declared_length > MAX_RESPONSE_BYTES:
                raise WebsiteFetchError("response_too_large", "The website response exceeds the allowed size.", request_started=True)

        chunks, size = [], 0
        while size <= MAX_RESPONSE_BYTES:
            remaining = deadline - now()
            if remaining <= 0:
                raise WebsiteFetchError("request_timeout", "The website response exceeded its time limit.", request_started=True)
            if getattr(connection, "sock", None) is not None:
                connection.sock.settimeout(min(READ_TIMEOUT_SECONDS, remaining))
            chunk = response.read(min(READ_CHUNK_BYTES, MAX_RESPONSE_BYTES + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise WebsiteFetchError("response_too_large", "The website response exceeds the allowed size.", request_started=True)
        return WebsiteFetchResult(url, status_code, content_type, headers, b"".join(chunks), False)
    except WebsiteFetchError:
        raise
    except (OSError, TimeoutError, ssl.SSLError, http.client.HTTPException):
        if now() >= deadline:
            raise WebsiteFetchError("request_timeout", "The website request exceeded its time limit.", request_started=request_started)
        raise WebsiteFetchError("network_error", "The website could not be fetched safely.", request_started=request_started)
    except Exception:
        # Never echo low-level exceptions, headers, or connection state to callers.
        if now() >= deadline:
            raise WebsiteFetchError("request_timeout", "The website request exceeded its time limit.", request_started=request_started)
        raise WebsiteFetchError("network_error", "The website could not be fetched safely.", request_started=request_started)
    finally:
        watchdog.cancel()
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
        try:
            connection.close()
        except Exception:
            pass
