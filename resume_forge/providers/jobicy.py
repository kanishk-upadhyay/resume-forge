"""Jobicy Remote Jobs JSON API v2 provider (jobicy.com)."""

import json
import urllib.request
from typing import List, Any

from .base import BaseATSProvider, DEFAULT_HEADERS, clean_html, match_location, match_role


class JobicyProvider(BaseATSProvider):
    """Direct JSON provider for Jobicy's public remote-jobs API v2."""
    name = "jobicy"
    API_URL = "https://jobicy.com/api/v2/remote-jobs?count=50"

    def __init__(self, api_url: str = API_URL):
        self.api_url = api_url

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 20) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        seen_ids = set()
        req = urllib.request.Request(self.api_url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return postings

        for item in data.get("jobs", []):
            if not isinstance(item, dict):
                continue
            title = clean_html(item.get("jobTitle") or "")
            company = clean_html(item.get("companyName") or "")
            url = (item.get("url") or "").strip()
            if not title or not company or not url:
                continue

            geo = clean_html(item.get("jobGeo") or "Remote")
            loc_str = f"Remote ({geo})" if geo and "remote" not in geo.lower() else (geo or "Remote")

            if not match_location(loc_str, location):
                continue
            if not match_role(title, role):
                continue

            job_id = str(item.get("id") or url)
            if job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            desc = clean_html(item.get("jobDescription") or item.get("jobExcerpt") or "")
            postings.append(JobPosting(
                id=job_id,
                title=title,
                company=company,
                ats_type="jobicy",
                location=loc_str,
                url=url,
                apply_url=url,
                description=desc,
            ))
            if len(postings) >= limit:
                break

        return postings
