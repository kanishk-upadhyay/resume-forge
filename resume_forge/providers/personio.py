"""Personio XML Careers Feed provider."""

import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, List, Optional
from .base import BaseATSProvider, DEFAULT_HEADERS, clean_html, match_location, match_role


class PersonioProvider(BaseATSProvider):
    """Personio public XML feed provider (common across EU/DACH robotics and systems teams)."""
    name = "personio"

    def __init__(self, company_slug: str, company_name: Optional[str] = None):
        self.company_slug = company_slug
        self.company_name = company_name or company_slug.replace("-", " ").title()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[Any]:
        from ..core.hunter import JobPosting
        postings: List[Any] = []
        url = f"https://{self.company_slug}.jobs.personio.de/xml"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                xml_bytes = resp.read()
                root = ET.fromstring(xml_bytes)
                for pos in root.findall(".//position"):
                    job_id = (pos.findtext("id") or "").strip()
                    title = (pos.findtext("name") or "").strip()
                    office = (pos.findtext("office") or "").strip()
                    loc_name = office or "Unspecified"
                    desc_parts = [
                        (d.findtext("value") or "")
                        for d in pos.findall(".//jobDescription")
                    ]
                    desc = clean_html("\n".join(desc_parts))
                    job_url = f"https://{self.company_slug}.jobs.personio.de/job/{job_id}" if job_id else f"https://{self.company_slug}.jobs.personio.de/"

                    if not match_location(loc_name, location):
                        continue
                    if not match_role(title, role):
                        continue

                    postings.append(JobPosting(
                        id=job_id or title,
                        title=title,
                        company=self.company_name,
                        ats_type="personio",
                        location=loc_name,
                        url=job_url,
                        apply_url=f"{job_url}#apply",
                        description=desc,
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings
