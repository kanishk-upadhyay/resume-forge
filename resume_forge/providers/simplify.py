"""SimplifyJobs Summer 2027 Internships JSON feed provider (non-US & Remote)."""

import json
import re
import urllib.request
from typing import List, Any

from .base import BaseATSProvider, DEFAULT_HEADERS, match_location, match_role, match_seniority

_US_ONLY_REMOTE_RE = re.compile(
    r'\bremote\b\s*(?:in|-|,)?\s*(?:u\.?s\.?a?|united\s+states)\b',
    re.IGNORECASE,
)
_BLOCKED_SPONSORSHIP_RE = re.compile(
    r'(?:does\s+not\s+offer\s+sponsorship|u\.?s\.?\s*citizenship|permanent\s+residen)',
    re.IGNORECASE,
)
_BLOCKED_COHORT_URL_RE = re.compile(r'(?:summer|winter|fall|spring)[-_ ]*202[456]\b', re.IGNORECASE)
_ALLOWED_CATEGORIES = {"software", "ai/ml/data", "hardware", "quant"}


def _is_early_career_only_query(role_query: str) -> bool:
    if not role_query:
        return True
    tokens = {t.strip().lower() for t in role_query.split(",") if t.strip()}
    return tokens.issubset({"intern", "internship", "student", "summer student", "co-op", "coop", "trainee"})


def _accepts_bachelors(degrees: Any) -> bool:
    if not isinstance(degrees, list) or not degrees:
        return True
    joined = " ".join(str(d).lower() for d in degrees)
    return ("bachelor" in joined) or ("undergrad" in joined) or ("bs" in joined) or ("b.s" in joined)


class SimplifyJobsProvider(BaseATSProvider):
    """Direct JSON provider for SimplifyJobs/Summer2027-Internships listings.json."""
    name = "simplify"
    FEED_URL = "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json"

    def __init__(self, feed_url: str = FEED_URL):
        self.feed_url = feed_url

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 30) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        seen_ids = set()
        req = urllib.request.Request(self.feed_url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return postings

        if not isinstance(data, list):
            return postings

        early_only = _is_early_career_only_query(role)

        for item in data:
            if not isinstance(item, dict):
                continue
            if not item.get("active") or not item.get("is_visible", True):
                continue

            category = (item.get("category") or "").strip().lower()
            if category not in _ALLOWED_CATEGORIES:
                continue

            sponsorship = (item.get("sponsorship") or "").strip()
            if _BLOCKED_SPONSORSHIP_RE.search(sponsorship):
                continue

            if not _accepts_bachelors(item.get("degrees")):
                continue

            title = (item.get("title") or "").strip()
            company = (item.get("company_name") or "").strip()
            url = (item.get("url") or "").strip()
            if not title or not company or not url:
                continue
            if _BLOCKED_COHORT_URL_RE.search(url) or _BLOCKED_COHORT_URL_RE.search(title):
                continue

            raw_locs = item.get("locations") or []
            if not isinstance(raw_locs, list):
                raw_locs = [str(raw_locs)]
            filtered_locs = [
                str(loc).strip()
                for loc in raw_locs
                if loc and str(loc).strip() and not _US_ONLY_REMOTE_RE.search(str(loc))
            ]
            if not filtered_locs:
                continue
            if not any(match_location(loc, location) for loc in filtered_locs):
                continue
            loc_str = ", ".join(filtered_locs)

            if not match_seniority(title, "all", role):
                continue
            if not early_only and not match_role(title, role):
                continue

            job_id = str(item.get("id") or url)
            if job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            terms = ", ".join(str(t) for t in (item.get("terms") or []))
            degrees = ", ".join(str(d) for d in (item.get("degrees") or []))
            desc = (
                f"{title} at {company} ({loc_str}). Category: {item.get('category', '')}. "
                f"Terms: {terms or 'Summer 2027'}. Degrees: {degrees or 'Unspecified'}. "
                f"Sponsorship: {sponsorship or 'Unspecified'}."
            ).strip()

            postings.append(JobPosting(
                id=job_id,
                title=title,
                company=company,
                ats_type="simplify",
                location=loc_str,
                url=url,
                apply_url=url,
                description=desc,
            ))
            if len(postings) >= limit:
                break

        return postings
