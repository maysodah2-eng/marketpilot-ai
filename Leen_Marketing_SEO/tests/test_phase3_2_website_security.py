"""Offline Phase 3.2 tests. All DNS and HTTP behavior is faked."""

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import sys
import socket
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from marketpilot.profiles import load_profile
from marketpilot.tools.website_fetcher import (
    MAX_RESPONSE_BYTES,
    MAX_CONCURRENT_DNS_RESOLUTIONS,
    WebsiteFetchError,
    WebsiteFetchResult,
    _PinnedHTTPConnection,
    _PinnedHTTPSConnection,
    fetch_homepage,
)
from marketpilot.tools.website_seo import audit_profile_website, resolve_profile_website
from marketpilot.profiles import EvidenceValue


checks = []


def check(name, condition):
    checks.append((name, bool(condition)))
    print(("PASS" if condition else "FAIL") + "  " + name)


class Headers:
    def __init__(self, values):
        self.values = {key.lower(): value for key, value in values.items()}

    def get(self, key, default=None):
        return self.values.get(key.lower(), default)


class FakeSocket:
    def __init__(self):
        self.timeouts = []
        self.connect_target = None

    def settimeout(self, value):
        self.timeouts.append(value)

    def connect(self, target):
        self.connect_target = target

    def close(self):
        pass


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b""):
        self.status = status
        self.headers = Headers(headers or {})
        self.body = body
        self.position = 0
        self.read_calls = 0

    def read(self, amount):
        self.read_calls += 1
        part = self.body[self.position:self.position + amount]
        self.position += len(part)
        return part

    def close(self):
        pass


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.sock = FakeSocket()
        self.calls = []
        self.closed = False

    def request(self, method, path, headers):
        self.calls.append((method, path, dict(headers)))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def fake_fetch(url, *, resolver=None, response=None, clock=None):
    response = response or FakeResponse(
        200, {"Content-Type": "text/html; charset=utf-8", "Content-Length": "20"}, b"<title>Fixture</title>"
    )
    connection = FakeConnection(response)
    factory_calls = []

    def factory(**kwargs):
        factory_calls.append(kwargs)
        return connection

    result = fetch_homepage(
        url, resolver=resolver or (lambda host: ["93.184.216.34"]),
        connection_factory=factory, clock=clock,
    )
    return result, connection, factory_calls


def expect_fetch_error(name, url, expected_code, resolver=None):
    try:
        fetch_homepage(url, resolver=resolver or (lambda host: ["93.184.216.34"]),
                       connection_factory=lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not connect")))
        caught = None
    except WebsiteFetchError as exc:
        caught = exc
    check(name, caught is not None and caught.code == expected_code)


for test_url, code, label in [
    ("file:///etc/passwd", "invalid_url", "rejects non-HTTP URL schemes"),
    ("https://user:pass@example.com/", "invalid_url", "rejects URL credentials"),
    ("http://example.com:8080/", "disallowed_port", "rejects non-standard ports"),
    ("http://127.0.0.1/", "blocked_destination", "rejects loopback IPv4"),
    ("http://10.1.2.3/", "blocked_destination", "rejects private IPv4"),
    ("http://169.254.169.254/", "blocked_destination", "rejects link-local metadata IP"),
    ("http://192.0.2.1/", "blocked_destination", "rejects reserved/documentation IPv4"),
    ("http://[::1]/", "blocked_destination", "rejects loopback IPv6"),
    ("http://[fe80::1]/", "blocked_destination", "rejects link-local IPv6"),
    ("http://192.31.196.1/", "blocked_destination", "rejects special-purpose AS112 IPv4"),
    ("http://[64:ff9b::a00:1]/", "blocked_destination", "rejects special-purpose NAT64 IPv6"),
    ("http://example.com\\@evil.example/", "invalid_url", "rejects parser-ambiguous backslashes"),
]:
    expect_fetch_error(label, test_url, code)

connection_attempts = []
release_slow_dns = Event()
slow_dns_started = []


def held_resolver(host):
    slow_dns_started.append(host)
    release_slow_dns.wait(1.0)
    return ["93.184.216.34"]


dns_timeout_results = []
for _ in range(MAX_CONCURRENT_DNS_RESOLUTIONS):
    try:
        fetch_homepage("https://public-example.com/", resolver=held_resolver, dns_timeout=0.01,
                       connection_factory=lambda **kwargs: connection_attempts.append(kwargs))
        dns_timeout_results.append(False)
    except WebsiteFetchError as exc:
        dns_timeout_results.append(exc.code == "dns_timeout")
    start_deadline = monotonic() + 0.2
    while len(slow_dns_started) < len(dns_timeout_results) and monotonic() < start_deadline:
        sleep(0.001)
try:
    fetch_homepage("https://public-example.com/", resolver=held_resolver, dns_timeout=0.01,
                   connection_factory=lambda **kwargs: connection_attempts.append(kwargs))
    overflow_rejected = False
except WebsiteFetchError as exc:
    overflow_rejected = exc.code == "dns_timeout"
started_at_capacity = len(slow_dns_started) == MAX_CONCURRENT_DNS_RESOLUTIONS
release_slow_dns.set()
slot_restored = False
restore_deadline = monotonic() + 1.0
while monotonic() < restore_deadline and not slot_restored:
    try:
        fetch_homepage("https://public-example.com/", resolver=lambda host: ["93.184.216.34"],
                       connection_factory=lambda **kwargs: (_ for _ in ()).throw(RuntimeError("stop after DNS")))
    except WebsiteFetchError as exc:
        slot_restored = exc.code == "connection_setup_failed"
        if not slot_restored and exc.code != "dns_timeout":
            break
    if not slot_restored:
        sleep(0.005)
check("DNS timeouts: worker count is bounded and capacity returns after slow lookups finish",
      all(dns_timeout_results) and overflow_rejected and started_at_capacity
      and slot_restored and not connection_attempts)

try:
    fetch_homepage("https://public-example.com/", resolver=lambda host: ["93.184.216.34", "10.0.0.5"],
                   connection_factory=lambda **kwargs: connection_attempts.append(kwargs))
    mixed_dns_rejected = False
except WebsiteFetchError as exc:
    mixed_dns_rejected = exc.code == "blocked_destination"
check("DNS: rejects a public hostname when any answer is non-public", mixed_dns_rejected and not connection_attempts)

try:
    fetch_homepage("https://public-example.com/", resolver=lambda host: ["not-an-ip"],
                   connection_factory=lambda **kwargs: connection_attempts.append(kwargs))
    invalid_dns_rejected = False
except WebsiteFetchError as exc:
    invalid_dns_rejected = exc.code == "dns_resolution_failed"
check("DNS: rejects malformed resolver answers before connecting", invalid_dns_rejected and not connection_attempts)

html = (b"<html><head><title>Fixture title</title>"
        b"<meta name='description' content='Fixture description'>"
        b"<link rel='canonical' href='../canonical'>"
        b"<meta name='robots' content='noindex,follow'>"
        b"<meta name='googlebot' content='noarchive'></head>"
        b"<body><h1>First heading</h1><h1>Second heading</h1></body></html>")
response = FakeResponse(200, {
    "Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(html)),
    "Cache-Control": "max-age=0", "X-Robots-Tag": "noindex", "Set-Cookie": "sensitive=hidden",
}, html)
result, connection, factory_calls = fake_fetch("https://public-example.com/products", response=response)
check("fetch: binds the connection factory to a validated numeric DNS address",
      factory_calls[0]["address"] == "93.184.216.34" and factory_calls[0]["host"] == "public-example.com")
check("fetch: uses GET, identity encoding, explicit host, and sends no cookies or credentials",
      connection.calls[0][0] == "GET" and connection.calls[0][2]["Host"] == "public-example.com"
      and connection.calls[0][2]["Accept-Encoding"] == "identity"
      and not any(key.lower() in {"cookie", "authorization", "proxy-authorization"}
                  for key in connection.calls[0][2]))
check("fetch: retains only allowlisted response headers", "set-cookie" not in result.headers
      and result.headers["x-robots-tag"] == "noindex")
check("fetch: applies bounded connect and read timeouts",
      factory_calls[0]["timeout"] <= 3.0 and all(timeout <= 4.0 for timeout in connection.sock.timeouts))

redirect = FakeResponse(302, {"Content-Type": "text/html", "Location": "http://127.0.0.1/admin"}, b"redirect")
redirect_result, redirect_connection, _ = fake_fetch("https://public-example.com/", response=redirect)
check("redirect: returns the 3xx status without following or exposing Location",
      redirect_result.redirect_not_followed and redirect_result.status_code == 302
      and "location" not in redirect_result.headers and len(redirect_connection.calls) == 1)

oversize_headers = FakeResponse(200, {"Content-Type": "text/html", "Content-Length": str(MAX_RESPONSE_BYTES + 1)}, b"")
try:
    fake_fetch("https://public-example.com/", response=oversize_headers)
    content_length_rejected = False
except WebsiteFetchError as exc:
    content_length_rejected = exc.code == "response_too_large" and oversize_headers.read_calls == 0
check("limits: rejects oversized Content-Length before reading the body", content_length_rejected)

oversize_stream = FakeResponse(200, {"Content-Type": "text/html"}, b"a" * (MAX_RESPONSE_BYTES + 1))
try:
    fake_fetch("https://public-example.com/", response=oversize_stream)
    streaming_size_rejected = False
except WebsiteFetchError as exc:
    streaming_size_rejected = exc.code == "response_too_large"
check("limits: stops chunked/streamed bodies at the configured maximum", streaming_size_rejected)

try:
    fake_fetch("https://public-example.com/", response=FakeResponse(200, {"Content-Type": "application/json"}, b"{}"))
    non_html_rejected = False
except WebsiteFetchError as exc:
    non_html_rejected = exc.code == "unsupported_content_type"
check("content type: accepts HTML only", non_html_rejected)

try:
    fake_fetch("https://public-example.com/", response=FakeResponse(200, {
        "Content-Type": "text/html", "Content-Encoding": "gzip",
    }, b"compressed"))
    encoding_rejected = False
except WebsiteFetchError as exc:
    encoding_rejected = exc.code == "unsupported_content_encoding"
check("content encoding: rejects compressed responses rather than expanding them", encoding_rejected)

timings = iter([0.0, 0.0, 13.0])
try:
    fake_fetch("https://public-example.com/", response=FakeResponse(200, {"Content-Type": "text/html"}, b""),
               clock=lambda: next(timings))
    request_timeout = False
except WebsiteFetchError as exc:
    request_timeout = exc.code == "request_timeout"
check("timeouts: enforces a total request deadline", request_timeout)


class BlockingConnection(FakeConnection):
    def __init__(self):
        super().__init__(FakeResponse(200, {"Content-Type": "text/html"}, b""))
        self.closed_event = Event()

    def request(self, method, path, headers):
        self.calls.append((method, path, dict(headers)))
        self.closed_event.wait(1.0)

    def close(self):
        self.closed = True
        self.closed_event.set()


blocking_connection = BlockingConnection()
factory_timeouts = []
started_at = monotonic()
with patch("marketpilot.tools.website_fetcher.REQUEST_TIMEOUT_SECONDS", 0.15):
    try:
        fetch_homepage(
            "https://public-example.com/",
            resolver=lambda host: (sleep(0.09), ["93.184.216.34"])[1],
            connection_factory=lambda **kwargs: (factory_timeouts.append(kwargs["timeout"]) or blocking_connection),
            dns_timeout=0.12,
        )
        end_to_end_timeout = False
    except WebsiteFetchError as exc:
        end_to_end_timeout = exc.code == "request_timeout"
elapsed = monotonic() - started_at
check("timeouts: DNS consumes the same deadline and a blocked request is closed on time",
      end_to_end_timeout and 0 < factory_timeouts[0] <= 0.08
      and 0.12 <= elapsed < 0.22 and blocking_connection.closed)

# Test that the concrete socket uses the validated numeric address, while TLS
# keeps the original host for SNI and certificate validation. No socket opens.
fake_socket = FakeSocket()
with patch("marketpilot.tools.website_fetcher.socket.socket", return_value=fake_socket) as socket_factory:
    pinned_http = _PinnedHTTPConnection("public-example.com", 80, "93.184.216.34", 2.0)
    pinned_http.connect()
    http_pinned = (socket_factory.call_args.args == (socket.AF_INET, socket.SOCK_STREAM)
                   and fake_socket.connect_target == ("93.184.216.34", 80))
    pinned_http.close()
check("pinning: HTTP socket dials the validated IP, not the hostname", http_pinned)

fake_raw_socket = FakeSocket()
fake_tls_context = Mock()
fake_tls_context.wrap_socket.return_value = FakeSocket()
with patch("marketpilot.tools.website_fetcher.socket.socket", return_value=fake_raw_socket) as socket_factory:
    pinned_https = _PinnedHTTPSConnection("public-example.com", 443, "93.184.216.34", 2.0)
    pinned_https._context = fake_tls_context
    pinned_https.connect()
    tls_pinned = (socket_factory.call_args.args == (socket.AF_INET, socket.SOCK_STREAM)
                  and fake_raw_socket.connect_target == ("93.184.216.34", 443)
                  and fake_tls_context.wrap_socket.call_args.kwargs["server_hostname"] == "public-example.com")
    pinned_https.close()
check("pinning: HTTPS keeps original host for TLS SNI over the pinned IP", tls_pinned)

fake_ipv6_socket = FakeSocket()
with patch("marketpilot.tools.website_fetcher.socket.socket", return_value=fake_ipv6_socket) as socket_factory:
    pinned_ipv6 = _PinnedHTTPConnection("public-example.com", 80, "2606:4700:4700::1111", 2.0)
    pinned_ipv6.connect()
    ipv6_pinned = (socket_factory.call_args.args == (socket.AF_INET6, socket.SOCK_STREAM)
                   and fake_ipv6_socket.connect_target == ("2606:4700:4700::1111", 80, 0, 0))
    pinned_ipv6.close()
check("pinning: IPv6 socket dials the validated numeric address", ipv6_pinned)

profile = load_profile("synthetic_cafe_test")
profile_url = replace(profile.website_url, value="https://cafe-profile-fixture.example.com/home",
                      status="verified", source="Synthetic unit test only")
verified_profile = replace(profile, website_url=profile_url)
fetch_calls = []


def injected_fetch(url):
    fetch_calls.append(url)
    body = (b"<title>Sample home</title><meta name='description' content='Sample description'>"
            b"<link rel='canonical' href='../home-canonical'><meta name='robots' content='noindex,follow'>"
            b"<body><h1>Sample heading</h1></body>")
    return WebsiteFetchResult(url, 200, "text/html", {
        "content-type": "text/html; charset=utf-8", "x-robots-tag": "noindex",
    }, body, False)


website_audit = audit_profile_website(verified_profile, fetcher=injected_fetch,
    now=lambda: datetime(2026, 1, 2, tzinfo=timezone.utc))
findings = website_audit["findings"]
check("HTML: extracts title, description, canonical, robots directives, H1, status, and headers",
      findings["title"]["value"] == "Sample home"
      and findings["meta_description"]["value"] == "Sample description"
      and findings["canonical_url"]["value"] == "https://cafe-profile-fixture.example.com"
      and findings["robots_meta"]["value"][0]["content"] == "noindex,follow"
      and findings["h1_headings"]["value"] == ["Sample heading"]
      and findings["http_status"]["value"] == 200
      and findings["x_robots_tag"]["value"] == "noindex")
check("HTML: findings include observation status and source URL",
      all(item["source_url"] == "https://cafe-profile-fixture.example.com"
          and item["status"] in {"observed", "missing", "not_specified"}
          for item in findings.values()))
canonical_with_secret = (b"<link rel='canonical' href='https://public-example.com/path?token=do-not-expose'>")
from marketpilot.tools.website_seo import _SEOHTMLParser
canonical_parser = _SEOHTMLParser()
canonical_parser.feed(canonical_with_secret.decode())
canonical_parser.close()
canonical_finding = canonical_parser.findings(profile_url.value, {})["canonical_url"]
check("HTML: canonical query values are not exposed", "do-not-expose" not in str(canonical_finding)
      and canonical_finding["value"] == "https://public-example.com")
check("scope: results do not claim Google ranking or indexing", "does not establish Google ranking or indexing" in website_audit["measurement_scope"])
check("isolation: fetcher receives only the selected profile URL", fetch_calls == [profile_url.value])

secret_exception = audit_profile_website(verified_profile,
    fetcher=lambda url: (_ for _ in ()).throw(RuntimeError("authorization=secret")))
check("errors: unexpected fetch details are sanitized", secret_exception["audit_status"] == "fetch_failed"
      and "secret" not in str(secret_exception))

secret_url = "https://user-secret:pass-secret@private-looking.example/path-secret?query-secret"
secret_profile = replace(profile, website_url=replace(
    profile.website_url, value=secret_url, status="verified",
    source="https://evidence.example/evidence-path?token=evidence-secret"))
secret_body = (b"<link rel='canonical' href='https://canonical-user:canonical-pass@canonical.example/"
               b"canonical-path-secret?canonical-query-secret'>")
secret_result = audit_profile_website(secret_profile, fetcher=lambda url: WebsiteFetchResult(
    url, 200, "text/html", {"content-type": "text/html"}, secret_body, False))
secret_values = ["user-secret", "pass-secret", "path-secret", "query-secret",
                 "canonical-user", "canonical-pass", "canonical-path-secret", "canonical-query-secret",
                 "evidence-path", "evidence-secret"]
check("URL output: profile userinfo, path, query, and canonical secrets are omitted",
      secret_result["website_url"] == "https://private-looking.example"
      and secret_result["findings"]["http_status"]["source_url"] == "https://private-looking.example"
      and secret_result["website_url_source"] == "company_profile.website_url"
      and all(value not in str(secret_result) for value in secret_values))

canonical_body = (b"<link rel='canonical' href='https://canonical.example/canonical-path-secret?canonical-query-secret'>")
canonical_result = audit_profile_website(verified_profile, fetcher=lambda url: WebsiteFetchResult(
    url, 200, "text/html", {"content-type": "text/html"}, canonical_body, False))
check("URL output: canonical findings expose the origin only",
      canonical_result["findings"]["canonical_url"]["value"] == "https://canonical.example"
      and "canonical-path-secret" not in str(canonical_result)
      and "canonical-query-secret" not in str(canonical_result))

missing_lemon = load_profile("lemon")
unverified_lemon = audit_profile_website(missing_lemon, fetcher=injected_fetch)
check("profile gate: confirmed missing LeMoN URL is not applicable and makes no fetch call",
      unverified_lemon["owner_confirmation_required"] is False
      and unverified_lemon["audit_status"] == "not_applicable"
      and unverified_lemon["resolution_status"] == "confirmed_no_website"
      and unverified_lemon["fetch_performed"] is False
      and fetch_calls == [profile_url.value])

unverified_profile = replace(profile, website_url=replace(
    profile.website_url, value="https://unverified.example", status="unverified",
    source="Synthetic test only"))
unverified_result = audit_profile_website(unverified_profile, fetcher=injected_fetch)
check("profile gate: unverified URL makes no DNS/HTTP fetch", unverified_result["owner_confirmation_required"]
      and unverified_result["fetch_performed"] is False and fetch_calls == [profile_url.value])

failed = sum(not passed for _, passed in checks)
print(f"TOTAL: PASS={len(checks) - failed}, FAIL={failed}, ERROR=0, SKIP=0")
raise SystemExit(1 if failed else 0)
