"""Workable Public Jobs API v3 provider."""

import json
import urllib.request
from typing import Any, List, Optional
from .base import BaseATSProvider, DEFAULT_HEADERS, clean_html, match_location, match_role


class WorkableProvider(BaseATSProvider):
    """Workable public v3 JSON jobs API provider."""
    name = "workable"

    def __init__(self, account_slug: str, company_name: Optional[str] = None):
        self.account_slug = account_slug
        self.company_name = company_name or account_slug.replace("-", " ").title()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        url = f"https://apply.workable.com/api/v3/accounts/{self.account_slug}/jobs"
        headers = {**DEFAULT_HEADERS, "Content-Type": "application/json"}
        req = urllib.request.Request(url, data=b"{}", headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for job in data.get("results", []):
                    title = str(job.get("title") or "")
                    shortcode = str(job.get("shortcode") or job.get("id") or "")
                    loc_obj = job.get("location") or {}
                    loc_parts = [loc_obj.get("city"), loc_obj.get("country")]
                    loc_name = ", ".join(p for p in loc_parts if p) or ("Remote" if job.get("remote") else "Unspecified")
                    job_url = f"https://apply.workable.com/{self.account_slug}/j/{shortcode}/" if shortcode else ""
                    desc = clean_html(str(job.get("description") or ""))

                    if not match_location(loc_name, location):
                        continue
                    if not match_role(title, role):
                        continue

                    postings.append(JobPosting(
                        id=shortcode or title,
                        title=title,
                        company=self.company_name,
                        ats_type="workable",
                        location=loc_name,
                        url=job_url,
                        apply_url=f"{job_url}apply/" if job_url else "",
                        description=desc,
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings
