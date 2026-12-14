"""Live Job Description Ingestion and HTML/ATS Cleaning Utility."""

import ipaddress
import json
import re
import socket
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from typing import Optional


MAX_RESPONSE_BYTES = 2_000_000


def _reject_non_global(ip) -> None:
    if not ip.is_global:
        raise ValueError(f"Refusing to fetch non-public address: {ip}")


def _validate_public_url(url: str) -> None:
    """Rejects non-HTTP(S) schemes and loopback/private/link-local targets.

    This is a best-effort SSRF guard for the generic URL fetcher. DNS names are
    resolved and every returned address must be globally routable. Resolution
    failures are left to the HTTP client so offline tests and transient DNS
    errors still produce the caller's normal RuntimeError.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Only http(s) URLs are supported, got: {parsed.scheme or 'none'}")
    host = parsed.hostname
    if not host:
        raise ValueError("URL has no hostname")
    if host.lower() in {"localhost", "localhost.localdomain"} or host.lower().endswith(".localhost"):
        raise ValueError("Refusing to fetch localhost")

    try:
        _reject_non_global(ipaddress.ip_address(host))
        return
    except ValueError as exc:
        if "Refusing" in str(exc):
            raise
        # Not a literal IP; fall through to DNS validation.

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return
    for info in infos:
        addr = str(info[4][0]).split("%", 1)[0]
        try:
            _reject_non_global(ipaddress.ip_address(addr))
        except ValueError as exc:
            if "Refusing" in str(exc):
                raise
            continue


def _read_limited(resp) -> bytes:
    """Reads a response body, refusing anything larger than MAX_RESPONSE_BYTES."""
    declared = resp.headers.get("Content-Length") if getattr(resp, "headers", None) else None
    if declared:
        try:
            if int(declared) > MAX_RESPONSE_BYTES:
                raise RuntimeError(
                    f"Response too large ({declared} bytes > {MAX_RESPONSE_BYTES})"
                )
        except (TypeError, ValueError):
            pass
    body = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise RuntimeError(f"Response exceeded {MAX_RESPONSE_BYTES} bytes")
    return body


class _PublicOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Re-validates every redirect hop before the client follows it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_url(req, timeout: int):
    """Opens a request with redirect targets restricted to public addresses."""
    opener = urllib.request.build_opener(_PublicOnlyRedirectHandler)
    return opener.open(req, timeout=timeout)


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml,application/json;q=0.9,*/*;q=0.8"
}


def clean_html_to_text(html: str) -> str:
    """Strips markup, scripts, and navigation boilerplate, returning clean readable text."""
    # 1. Remove comments
    text = re.sub(r'<!--.*?-->', '', html, flags=re.DOTALL)
    # 2. Remove script and style elements
    text = re.sub(r'<(?:script|style|head|nav|footer|header|noscript)[^>]*>.*?</(?:script|style|head|nav|footer|header|noscript)>', '', text, flags=re.DOTALL | re.IGNORECASE)
    # 3. Replace break and list elements with newlines
    text = re.sub(r'<(?:br|p|div|li|h[1-6]|tr)[^>]*>', '\n', text, flags=re.IGNORECASE)
    # 4. Strip remaining HTML tags
    text = re.sub(r'<[^>]+>', ' ', text)
    # 5. Decode common HTML entities
    text = text.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'")
    # 6. Normalize whitespace
    lines = [line.strip() for line in text.splitlines()]
    non_empty = [l for l in lines if l]
    return "\n".join(non_empty)


def fetch_lever_job(url: str) -> Optional[str]:
    """Attempts to fetch structured job text from Lever public API."""
    m = re.search(r'jobs\.lever\.co/([^/]+)/([a-f0-9\-]+)', url)
    if not m:
        return None
    company, job_id = m.group(1), m.group(2)
    api_url = f"https://api.lever.co/v0/postings/{company}/{job_id}"
    req = urllib.request.Request(api_url, headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(_read_limited(resp).decode("utf-8"))
            title = data.get("text", "")
            desc = data.get("descriptionPlain", "") or data.get("description", "")
            lists = data.get("lists", [])
            reqs = []
            for lst in lists:
                reqs.append(lst.get("text", ""))
                reqs.append(lst.get("content", ""))
            return f"Role: {title}\nCompany: {company}\n\nDescription:\n{desc}\n\nRequirements:\n" + "\n".join(reqs)
    except Exception:
        return None


def fetch_greenhouse_job(url: str) -> Optional[str]:
    """Attempts to fetch structured job text from Greenhouse public API."""
    m = re.search(r'boards\.greenhouse\.io/([^/]+)/jobs/(\d+)', url) or re.search(r'job-boards\.greenhouse\.io/([^/]+)/jobs/(\d+)', url)
    if not m:
        return None
    board, job_id = m.group(1), m.group(2)
    api_url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
    req = urllib.request.Request(api_url, headers={"User-Agent": DEFAULT_HEADERS["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(_read_limited(resp).decode("utf-8"))
            title = data.get("title", "")
            content = data.get("content", "")
            plain = clean_html_to_text(content)
            return f"Role: {title}\nCompany: {board}\n\nDescription:\n{plain}"
    except Exception:
        return None


_DEADLINE_DATE_RE = (
    r"(?:\d{4}-\d{2}-\d{2}"
    r"|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?,?\s+\d{4})"
)
_DEADLINE_TEXT_RE = re.compile(
    r"(?:application(?:s)?\s+(?:deadline|(?:will\s+)?close[sd]?|closing)"
    r"|deadline\s+(?:to\s+apply|for\s+(?:this\s+)?(?:application|role|position))"
    r"|(?:applications?\s+)?(?:accepted|received)\s+until"
    r"|apply\s+by|closing\s+date"
    r"|submissions?\s+(?:will\s+)?close[sd]?)"
    r".{0,140}?(" + _DEADLINE_DATE_RE + r")",
    re.IGNORECASE | re.DOTALL,
)
_ASHBY_DEADLINE_RE = re.compile(r'"applicationDeadline"\s*:\s*"([^"]{4,64})"', re.IGNORECASE)
_VALID_THROUGH_RE = re.compile(r'"validThrough"\s*:\s*"([^"]{4,64})"', re.IGNORECASE)


def parse_deadline_value(value) -> Optional[str]:
    """Normalises an ATS deadline value (ISO timestamp or human date) to YYYY-MM-DD."""
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    iso = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
    candidate = None
    if iso:
        candidate = f"{iso.group(1)}-{iso.group(2)}-{iso.group(3)}"
    else:
        cleaned = re.sub(r"(\d{1,2})(?:st|nd|rd|th)\b", r"\1", raw, flags=re.IGNORECASE)
        cleaned = cleaned.replace(",", " ")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        for fmt in ("%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
            try:
                candidate = datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                continue
        if not candidate:
            return None
    try:
        parsed = datetime.strptime(candidate, "%Y-%m-%d")
    except ValueError:
        return None
    if not 2000 <= parsed.year <= 2100:
        return None
    return candidate


def extract_deadline_from_html(html: str) -> Optional[str]:
    """Extracts an application deadline from job-page markup.

    Prefers structured signals (Ashby's embedded ``applicationDeadline`` and
    schema.org ``validThrough``) before falling back to visible phrases such as
    "Applications close on ..." or "Apply by ...".
    """
    if not html:
        return None
    for pattern in (_ASHBY_DEADLINE_RE, _VALID_THROUGH_RE):
        match = pattern.search(html)
        if match:
            parsed = parse_deadline_value(match.group(1))
            if parsed:
                return parsed
    visible = clean_html_to_text(html)
    match = _DEADLINE_TEXT_RE.search(visible)
    if match:
        return parse_deadline_value(match.group(1))
    return None


def _get_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
    try:
        with _open_url(req, timeout=timeout) as resp:
            return json.loads(_read_limited(resp).decode("utf-8"))
    except Exception:
        return None


def fetch_job_deadline(url: str) -> Optional[str]:
    """Best-effort application-deadline lookup for a posting URL.

    Uses structured ATS fields when available (Greenhouse's API exposes
    ``application_deadline``; Ashby's posting page embeds
    ``applicationDeadline``) and otherwise scans the page for JSON-LD
    ``validThrough`` or explicit "apply by" text. Returns ``None`` when no
    deadline is published or the page cannot be read; never raises.
    """
    trimmed = (url or "").strip()
    if not trimmed.startswith(("http://", "https://")):
        return None
    try:
        _validate_public_url(trimmed)

        gh = re.search(
            r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/([^/]+)/jobs/(\d+)", trimmed
        )
        if gh:
            data = _get_json(
                f"https://boards-api.greenhouse.io/v1/boards/{gh.group(1)}/jobs/{gh.group(2)}"
            )
            if isinstance(data, dict):
                parsed = parse_deadline_value(data.get("application_deadline"))
                if parsed:
                    return parsed

        wd = re.search(
            r"https?://([^/]*\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Za-z]{2}/)?([^/]+)(/job/[^?#]+)",
            trimmed,
        )
        if wd:
            host, site, ext_path = wd.group(1), wd.group(2), wd.group(3)
            tenant = host.split(".")[0]
            data = _get_json(f"https://{host}/wday/cxs/{tenant}/{site}{ext_path}")
            if isinstance(data, dict):
                info = data.get("jobPostingInfo") or {}
                for key in ("endDate", "applicationDeadline", "postingEndDate"):
                    parsed = parse_deadline_value(info.get(key))
                    if parsed:
                        return parsed

        req = urllib.request.Request(trimmed, headers=DEFAULT_HEADERS)
        with _open_url(req, timeout=10) as resp:
            final_url = resp.geturl() if hasattr(resp, "geturl") else trimmed
            if isinstance(final_url, str):
                _validate_public_url(final_url)
            raw_html = _read_limited(resp).decode("utf-8", errors="ignore")
        return extract_deadline_from_html(raw_html)
    except Exception:
        return None


def fetch_job_description(target: str) -> str:
    """Resolves a JD input: fetches from URL, reads from local file, or returns raw string."""
    trimmed = (target or "").strip()
    if not trimmed:
        return ""

    # Check if target is a web URL
    if trimmed.startswith("http://") or trimmed.startswith("https://"):
        # Try specific ATS endpoints first
        lever_text = fetch_lever_job(trimmed)
        if lever_text:
            return lever_text

        greenhouse_text = fetch_greenhouse_job(trimmed)
        if greenhouse_text:
            return greenhouse_text

        # Generic web page fetch. Reject localhost/private targets and cap the
        # body size; this endpoint is reachable from the local Studio server.
        req = urllib.request.Request(trimmed, headers=DEFAULT_HEADERS)
        try:
            _validate_public_url(trimmed)
            with _open_url(req, timeout=15) as resp:
                final_url = resp.geturl() if hasattr(resp, "geturl") else trimmed
                if isinstance(final_url, str):
                    # Guard against a public URL redirecting into a private range.
                    _validate_public_url(final_url)
                raw_html = _read_limited(resp).decode("utf-8", errors="ignore")
                return clean_html_to_text(raw_html)
        except Exception as e:
            raise RuntimeError(f"Failed to fetch job description from URL '{trimmed}': {e}")

    # Check if target is a local file
    p = Path(trimmed)
    if p.exists() and p.is_file():
        return p.read_text(encoding="utf-8")

    # Otherwise, treat as raw text content
    return trimmed
