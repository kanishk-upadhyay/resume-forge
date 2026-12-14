"""Workday CXS REST API provider."""

import json
import urllib.request
from typing import List, Optional, Any
from .base import BaseATSProvider, DEFAULT_HEADERS, match_location, match_role


class WorkdayProvider(BaseATSProvider):
    """Workday modern CXS REST API provider (e.g. Red Hat, Samsung, Nvidia, etc.)."""
    name = "workday"

    COMMUNITY_PRESETS = {
        "redhat": {
            "name": "Red Hat",
            "host": "redhat.wd5.myworkdayjobs.com",
            "site": "Jobs"
        },
        "samsung": {
            "name": "Samsung Electronics",
            "host": "sec.wd3.myworkdayjobs.com",
            "site": "Samsung_Careers"
        },
        "sec": {
            "name": "Samsung Electronics",
            "host": "sec.wd3.myworkdayjobs.com",
            "site": "Samsung_Careers"
        },
        "nvidia": {
            "name": "NVIDIA",
            "host": "nvidia.wd5.myworkdayjobs.com",
            "site": "NVIDIAExternalCareerSite"
        },
        "postman": {
            "name": "Postman",
            "host": "postman.wd108.myworkdayjobs.com",
            "site": "careers"
        },
        "browserstack": {
            "name": "BrowserStack",
            "host": "browserstack.wd3.myworkdayjobs.com",
            "site": "External"
        },
        "cisco": {
            "name": "Cisco",
            "host": "cisco.wd5.myworkdayjobs.com",
            "site": "Cisco_Careers"
        },
        "intel": {
            "name": "Intel",
            "host": "intel.wd1.myworkdayjobs.com",
            "site": "External"
        },
        "sprinklr": {
            "name": "Sprinklr",
            "host": "sprinklr.wd1.myworkdayjobs.com",
            "site": "careers"
        },
        "cohesity": {
            "name": "Cohesity",
            "host": "cohesity.wd5.myworkdayjobs.com",
            "site": "Cohesity_Careers"
        },
        "marvell": {
            "name": "Marvell",
            "host": "marvell.wd1.myworkdayjobs.com",
            "site": "MarvellCareers"
        },
        "cadence": {
            "name": "Cadence",
            "host": "cadence.wd1.myworkdayjobs.com",
            "site": "External_Careers"
        },
    }

    def __init__(self,
                 company_identifier: str,
                 host: Optional[str] = None,
                 site: Optional[str] = None,
                 company_name: Optional[str] = None):
        preset = self.COMMUNITY_PRESETS.get(company_identifier.lower().strip(), {})
        self.company_id = company_identifier
        self.host = host or preset.get("host")
        self.site = site or preset.get("site")
        self.company_name = company_name or preset.get("name") or company_identifier.capitalize()

    @staticmethod
    def _build_search_queries(role: str, location: str) -> List[str]:
        if not role:
            return [""]
        if "," not in role:
            return [role.strip()]
        role_tokens = [t.strip().lower() for t in role.split(",") if t.strip()]
        has_intern = any(t in ("intern", "internship") for t in role_tokens)
        has_student = any(t in ("student", "summer student") for t in role_tokens)
        queries: List[str] = []
        if "india" in (location or "").lower():
            if has_intern:
                queries.append("intern india")
            if has_student:
                queries.append("student india")
        if has_intern:
            queries.append("intern")
        elif has_student:
            queries.append("student")
        elif role_tokens:
            queries.append(role_tokens[0])
        return queries or [""]

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        if not self.host or not self.site:
            return postings

        seen_keys = set()
        url = f"https://{self.host}/wday/cxs/{self.host.split('.')[0]}/{self.site}/jobs"
        headers = dict(DEFAULT_HEADERS)
        headers["Content-Type"] = "application/json"

        page_size = 20
        max_pages = 3
        for search_query in self._build_search_queries(role, location):
            if len(postings) >= limit:
                break
            for page in range(max_pages):
                if len(postings) >= limit:
                    break
                body_bytes = json.dumps({
                    "appliedFacets": {},
                    "limit": page_size,
                    "offset": page * page_size,
                    "searchText": search_query
                }).encode("utf-8")

                req = urllib.request.Request(url, data=body_bytes, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                except Exception:
                    break

                job_postings = data.get("jobPostings", [])
                if not job_postings:
                    break

                for job in job_postings:
                    title = job.get("title", "")
                    job_path = job.get("externalPath", "")
                    job_id = job.get("bulletFields", [None])[0] if job.get("bulletFields") else ""
                    if not job_id and job_path:
                        job_id = job_path.split("/")[-1].split("?")[0]
                    loc = job.get("locationsText", "") or "Unspecified"

                    dedup_key = (str(job_id), job_path)
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    if not match_location(loc, location):
                        continue
                    if not match_role(title, role):
                        continue

                    clean_path = job_path.lstrip("/")
                    full_url = f"https://{self.host}/en-US/{self.site}/{clean_path}" if not clean_path.startswith("http") else clean_path
                    apply_url = f"{full_url}/apply"

                    postings.append(JobPosting(
                        id=str(job_id or job_path),
                        title=title,
                        company=self.company_name,
                        ats_type="workday",
                        location=loc,
                        url=full_url,
                        apply_url=apply_url,
                        description=f"{title} at {self.company_name} ({loc}). Posted on Workday."
                    ))
                    if len(postings) >= limit:
                        break

                if len(job_postings) < page_size:
                    break
        return postings
