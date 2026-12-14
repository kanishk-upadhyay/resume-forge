"""Rippling ATS Public Board API provider."""

import json
import urllib.request
from typing import Any, List, Optional
from .base import BaseATSProvider, DEFAULT_HEADERS, clean_html, match_location, match_role


class RipplingProvider(BaseATSProvider):
    """Rippling ATS public board JSON API provider."""
    name = "rippling"

    def __init__(self, board_slug: str, company_name: Optional[str] = None):
        self.board_slug = board_slug
        self.company_name = company_name or board_slug.replace("-", " ").title()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        url = f"https://api.rippling.com/platform/api/ats/v1/board/{self.board_slug}/jobs"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                jobs = json.loads(resp.read().decode("utf-8"))
                if isinstance(jobs, dict):
                    jobs = jobs.get("items") or jobs.get("jobs") or []
                for job in jobs:
                    title = str(job.get("name") or job.get("title") or "")
                    job_id = str(job.get("uuid") or job.get("id") or "")
                    wl = job.get("workLocation") or {}
                    loc_name = str(wl.get("label") or job.get("location") or "Unspecified")
                    job_url = str(job.get("url") or f"https://ats.rippling.com/{self.board_slug}/jobs/{job_id}")
                    desc = clean_html(str(job.get("description") or ""))

                    if not match_location(loc_name, location):
                        continue
                    if not match_role(title, role):
                        continue

                    postings.append(JobPosting(
                        id=job_id or title,
                        title=title,
                        company=self.company_name,
                        ats_type="rippling",
                        location=loc_name,
                        url=job_url,
                        apply_url=job_url,
                        description=desc,
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings
