"""Sarthzk India/Remote Internship Tracker feed provider."""

import json
import re
import urllib.request
from typing import List, Any

from .base import BaseATSProvider, DEFAULT_HEADERS, match_location, match_role, match_seniority

_US_ONLY_REMOTE_RE = re.compile(r'\bremote\b.*\b(?:u\.?s\.?a?|united\s+states)\b', re.IGNORECASE)
_ALLOWED_CATEGORIES = {"swe", "data_ml", "core", "hardware", "quant", "product", "other"}
# Trackers frequently label IT/PLM/IAM/support roles as "swe". These are not
# software-engineering internships and skew engineering-only hunts.
_NON_ENGINEERING_TITLE_RE = re.compile(
    r'^\s*(?:it|plm|iam|sap|erp|servicenow|salesforce)\b'
    r'|\b(?:service\s*desk|help\s*desk|technical\s+support|desktop\s+support|'
    r'business\s+analyst|data\s+entry|recruiter|human\s+resources)\b',
    re.IGNORECASE,
)


def _is_early_career_only_query(role_query: str) -> bool:
    if not role_query:
        return True
    tokens = {t.strip().lower() for t in role_query.split(",") if t.strip()}
    return tokens.issubset({"intern", "internship", "student", "summer student", "co-op", "coop", "trainee"})


class SarthzkTrackerProvider(BaseATSProvider):
    """Direct JSON provider for Sarthzk/internship-tracker (India & Remote roles)."""
    name = "sarthzk"
    FEED_URL = "https://raw.githubusercontent.com/Sarthzk/internship-tracker/main/data/listings.json"

    def __init__(self, feed_url: str = FEED_URL):
        self.feed_url = feed_url

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 30) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        seen_ids = set()
        req = urllib.request.Request(self.feed_url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return postings

        if not isinstance(data, list):
            return postings

        early_only = _is_early_career_only_query(role)

        for item in data:
            if not isinstance(item, dict):
                continue
            if (item.get("status") or "").lower() != "open":
                continue

            title = (item.get("title") or "").strip()
            company = (item.get("company") or "").strip()
            url = (item.get("url") or "").strip()
            if not title or not company or not url:
                continue

            category = (item.get("category") or "other").lower()
            if category not in _ALLOWED_CATEGORIES:
                continue
            # Drop tracker rows mislabeled "swe" that are actually IT/PLM/IAM
            # or business-support internships (e.g. Johnson Controls IT Intern).
            if category == "swe" and _NON_ENGINEERING_TITLE_RE.search(title):
                continue

            raw_locs = item.get("locations")
            is_remote = bool(item.get("is_remote"))
            if isinstance(raw_locs, list) and raw_locs:
                loc_list = [str(loc).strip() for loc in raw_locs if loc and str(loc).strip()]
            else:
                loc_list = ["Remote"] if is_remote else ["India"]

            filtered_locs = [loc for loc in loc_list if not _US_ONLY_REMOTE_RE.search(loc)]
            if not filtered_locs:
                continue
            loc_str = ", ".join(filtered_locs)

            if not match_location(loc_str, location):
                continue

            if not match_seniority(title, "all", role):
                continue
            if not early_only and not match_role(title, role):
                continue

            job_id = str(item.get("id") or item.get("external_id") or url)
            if job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            enrichment = item.get("enrichment")
            extra_notes = ""
            if isinstance(enrichment, dict):
                extra_notes = " ".join(f"{k}: {v}" for k, v in enrichment.items() if v)
            elif isinstance(enrichment, str):
                extra_notes = enrichment

            desc = (
                f"{title} at {company} ({loc_str}). Category: {category}. "
                f"Source: Sarthzk Internship Tracker ({item.get('source', 'tracker')}). {extra_notes}"
            ).strip()

            postings.append(JobPosting(
                id=job_id,
                title=title,
                company=company,
                ats_type="sarthzk",
                location=loc_str,
                url=url,
                apply_url=url,
                description=desc,
            ))
            if len(postings) >= limit:
                break

        return postings
