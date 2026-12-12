"""Profile-scoped website URL resolution and bounded homepage HTML analysis."""

from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from marketpilot.tools.website_fetcher import WebsiteFetchError, fetch_homepage


def resolve_profile_website(profile):
    """Return the selected company's configured website and verification state.

    This helper intentionally performs no network access. A later phase can use
    only a verified URL returned here as its fetch target. The source field is a
    stable profile-field reference; raw evidence text is not exposed to callers.
    """
    evidence = profile.website_url
    url = evidence.value if isinstance(evidence.value, str) and evidence.value.strip() else None
    is_verified = url is not None and evidence.status == "verified"
    confirmed_absence = url is None and evidence.status == "verified"
    setup_status = (
        "verified" if is_verified else
        "not_applicable" if confirmed_absence else
        "not_configured" if url is None else
        "needs_setup"
    )
    return {
        "company_id": profile.company_id,
        "setup_status": setup_status,
        "website_url": url,
        "website_url_status": evidence.status,
        "website_url_source": "company_profile.website_url" if evidence.source is not None else None,
        "website_url_verified_at": evidence.verified_at,
        "resolution_status": (
            "verified_target_ready" if is_verified else
            "confirmed_no_website" if confirmed_absence else
            "owner_confirmation_required"
        ),
        "owner_confirmation_required": not (is_verified or confirmed_absence),
        "fetch_performed": False,
        "note": "Phase 3.1 resolves profile data only; no website request or SEO audit was performed.",
    }


_MAX_EXTRACTED_TEXT = 2000
_MAX_H1_COUNT = 20


def _text(value, limit=_MAX_EXTRACTED_TEXT):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


class _SEOHTMLParser(HTMLParser):
    """Extract a small set of head and heading signals without executing HTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._title_depth = 0
        self._h1_depth = 0
        self._title_parts = []
        self._current_h1 = []
        self._h1s = []
        self._descriptions = []
        self._canonicals = []
        self._robots = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attributes = {str(key).lower(): value for key, value in attrs if key}
        if tag == "title":
            self._title_depth += 1
        elif tag == "h1" and len(self._h1s) < _MAX_H1_COUNT:
            if self._h1_depth == 0:
                self._current_h1 = []
            self._h1_depth += 1
        elif tag == "meta":
            name = (attributes.get("name") or "").strip().lower()
            content = _text(attributes.get("content"))
            if name == "description":
                self._descriptions.append(content)
            elif name in {"robots", "googlebot", "googlebot-news"}:
                self._robots.append({"name": name, "content": content})
        elif tag == "link":
            rel = (attributes.get("rel") or "").lower().split()
            href = _text(attributes.get("href"), 4096)
            if "canonical" in rel and href:
                self._canonicals.append(href)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title" and self._title_depth:
            self._title_depth -= 1
        elif tag == "h1" and self._h1_depth:
            self._h1_depth -= 1
            if self._h1_depth == 0:
                heading = _text(" ".join(self._current_h1), 512)
                if heading and len(self._h1s) < _MAX_H1_COUNT:
                    self._h1s.append(heading)
                self._current_h1 = []

    def handle_data(self, data):
        if self._title_depth:
            self._title_parts.append(data)
        if self._h1_depth and len(self._h1s) < _MAX_H1_COUNT:
            self._current_h1.append(data)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def findings(self, source_url, response_headers):
        title = _text(" ".join(self._title_parts))
        description = next((item for item in self._descriptions if item), None)
        canonical_raw = next((item for item in self._canonicals if item), None)
        canonical = None
        canonical_status = "missing"
        if canonical_raw:
            candidate = urljoin(source_url, canonical_raw)
            try:
                parsed = urlsplit(candidate)
                if parsed.scheme.lower() in {"http", "https"} and parsed.hostname and not parsed.username and not parsed.password:
                    # Paths and query strings can contain tokens or identifiers.
                    canonical = _safe_url_for_output(candidate)
                    canonical_status = "observed" if canonical != "<configured URL redacted>" else "invalid"
                else:
                    canonical_status = "invalid"
            except ValueError:
                canonical_status = "invalid"

        x_robots = response_headers.get("x-robots-tag")
        return {
            "title": _finding("observed" if title else "missing", title or None, source_url),
            "meta_description": _finding("observed" if description else "missing", description, source_url),
            "canonical_url": _finding(canonical_status, canonical, source_url),
            "robots_meta": _finding("observed" if self._robots else "not_specified", self._robots, source_url),
            "h1_headings": _finding("observed" if self._h1s else "missing", self._h1s, source_url),
            "x_robots_tag": _finding("observed" if x_robots else "not_specified", x_robots, source_url),
        }


def _finding(status, value, source_url):
    return {"status": status, "value": value, "source_url": source_url}


def _safe_url_for_output(url):
    """Return a URL origin only; paths, query values, and userinfo are omitted."""
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return "<configured URL redacted>"
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
        if parsed.port is not None:
            host = f"{host}:{parsed.port}"
        return f"{parsed.scheme.lower()}://{host}"
    except ValueError:
        return "<configured URL redacted>"


def _observed_at(now=None):
    observed = (now or (lambda: datetime.now(timezone.utc)))()
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    return observed.astimezone(timezone.utc).isoformat()


def _decode_html(body, content_type):
    charset = "utf-8"
    for part in content_type.split(";")[1:]:
        key, separator, value = part.strip().partition("=")
        if separator and key.lower() == "charset":
            candidate = value.strip().strip("\"'")
            if 0 < len(candidate) <= 40:
                charset = candidate
            break
    try:
        return body.decode(charset, errors="replace")
    except (LookupError, UnicodeError):
        return body.decode("utf-8", errors="replace")


def audit_profile_website(profile, *, fetcher=None, now=None):
    """Audit one homepage from the selected profile; never accepts a URL override."""
    resolved = resolve_profile_website(profile)
    base = {
        **resolved,
        "website_url": _safe_url_for_output(resolved["website_url"]),
        "observed_at": None,
        "audit_status": "owner_confirmation_required",
        "http_status": None,
        "response_headers": {},
        "findings": {},
        "measurement_scope": "Observed HTTP/HTML signals only; this does not establish Google ranking or indexing.",
    }
    if resolved["owner_confirmation_required"]:
        return base

    if resolved["resolution_status"] == "confirmed_no_website":
        base.update({
            "audit_status": "not_applicable",
            "fetch_performed": False,
            "note": "The business owner confirmed that the business has no website; no website audit or network request is applicable.",
        })
        return base

    observed_at = _observed_at(now)
    base["observed_at"] = observed_at
    try:
        response = (fetcher or fetch_homepage)(resolved["website_url"])
    except WebsiteFetchError as exc:
        base.update({
            "audit_status": "fetch_blocked" if not exc.request_started else "fetch_failed",
            "fetch_performed": exc.request_started,
            "fetch_error": {"code": exc.code, "message": exc.public_message},
        })
        return base
    except Exception:
        # Avoid forwarding parser/fetcher internals, which can include headers,
        # addresses, or other sensitive transport details.
        base.update({
            "audit_status": "fetch_failed",
            "fetch_performed": True,
            "fetch_error": {
                "code": "website_audit_failed",
                "message": "The website could not be analyzed safely.",
            },
        })
        return base

    # Attribute findings to the selected profile origin, never to a URL echoed
    # by a response adapter or to a path that could contain a secret.
    source_url = _safe_url_for_output(resolved["website_url"])
    base.update({
        "fetch_performed": True,
        "http_status": response.status_code,
        "response_headers": {
            key: _finding("observed", value, source_url)
            for key, value in response.headers.items()
        },
    })
    base["findings"]["http_status"] = _finding("observed", response.status_code, source_url)

    if response.redirect_not_followed:
        base["audit_status"] = "redirect_not_followed"
        base["findings"]["redirect"] = _finding("not_followed", True, source_url)
        return base
    if response.status_code < 200 or response.status_code >= 300:
        base["audit_status"] = "http_error_status"
        return base

    try:
        parser = _SEOHTMLParser()
        parser.feed(_decode_html(response.body, response.headers.get("content-type", response.content_type)))
        parser.close()
        base["findings"].update(parser.findings(source_url, response.headers))
    except Exception:
        base["audit_status"] = "parse_failed"
        base["fetch_error"] = {
            "code": "html_parse_failed",
            "message": "The website HTML could not be analyzed safely.",
        }
        return base
    base["audit_status"] = "observed"
    return base
