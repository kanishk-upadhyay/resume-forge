"""Recruitee Public Offers API provider."""

import json
import urllib.request
from typing import Any, List, Optional
from .base import BaseATSProvider, DEFAULT_HEADERS, clean_html, match_location, match_role


class RecruiteeProvider(BaseATSProvider):
    """Recruitee JSON offers API provider (used by European startups and engineering orgs)."""
    name = "recruitee"

    def __init__(self, company_slug: str, company_name: Optional[str] = None):
        self.company_slug = company_slug
        self.company_name = company_name or company_slug.replace("-", " ").title()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        url = f"https://{self.company_slug}.recruitee.com/api/offers/"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for job in data.get("offers", []):
                    title = str(job.get("title") or "")
                    job_id = str(job.get("id") or job.get("slug") or "")
                    loc_name = str(job.get("location") or ("Remote" if job.get("remote") else "Unspecified"))
                    desc = clean_html(str(job.get("description") or "") + "\n" + str(job.get("requirements") or ""))
                    job_url = str(job.get("careers_url") or f"https://{self.company_slug}.recruitee.com/o/{job.get('slug', job_id)}")
                    apply_url = str(job.get("careers_apply_url") or job_url)

                    if not match_location(loc_name, location):
                        continue
                    if not match_role(title, role):
                        continue

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company=self.company_name,
                        ats_type="recruitee",
                        location=loc_name,
                        url=job_url,
                        apply_url=apply_url,
                        description=desc,
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings
