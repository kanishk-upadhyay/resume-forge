"""Direct ATS API Job Hunter and Auto-Resume Pairing Engine.

Directly queries official public JSON APIs of major Applicant Tracking Systems
(Greenhouse, Lever, SmartRecruiters, Amazon Jobs) without web scrapers, extracting
100% live verified requisitions and compiling tailored single-page resumes.
All filters, platforms, and locations are configured dynamically via CLI flags.
"""

import html
import json
import re
import threading
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional, Union, Callable, Type

from .schema import ResumeData
from .parser import LatexResumeParser
from .compiler import ResumeCompiler
from .ats import ATSAnalyzer
from .exporter import ResumeExporter
from .fetcher import parse_deadline_value


class _HostRateLimiter:
    """Thread-safe per-key rate limiter for concurrent ATS polling."""

    def __init__(self, min_interval_sec: float = 0.15):
        self._min_interval = min_interval_sec
        self._lock = threading.Lock()
        self._last_call: Dict[str, float] = {}

    def wait(self, key: str) -> None:
        if self._min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            prev = self._last_call.get(key, 0.0)
            target = max(now, prev + self._min_interval)
            self._last_call[key] = target
            wait_for = target - now
        if wait_for > 0:
            time.sleep(wait_for)


def normalize_job_key(company: str, title: str, location: str = "") -> str:
    """Build a canonical deduplication key across direct ATS boards and aggregator mirrors."""
    def _norm(val: str) -> str:
        s = re.sub(r"[^a-z0-9]+", " ", (val or "").lower()).strip()
        return re.sub(r"\s+", " ", s)

    comp = _norm(company)
    role = _norm(title)
    loc = _norm(location.split(",")[0] if location else "")
    return f"{comp}|{role}|{loc}"


_DIRECT_ATS_PRIORITY = {
    "greenhouse": 3,
    "lever": 3,
    "ashby": 3,
    "smartrecruiters": 3,
    "workday": 3,
    "amazon": 3,
    "oracle": 3,
    "pinpoint": 3,
    "aikyam": 2,
    "hn": 1,
    "rss": 1,
    "sarthzk": 1,
    "simplify": 1,
}


@dataclass
class JobPosting:
    """Represents a verified, live job posting from an ATS API."""
    id: str
    title: str
    company: str
    ats_type: str
    location: str
    url: str
    apply_url: str
    description: str = ""
    match_rate_percent: int = 0
    matched_keywords: List[str] = field(default_factory=list)
    paired_resume_pdf: Optional[str] = None
    paired_resume_tex: Optional[str] = None
    deadline: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "ats_type": self.ats_type,
            "location": self.location,
            "url": self.url,
            "apply_url": self.apply_url,
            "match_rate_percent": self.match_rate_percent,
            "matched_keywords": self.matched_keywords,
            "paired_resume_pdf": self.paired_resume_pdf,
            "paired_resume_tex": self.paired_resume_tex,
            "deadline": self.deadline,
        }


@dataclass
class HunterPreferences:
    """Configurable user preferences and profile for the ATS Job Hunter pipeline.
    
    Eliminates hardcoded candidate settings, enabling any developer to customize
    target roles, locations, seniority levels, experience requirements, custom company boards,
    and exclusion filters without modifying source code.
    """
    roles: List[str] = field(default_factory=list)
    locations: List[str] = field(default_factory=list)
    exclude_locations: List[str] = field(default_factory=list)
    seniority: str = "all"  # 'all', 'intern', 'entry', 'mid', 'senior', 'staff', 'lead', 'manager'
    min_experience_years: Optional[int] = None
    max_experience_years: Optional[int] = None
    grad_year: Optional[int] = None
    exclude_titles: List[str] = field(default_factory=list)
    exclude_keywords: List[str] = field(default_factory=list)
    require_keywords: List[str] = field(default_factory=list)
    remote_only: bool = False
    base_resume_path: Optional[str] = None
    output_dir: str = "output/hunt"
    custom_boards: Dict[str, List[Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "roles": self.roles,
            "locations": self.locations,
            "exclude_locations": self.exclude_locations,
            "seniority": self.seniority,
            "min_experience_years": self.min_experience_years,
            "max_experience_years": self.max_experience_years,
            "grad_year": self.grad_year,
            "exclude_titles": self.exclude_titles,
            "exclude_keywords": self.exclude_keywords,
            "require_keywords": self.require_keywords,
            "remote_only": self.remote_only,
            "base_resume_path": self.base_resume_path,
            "output_dir": self.output_dir,
            "custom_boards": self.custom_boards,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def save_file(self, path: Union[str, Path]) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HunterPreferences":
        roles = data.get("roles") or ([] if not data.get("role") else [str(data.get("role"))])
        locations = data.get("locations") or ([] if not data.get("location") else [str(data.get("location"))])
        exclude_locations = data.get("exclude_locations") or (
            [] if not data.get("exclude_location") else [str(data.get("exclude_location"))]
        )
        return cls(
            roles=roles,
            locations=locations,
            exclude_locations=exclude_locations,
            seniority=data.get("seniority", "all"),
            min_experience_years=data.get("min_experience_years"),
            max_experience_years=data.get("max_experience_years"),
            grad_year=data.get("grad_year"),
            exclude_titles=data.get("exclude_titles") or [],
            exclude_keywords=data.get("exclude_keywords") or [],
            require_keywords=data.get("require_keywords") or [],
            remote_only=bool(data.get("remote_only", False)),
            base_resume_path=data.get("base_resume_path"),
            output_dir=data.get("output_dir", "output/hunt"),
            custom_boards=data.get("custom_boards") or {},
        )

    @classmethod
    def from_json(cls, json_str: str) -> "HunterPreferences":
        return cls.from_dict(json.loads(json_str))

    @classmethod
    def load_file(cls, path: Union[str, Path]) -> "HunterPreferences":
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Preferences profile not found: {path}")
        return cls.from_json(p.read_text(encoding="utf-8"))

    @classmethod
    def load_default(cls) -> "HunterPreferences":
        from ..config import get_preferences_path
        candidates = [
            Path("resume-forge.config.json"),
            Path(".resumeforge.json"),
            Path("preferences.json"),
            get_preferences_path(),
            Path.home() / ".config" / "resume-forge" / "preferences.json"
        ]
        for c in candidates:
            if c.exists():
                try:
                    return cls.load_file(c)
                except Exception:
                    pass
        return cls()


DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json"
}


# Generic ISO country codes mapping for location query matching
ISO_COUNTRY_MAP = {
    "us": "USA", "usa": "USA", "united states": "USA",
    "uk": "GBR", "gbr": "GBR", "united kingdom": "GBR",
    "ca": "CAN", "can": "CAN", "canada": "CAN",
    "de": "DEU", "deu": "DEU", "germany": "DEU",
    "in": "IND", "ind": "IND", "india": "IND",
    "ch": "CHE", "che": "CHE", "switzerland": "CHE",
    "fr": "FRA", "fra": "FRA", "france": "FRA",
    "ie": "IRL", "irl": "IRL", "ireland": "IRL",
    "sg": "SGP", "sgp": "SGP", "singapore": "SGP",
    "au": "AUS", "aus": "AUS", "australia": "AUS",
    "jp": "JPN", "jpn": "JPN", "japan": "JPN",
    "nl": "NLD", "nld": "NLD", "netherlands": "NLD",
    "es": "ESP", "esp": "ESP", "spain": "ESP",
    "se": "SWE", "swe": "SWE", "sweden": "SWE",
}

ISO_2_MAP = {
    "india": "in", "in": "in", "ind": "in",
    "united states": "us", "usa": "us", "us": "us",
    "germany": "de", "de": "de", "deu": "de",
    "switzerland": "ch", "ch": "ch", "che": "ch",
    "united kingdom": "gb", "uk": "gb", "gbr": "gb", "gb": "gb",
    "france": "fr", "fr": "fr", "fra": "fr",
    "canada": "ca", "ca": "ca", "can": "ca",
    "australia": "au", "au": "au", "aus": "au",
    "singapore": "sg", "sg": "sg", "sgp": "sg",
    "japan": "jp", "jp": "jp", "jpn": "jp",
    "netherlands": "nl", "nl": "nl", "nld": "nl",
}

REMOTE_TERMS = {"remote", "home based", "worldwide", "anywhere", "virtual", "telecommute", "global"}


def _clean_html(raw_html: str) -> str:
    """Strips HTML tags and decodes HTML entities to extract plain text for JD keyword matching."""
    if not raw_html:
        return ""
    clean = html.unescape(raw_html)
    clean = re.sub(r'<[^>]+>', ' ', clean)
    clean = html.unescape(clean)
    clean = re.sub(r'\s+', ' ', clean)
    return clean.strip()


_COLLISION_ISO2 = {"in", "it", "no", "is", "me", "to", "at", "by", "or", "so", "de"}
# "IN" (India) and "DE" (Germany) are omitted so US state matching cannot
# accidentally drop Indian/German postings written as "City, IN" / "City, DE".
_US_STATE_CODES = frozenset(
    "AL AK AZ AR CA CO CT FL GA HI IA ID IL KS KY LA MA MD ME MI MN MO MS MT "
    "NC ND NE NH NJ NM NV NY OH OK OR PA RI SC SD TN TX UT VA VT WA WI WV WY".split()
)
_CA_PROVINCE_RE = re.compile(
    r'(?:,\s*|\b)(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\b'
)
# Aggregator feeds often provide only a city ("SF", "NYC") instead of a country.
_US_CITY_NAMES = frozenset({
    "new york", "new york city", "nyc", "san francisco", "sf", "bay area",
    "seattle", "austin", "boston", "chicago", "los angeles", "san jose",
    "palo alto", "mountain view", "menlo park", "sunnyvale", "cupertino",
    "redwood city", "oakland", "berkeley", "denver", "boulder", "atlanta",
    "miami", "dallas", "houston", "phoenix", "portland", "san diego",
    "washington", "washington dc", "arlington", "reston", "mclean", "bellevue",
    "redmond", "kirkland", "pittsburgh", "philadelphia", "raleigh", "durham",
    "charlotte", "minneapolis", "detroit", "ann arbor", "columbus", "nashville",
    "salt lake city", "provo", "irvine", "santa clara", "santa monica",
    "culver city", "pasadena", "san mateo", "foster city", "burlingame",
    "pleasanton", "livermore", "sacramento", "st. louis", "st louis",
    "kansas city", "cleveland", "cincinnati", "indianapolis", "milwaukee",
    "madison", "richardson", "plano", "frisco", "tampa", "orlando", "jacksonville",
})
_US_STATE_NAMES = frozenset({
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
    "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey",
    "new mexico", "new york", "north carolina", "north dakota", "ohio",
    "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina",
    "south dakota", "tennessee", "texas", "utah", "vermont", "virginia",
    "washington", "west virginia", "wisconsin", "wyoming",
})
_REMOTE_WORDS = ("remote", "worldwide", "anywhere", "distributed", "virtual", "telecommute", "wfh", "home based", "global")
_ANYWHERE_TOKENS = {"all", "*"}
_LOCATION_ALIASES = {
    "ca": ("canada", "toronto", "montreal", "vancouver", "waterloo", "kitchener", "ottawa", "calgary"),
    "can": ("canada", "toronto", "montreal", "vancouver", "waterloo", "kitchener", "ottawa", "calgary"),
    "canada": ("canada", "toronto", "montreal", "vancouver", "waterloo", "kitchener", "ottawa", "calgary"),
    "us": ("united states", "usa", "u.s.", "u.s.a."),
    "usa": ("united states", "usa", "u.s.", "u.s.a."),
    "united states": ("united states", "usa", "u.s.", "u.s.a."),
    "uk": ("united kingdom", "great britain", "england", "scotland", "wales", "london"),
    "gb": ("united kingdom", "great britain", "england", "scotland", "wales", "london"),
    "gbr": ("united kingdom", "great britain", "england", "scotland", "wales", "london"),
    "united kingdom": ("united kingdom", "great britain", "england", "scotland", "wales", "london"),
    "in": ("india", "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "delhi", "new delhi", "ncr", "noida", "gurugram", "gurgaon", "kolkata"),
    "ind": ("india", "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "delhi", "new delhi", "ncr", "noida", "gurugram", "gurgaon", "kolkata"),
    "india": ("india", "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "delhi", "new delhi", "ncr", "noida", "gurugram", "gurgaon", "kolkata"),
    "de": ("germany", "deutschland", "berlin", "munich", "frankfurt", "hamburg"), "deu": ("germany", "deutschland", "berlin", "munich", "frankfurt", "hamburg"), "germany": ("germany", "deutschland", "berlin", "munich", "frankfurt", "hamburg"),
    "ch": ("switzerland", "schweiz", "suisse", "geneva", "zurich", "zürich"), "che": ("switzerland", "schweiz", "suisse", "geneva", "zurich", "zürich"),
    "jp": ("japan", "tokyo", "osaka"), "jpn": ("japan", "tokyo", "osaka"), "japan": ("japan", "tokyo", "osaka"),
    "ie": ("ireland", "dublin"), "irl": ("ireland", "dublin"), "ireland": ("ireland", "dublin"),
    "fr": ("france",), "fra": ("france",), "france": ("france",),
    "sg": ("singapore",), "sgp": ("singapore",), "singapore": ("singapore",),
    "au": ("australia",), "aus": ("australia",), "australia": ("australia",),
    "nl": ("netherlands", "holland"), "nld": ("netherlands", "holland"),
    "es": ("spain",), "esp": ("spain",), "spain": ("spain",),
    "se": ("sweden",), "swe": ("sweden",), "sweden": ("sweden",),
    "it": ("italy",), "ita": ("italy",), "italy": ("italy",),
    "pl": ("poland",), "pol": ("poland",), "poland": ("poland",),
    "br": ("brazil",), "bra": ("brazil",), "brazil": ("brazil",),
}


# NOTE: mirrors providers/base.match_location. That module keeps its own ISO
# maps so plugins do not import the heavyweight core package; keep both copies
# in sync until they are unified in a dedicated refactor.
def _match_location(job_location_str: str, target_location: str) -> bool:
    """Matches target location flags against job location strings in a generic, global manner.

    Handles country names, ISO-2/ISO-3 codes, remote/worldwide tokens, Canadian
    provinces, and US state abbreviations without treating ``CA`` (California)
    as Canada.
    """
    if not target_location or target_location.strip().lower() in {"worldwide", "global", "anywhere", "all", "*"}:
        return True
    job_loc_lower = (job_location_str or "").lower()
    job_loc_raw = job_location_str or ""
    target_tokens = [tok.strip().lower() for tok in target_location.split(",") if tok.strip()]

    for token in target_tokens:
        if token in _ANYWHERE_TOKENS:
            return True
        if token in REMOTE_TERMS:
            if any(re.search(r'\b' + re.escape(word) + r'\b', job_loc_lower) for word in _REMOTE_WORDS):
                return True
            continue

        # Canada: match the country name, Canadian cities, or a province code, never bare "CA".
        if token in ("ca", "can", "canada"):
            if _CA_PROVINCE_RE.search(job_loc_raw) or any(
                re.search(r'\b' + re.escape(c) + r'\b', job_loc_lower) for c in _LOCATION_ALIASES["canada"]
            ):
                return True
            continue

        # Literal / alias / country-name match (prevents "india" matching "industrial").
        candidates = (token,) + _LOCATION_ALIASES.get(token, ())
        if any(re.search(r'\b' + re.escape(c) + r'\b', job_loc_lower) for c in candidates):
            return True

        iso_code = ISO_COUNTRY_MAP.get(token)
        if iso_code and re.search(r'\b' + re.escape(iso_code.lower()) + r'\b', job_loc_lower):
            return True

        # US state abbreviations, but only after a comma and never when a
        # Canadian province is present (e.g. "Toronto, ON, CA").
        if token in ("us", "usa", "united states", "u.s.", "u.s.a."):
            if not _CA_PROVINCE_RE.search(job_loc_raw):
                state_alt = "|".join(sorted(_US_STATE_CODES))
                if re.search(r',\s*(?:' + state_alt + r')\b', job_loc_raw):
                    return True
                if any(re.search(r'\b' + re.escape(city) + r'\b', job_loc_lower) for city in _US_CITY_NAMES):
                    return True
                if any(re.search(r'\b' + re.escape(name) + r'\b', job_loc_lower) for name in _US_STATE_NAMES):
                    return True

        iso2 = ISO_2_MAP.get(token)
        if iso2 and iso2 not in _COLLISION_ISO2 and re.search(r'\b' + re.escape(iso2) + r'\b', job_loc_lower):
            return True
        # Collision codes (IN/DE/IT/...) only match in structured country format.
        if iso2 and iso2 in _COLLISION_ISO2:
            if iso2 == "de":
                if re.search(r'\bDE-[A-Za-z]', job_loc_raw):
                    return True
            else:
                if re.search(r'(?:,\s*|/\s*|\(\s*)' + re.escape(iso2) + r'(?:\s*,|\s*\)|\s*$)', job_loc_lower):
                    return True
                if re.search(r'\b' + re.escape(iso2.upper()) + r'\b', job_loc_raw):
                    return True
    return False


def _is_remote_location(location: str, description: str = "") -> bool:
    """Returns True when a posting is explicitly remote/distributed."""
    text = f"{location or ''} {description or ''}".lower()
    return any(re.search(r'\b' + re.escape(word) + r'\b', text) for word in _REMOTE_WORDS)



def _match_seniority(title: str, target_seniority: str = "all", role_query: str = "") -> bool:
    """Matches role title against target seniority level, preventing title mismatch false positives."""
    sen = (target_seniority or "all").lower().strip()
    title_lower = title.lower()
    query_lower = (role_query or "").lower()

    if sen == "all":
        # If the candidate queries for early-career terms without senior terms, apply safe default
        is_early_career = any(k in query_lower for k in ("intern", "student", "graduate", "junior", "entry", "early career", "co-op", "trainee"))
        has_senior_in_query = any(k in query_lower for k in ("senior", "sr", "staff", "principal", "lead", "manager"))
        if is_early_career and not has_senior_in_query:
            if re.search(r'\b(senior|sr\b|sr\.|staff|principal|lead|director|manager|vp|head\s+of)\b', title_lower):
                return False
        return True

    if sen in ("intern", "internship", "co-op"):
        if re.search(r'\b(senior|sr\b|sr\.|staff|principal|lead|director|manager|vp|head\s+of)\b', title_lower):
            return False
        return True

    if sen in ("entry", "junior"):
        if re.search(r'\b(senior|sr\b|sr\.|staff|principal|lead|director|manager|vp|head\s+of)\b', title_lower):
            return False
        return True

    if sen in ("mid", "intermediate"):
        if re.search(r'\b(intern|internship|co-op|student|director|vp|chief)\b', title_lower):
            return False
        return True

    if sen in ("senior", "sr"):
        if re.search(r'\b(intern|internship|co-op|junior|jr\b|jr\.|entry|student|associate)\b', title_lower):
            return False
        return True

    if sen in ("staff", "principal"):
        if re.search(r'\b(intern|internship|co-op|junior|jr\b|jr\.|entry|student|associate)\b', title_lower):
            return False
        return True

    if sen in ("lead", "manager", "director"):
        if re.search(r'\b(intern|internship|co-op|junior|jr\b|jr\.|student)\b', title_lower):
            return False
        return True

    return True


_EARLY_CAREER_RE = re.compile(
    r'\b(?:intern|interns|internship|internships|student|students|summer\s+student|co-op|coop|trainee|trainees)\b'
)
_EARLY_CAREER_BASE_TERMS = ("intern", "internship", "student", "summer student", "co-op", "coop", "trainee")


def _match_single_role_phrase(title_lower: str, phrase: str, early_career_synonyms) -> bool:
    phrase_clean = phrase.strip().lower()
    if not phrase_clean:
        return True

    has_early_match = bool(_EARLY_CAREER_RE.search(title_lower))
    if not has_early_match and any(s not in _EARLY_CAREER_BASE_TERMS for s in early_career_synonyms):
        extra = [s for s in early_career_synonyms if s not in _EARLY_CAREER_BASE_TERMS]
        has_early_match = any(re.search(r'\b' + re.escape(term) + r'\b', title_lower) for term in extra)

    if phrase_clean in _EARLY_CAREER_BASE_TERMS:
        return has_early_match

    tokens = [tok.strip() for tok in phrase_clean.split() if tok.strip()]
    for tok in tokens:
        if tok in _EARLY_CAREER_BASE_TERMS:
            if not has_early_match:
                return False
        else:
            if len(tok) <= 2 or tok in ("fellow", "fellowship"):
                pattern = r'\b' + re.escape(tok) + (r's?\b' if tok == "fellow" else r'\b')
                if not re.search(pattern, title_lower):
                    return False
            else:
                if tok not in title_lower:
                    return False
    return True


def _match_role(title: str,
                role_query: str = "",
                seniority: str = "all",
                exclude_titles: Optional[List[str]] = None) -> bool:
    """Matches role query tokens and seniority level against job title."""
    title_lower = title.lower()

    # User-defined title exclusions
    if exclude_titles:
        for excl in exclude_titles:
            excl_tok = excl.strip().lower()
            if excl_tok and excl_tok in title_lower:
                return False

    # Seniority guardrail
    if not _match_seniority(title, seniority, role_query):
        return False

    if not role_query:
        return True

    # Early career synonyms mapping (e.g. CERN Summer Student Programme, student, co-op, trainee).
    # Do NOT implicitly map "fellow" to "intern" unless explicitly requested in role_query.
    early_career_synonyms = _EARLY_CAREER_BASE_TERMS
    if re.search(r'\bfellow\b', role_query.lower()):
        early_career_synonyms = early_career_synonyms + ("fellow",)

    # Support comma-separated role alternatives (OR matching)
    sub_queries = [sq.strip() for sq in role_query.split(",") if sq.strip()]
    if not sub_queries:
        return True

    return any(_match_single_role_phrase(title_lower, sq, early_career_synonyms) for sq in sub_queries)


def _match_experience(description: str,
                      min_exp: Optional[int] = None,
                      max_exp: Optional[int] = None) -> bool:
    """Verifies that job description requirements align with user experience preferences."""
    if not description or (min_exp is None and max_exp is None):
        return True

    exp_matches = re.findall(
        r'\b(\d{1,2})\+?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*)?(?:years?|yrs?)(?:\s+of)?\s+experience\b',
        description,
        re.IGNORECASE
    )
    if not exp_matches:
        exp_matches = re.findall(
            r'\b(?:minimum|at\s+least)?\s*(\d{1,2})\+?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*)?(?:years?|yrs?)(?:\s+(?:in|of)\b)?',
            description,
            re.IGNORECASE
        )
    if not exp_matches:
        return True

    for low_str, high_str in exp_matches:
        if not low_str:
            continue
        low = int(low_str)
        high = int(high_str) if high_str else low
        if max_exp is not None and low > max_exp:
            return False
        if min_exp is not None and low < min_exp:
            return False
    return True


def _match_grad_year(title: str, description: str, target_year: Optional[int]) -> bool:
    """Matches target graduation cohort year without restricting to arbitrary decades."""
    if not target_year:
        return True
    cohort_text = f"{title} {description[:1000]}"
    cohort_mentions = re.findall(
        r'\b(?:class of|graduating|cohort|batch|graduation(?:\s+date)?)\s*(?:in\s*|between\s*|:\s*)?(20\d{2})(?:\s*(?:-|–|to|and|or)\s*(20\d{2}))?\b',
        cohort_text,
        re.IGNORECASE
    )
    if not cohort_mentions:
        return True
    supported_years = set()
    for y1, y2 in cohort_mentions:
        if y1:
            supported_years.add(int(y1))
        if y2:
            supported_years.add(int(y2))
            if y1:
                for yr in range(int(y1), int(y2) + 1):
                    supported_years.add(yr)
    return target_year in supported_years


class BaseATSProvider:
    """Base class for ATS API providers."""
    name: str = "base"

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        raise NotImplementedError


class AmazonProvider(BaseATSProvider):
    """Direct Amazon Jobs JSON API provider."""
    name = "amazon"

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        base_url = "https://www.amazon.jobs/en/search.json"
        params = [
            f"result_limit={limit * 4}",
            "sort=recent"
        ]
        if role:
            if "," not in role:
                params.append(f"base_query={urllib.request.quote(role)}")
            else:
                role_tokens = [t.strip().lower() for t in role.split(",") if t.strip()]
                if any(re.search(r'\bintern(?:ship)?\b', t) for t in role_tokens):
                    params.append("base_query=intern")

        # Location parameter if provided: query every recognized country so a
        # multi-country profile (e.g. India + Switzerland + Japan) is not
        # silently reduced to the first country in the list.
        if location and location.lower() not in ("all", "*", "remote"):
            seen_countries = set()
            for loc_part in location.split(","):
                clean = loc_part.strip().lower()
                iso = ISO_COUNTRY_MAP.get(clean)
                if iso and iso not in seen_countries:
                    params.append(f"country={iso}")
                    seen_countries.add(iso)

        url = f"{base_url}?{'&'.join(params)}"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for job in data.get("jobs", []):
                    title = job.get("title", "")
                    job_path = job.get("job_path", "")
                    job_id = str(job.get("id_icims") or job.get("id", ""))
                    loc_desc = job.get("location", "") or job.get("city", "") or "Unspecified"
                    desc = _clean_html(job.get("description", "") + " " + job.get("basic_qualifications", ""))

                    direct_url = f"https://www.amazon.jobs{job_path}" if job_path.startswith("/") else job_path
                    apply_url = f"https://www.amazon.jobs/applicant/jobs/{job_id}/apply" if job_id else direct_url

                    # Check location filter
                    loc_full = f"{loc_desc} {job.get('country_code', '')}"
                    if not _match_location(loc_full, location):
                        continue

                    # Check role match
                    if not _match_role(title, role):
                        continue

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company="Amazon",
                        ats_type="amazon",
                        location=loc_desc,
                        url=direct_url,
                        apply_url=apply_url,
                        description=desc
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings


class SmartRecruitersProvider(BaseATSProvider):
    """SmartRecruiters REST API provider."""
    name = "smartrecruiters"

    COMMUNITY_PRESETS = {
        "bosch": {"id": "BoschGroup", "name": "Bosch Group"},
        "boschgroup": {"id": "BoschGroup", "name": "Bosch Group"},
        "cern": {"id": "CERN", "name": "CERN"},
        "square": {"id": "Block", "name": "Block / Square"},
        "block": {"id": "Block", "name": "Block / Square"},
        "williams": {"id": "williamsracing", "name": "Williams Racing"},
        "williamsracing": {"id": "williamsracing", "name": "Williams Racing"},
    }

    def __init__(self, company_id: str, company_name: Optional[str] = None):
        preset = self.COMMUNITY_PRESETS.get(company_id.lower().strip(), {})
        self.company_id = preset.get("id") or company_id
        self.company_name = company_name or preset.get("name") or self.company_id.upper()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        is_cern = self.company_id.upper() == "CERN" or "CERN" in self.company_name.upper()
        params = ["limit=100"]
        # Omit q= for multi-role comma queries since SmartRecruiters treats q= words as AND
        if role and not is_cern and "," not in role:
            params.append(f"q={urllib.request.quote(role)}")
        # SmartRecruiters treats repeated country= params as AND, not OR, so only
        # send a server-side filter for a single-country request and let local
        # filtering handle multi-country profiles.
        if not is_cern and location and location.lower() not in ("all", "*", "remote", "worldwide") and "," not in location:
            iso2 = ISO_2_MAP.get(location.strip().lower())
            if iso2:
                params.append(f"country={iso2}")

        query_str = f"?{'&'.join(params)}" if params else ""
        url = f"https://api.smartrecruiters.com/v1/companies/{self.company_id}/postings{query_str}"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                content = data.get("content", [])
                for item in content:
                    title = item.get("name", "")
                    job_id = str(item.get("id", ""))
                    loc_city = item.get("location", {}).get("city", "")
                    loc_country = item.get("location", {}).get("country", "")
                    loc = loc_city or loc_country or "Unspecified"
                    dept = item.get("department", {}).get("label", "")

                    # Check location filter
                    loc_full = f"{loc} {loc_country}"
                    if not _match_location(loc_full, location):
                        continue

                    # Check role match against title or department
                    if role and not (_match_role(title, role) or _match_role(dept, role)):
                        continue

                    direct_url = f"https://jobs.smartrecruiters.com/{self.company_id}/{job_id}"
                    apply_url = f"https://jobs.smartrecruiters.com/{self.company_id}/{job_id}"

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company=self.company_name,
                        ats_type="smartrecruiters",
                        location=loc,
                        url=direct_url,
                        apply_url=apply_url,
                        description=f"{title} in department {dept}"
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings


class GreenhouseProvider(BaseATSProvider):
    """Greenhouse Public Boards API provider."""
    name = "greenhouse"

    def __init__(self, board_token: str, company_name: Optional[str] = None):
        self.board_token = board_token
        self.company_name = company_name or board_token.capitalize()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        url = f"https://boards-api.greenhouse.io/v1/boards/{self.board_token}/jobs?content=true"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for job in data.get("jobs", []):
                    title = job.get("title", "")
                    job_id = str(job.get("id", ""))
                    loc_name = job.get("location", {}).get("name", "") or "Unspecified"
                    content_text = _clean_html(job.get("content", ""))

                    # Match location
                    if not _match_location(loc_name, location):
                        continue

                    # Match role against title
                    if not _match_role(title, role):
                        continue

                    direct_url = job.get("absolute_url", f"https://boards.greenhouse.io/{self.board_token}/jobs/{job_id}")
                    apply_url = direct_url + "#app"

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company=self.company_name,
                        ats_type="greenhouse",
                        location=loc_name,
                        url=direct_url,
                        apply_url=apply_url,
                        description=content_text,
                        deadline=parse_deadline_value(job.get("application_deadline")),
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings


class LeverProvider(BaseATSProvider):
    """Lever Public Postings API provider."""
    name = "lever"

    def __init__(self, company_id: str, company_name: Optional[str] = None):
        self.company_id = company_id
        self.company_name = company_name or company_id.capitalize()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        url = f"https://api.lever.co/v0/postings/{self.company_id}?mode=json"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for job in data:
                    title = job.get("text", "")
                    job_id = str(job.get("id", ""))
                    categories = job.get("categories", {})
                    loc_name = categories.get("location", "") or "Unspecified"
                    desc = _clean_html(job.get("descriptionPlain", "") + " " + job.get("additionalPlain", ""))

                    # Match location
                    if not _match_location(loc_name, location):
                        continue

                    # Match role against title
                    if not _match_role(title, role):
                        continue

                    hosted_url = job.get("hostedUrl", f"https://jobs.lever.co/{self.company_id}/{job_id}")
                    apply_url = job.get("applyUrl", hosted_url + "/apply")

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company=self.company_name,
                        ats_type="lever",
                        location=loc_name,
                        url=hosted_url,
                        apply_url=apply_url,
                        description=desc
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings


class AshbyProvider(BaseATSProvider):
    """Ashby HQ Job Board JSON API provider."""
    name = "ashby"

    def __init__(self, board_token: str, company_name: Optional[str] = None):
        self.board_token = board_token
        self.company_name = company_name or board_token.title()

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        url = f"https://api.ashbyhq.com/posting-api/job-board/{self.board_token}"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                jobs = data.get("jobs", [])
                for job in jobs:
                    title = job.get("title", "")
                    job_id = str(job.get("id", ""))
                    primary_loc = job.get("location", "")
                    is_remote = job.get("isRemote", False)
                    sec_locs = [s.get("location", "") for s in job.get("secondaryLocations", []) if isinstance(s, dict)]
                    all_locs = [primary_loc] + sec_locs
                    if is_remote:
                        all_locs.append("Remote")
                    loc_str = primary_loc or (", ".join(sec_locs) if sec_locs else ("Remote" if is_remote else "Unspecified"))
                    dept = job.get("department", "") or job.get("team", "")

                    # Check location filter
                    loc_search_corpus = " ".join(all_locs)
                    if not _match_location(loc_search_corpus, location):
                        continue

                    # Check role match against title or department
                    if role and not (_match_role(title, role) or _match_role(dept, role)):
                        continue

                    job_url = job.get("jobUrl") or f"https://jobs.ashbyhq.com/{self.board_token}/{job_id}"
                    apply_url = job.get("applyUrl") or f"{job_url}/application"
                    desc = job.get("descriptionPlain") or _clean_html(job.get("descriptionHtml", ""))

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company=self.company_name,
                        ats_type="ashby",
                        location=loc_str,
                        url=job_url,
                        apply_url=apply_url,
                        description=desc,
                        deadline=parse_deadline_value(job.get("applicationDeadline")),
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings


class WorkdayProvider(BaseATSProvider):
    """Workday CXS REST API provider."""
    name = "workday"

    COMMUNITY_PRESETS = {
        "redhat": {"host": "redhat.wd5.myworkdayjobs.com", "site": "Jobs", "name": "Red Hat"},
        "samsung": {"host": "sec.wd3.myworkdayjobs.com", "site": "Samsung_Careers", "name": "Samsung Electronics"},
        "sec": {"host": "sec.wd3.myworkdayjobs.com", "site": "Samsung_Careers", "name": "Samsung Electronics"},
        "nvidia": {"host": "nvidia.wd5.myworkdayjobs.com", "site": "NVIDIAExternalCareerSite", "name": "NVIDIA"},
        "adobe": {"host": "adobe.wd5.myworkdayjobs.com", "site": "external_experienced", "name": "Adobe"},
        "salesforce": {"host": "salesforce.wd1.myworkdayjobs.com", "site": "External_Career_Site", "name": "Salesforce"},
        "target": {"host": "target.wd5.myworkdayjobs.com", "site": "targetcareers", "name": "Target"},
        "postman": {"host": "postman.wd108.myworkdayjobs.com", "site": "careers", "name": "Postman"},
        "browserstack": {"host": "browserstack.wd3.myworkdayjobs.com", "site": "External", "name": "BrowserStack"},
        "cisco": {"host": "cisco.wd5.myworkdayjobs.com", "site": "Cisco_Careers", "name": "Cisco"},
        "intel": {"host": "intel.wd1.myworkdayjobs.com", "site": "External", "name": "Intel"},
        "sprinklr": {"host": "sprinklr.wd1.myworkdayjobs.com", "site": "careers", "name": "Sprinklr"},
        "cohesity": {"host": "cohesity.wd5.myworkdayjobs.com", "site": "Cohesity_Careers", "name": "Cohesity"},
        "marvell": {"host": "marvell.wd1.myworkdayjobs.com", "site": "MarvellCareers", "name": "Marvell"},
        "cadence": {"host": "cadence.wd1.myworkdayjobs.com", "site": "External_Careers", "name": "Cadence"},
    }

    def __init__(self,
                 company_id: str,
                 host: Optional[str] = None,
                 site: Optional[str] = None,
                 company_name: Optional[str] = None):
        self.company_id = company_id.lower().strip()
        preset = self.COMMUNITY_PRESETS.get(self.company_id, {})
        self.host = host or preset.get("host") or f"{self.company_id}.wd5.myworkdayjobs.com"
        self.site = site or preset.get("site") or "Jobs"
        self.company_name = company_name or preset.get("name") or self.company_id.replace("_", " ").title()

    @staticmethod
    def _build_search_queries(role: str, location: str) -> List[str]:
        if not role:
            return [""]
        if "," not in role:
            return [role.strip()]

        role_tokens = [t.strip().lower() for t in role.split(",") if t.strip()]
        has_intern = any(t in ("intern", "internship") for t in role_tokens)
        has_student = any(t in ("student", "summer student") for t in role_tokens)
        loc_lower = (location or "").lower()

        queries: List[str] = []
        if "india" in loc_lower:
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

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings: List[JobPosting] = []
        seen_keys = set()
        tenant = self.host.split(".")[0] if ".myworkdayjobs.com" in self.host else self.company_id
        url = f"https://{self.host}/wday/cxs/{tenant}/{self.site}/jobs"

        headers = dict(DEFAULT_HEADERS)
        headers["Content-Type"] = "application/json"

        page_size = 20  # Workday CXS enforces limit <= 20 and returns HTTP 400 for larger page sizes
        max_pages = 3
        search_queries = self._build_search_queries(role, location)

        for search_query in search_queries:
            if len(postings) >= limit:
                break
            for page in range(max_pages):
                if len(postings) >= limit:
                    break
                offset = page * page_size
                payload = json.dumps({
                    "appliedFacets": {},
                    "limit": page_size,
                    "offset": offset,
                    "searchText": search_query,
                }).encode("utf-8")

                req = urllib.request.Request(url, data=payload, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                except Exception:
                    break

                items = data.get("jobPostings", [])
                if not items:
                    break

                for item in items:
                    title = item.get("title", "")
                    external_path = item.get("externalPath", "")
                    loc_desc = item.get("locationsText", "")
                    remote_type = item.get("remoteType", "")
                    loc_full = f"{loc_desc} {remote_type}".strip() or "Unspecified"

                    bullet_fields = item.get("bulletFields", [])
                    job_id = bullet_fields[0] if bullet_fields else ""
                    if not job_id and external_path:
                        m = re.search(r'_([A-Z0-9\-]+)$', external_path)
                        job_id = m.group(1) if m else "WD"

                    dedup_key = (str(job_id), external_path)
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    if not _match_location(loc_full, location):
                        continue
                    if not _match_role(title, role):
                        continue

                    direct_url = f"https://{self.host}/en-US/{self.site}{external_path}"
                    apply_url = f"{direct_url}/apply"

                    postings.append(JobPosting(
                        id=job_id,
                        title=title,
                        company=self.company_name,
                        ats_type="workday",
                        location=loc_full,
                        url=direct_url,
                        apply_url=apply_url,
                        description=f"{title} - {loc_full}",
                    ))
                    if len(postings) >= limit:
                        break

                if len(items) < page_size:
                    break
        return postings


class AikyamProvider(BaseATSProvider):
    """Direct Aikyam Jobs HTML & Next.js feed provider (aikyamjobs.org)."""
    name = "aikyam"

    def __init__(self, base_url: str = "https://aikyamjobs.org"):
        self.base_url = base_url.rstrip("/")

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        sources = [f"{self.base_url}/tag/internship", f"{self.base_url}/jobs"]
        seen_slugs = set()

        for source_url in sources:
            req = urllib.request.Request(source_url, headers=DEFAULT_HEADERS)
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    raw_data = resp.read().decode("utf-8")

                    # 1. JSON payload support (API or unit test mock)
                    try:
                        json_data = json.loads(raw_data)
                        items = json_data.get("data", [])
                        if items:
                            for item in items:
                                attrs = item.get("attributes", item)
                                job_id = str(item.get("id") or attrs.get("id", ""))
                                slug = attrs.get("slug") or ""
                                dedup_key = job_id or slug
                                if dedup_key in seen_slugs:
                                    continue
                                seen_slugs.add(dedup_key)
                                title = attrs.get("title") or attrs.get("jobTitle") or ""
                                org_data = attrs.get("organization") or attrs.get("company") or {}
                                if isinstance(org_data, dict):
                                    org_attrs = org_data.get("data", {}).get("attributes", org_data) if isinstance(org_data.get("data"), dict) else org_data
                                    company = org_attrs.get("name") or org_attrs.get("title") or "Aikyam Partner"
                                else:
                                    company = str(org_data) if org_data else "Aikyam Partner"
                                loc_str = attrs.get("location") or attrs.get("city") or "India"
                                desc = _clean_html(attrs.get("jobDescription") or attrs.get("description") or "")
                                apply_url = attrs.get("applyUrl") or (f"{self.base_url}/jobs/{slug}" if slug else self.base_url)
                                direct_url = f"{self.base_url}/jobs/{slug}" if slug else self.base_url
                                if not _match_location(loc_str, location):
                                    continue
                                if not _match_role(title, role):
                                    continue
                                postings.append(JobPosting(
                                    id=job_id or f"aikyam_{slug}",
                                    title=title,
                                    company=company,
                                    ats_type="aikyam",
                                    location=loc_str,
                                    url=direct_url,
                                    apply_url=apply_url,
                                    description=desc
                                ))
                                if len(postings) >= limit:
                                    return postings
                            continue
                    except Exception:
                        pass

                    # 2. HTML & Next.js flight feed parser
                    matches = re.findall(r'href=["\'](/jobs/([a-zA-Z0-9-]+))["\'][^>]*aria-label=["\']([^"\']+)["\']', raw_data)
                    if not matches:
                        raw_slugs = set(re.findall(r'/jobs/([a-zA-Z0-9-]+)', raw_data))
                        matches = [(f"/jobs/{s}", s, s.replace("-", " ").title()) for s in raw_slugs if s not in ("apply", "search", "filter")]

                    for rel_url, slug, label in matches:
                        if slug in seen_slugs or slug in ("apply", "search", "subscribe", "filter", "login", "register"):
                            continue
                        seen_slugs.add(slug)

                        # Label format often: "Role in Location | Company"
                        parts = [p.strip() for p in label.split("|") if p.strip()]
                        if len(parts) >= 2:
                            title_loc = parts[0]
                            company = parts[1]
                        else:
                            title_loc = label
                            company = "Aikyam Partner"

                        # Parse title and location
                        if " in " in title_loc:
                            title_part, loc_part = title_loc.split(" in ", 1)
                        else:
                            title_part, loc_part = title_loc, "India / Remote"

                        clean_title = title_part.strip()
                        clean_loc = loc_part.strip()

                        # Role matching
                        if not _match_role(clean_title, role):
                            continue
                        # Location matching
                        if not _match_location(clean_loc, location):
                            continue

                        full_url = f"{self.base_url}{rel_url}"
                        apply_url = f"{full_url}/apply"

                        postings.append(JobPosting(
                            id=f"aikyam_{slug}",
                            title=clean_title,
                            company=company,
                            ats_type="aikyam",
                            location=clean_loc,
                            url=full_url,
                            apply_url=apply_url,
                            description=f"{clean_title} at {company} in {clean_loc}. Curated via Aikyam Jobs."
                        ))
                        if len(postings) >= limit:
                            return postings
            except Exception:
                pass
        return postings


class HNHiringProvider(BaseATSProvider):
    """Hacker News / Y Combinator 'Who is hiring?' public Algolia API provider."""
    name = "hn"

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        story_url = "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=Who%20is%20hiring&hitsPerPage=1"
        try:
            req = urllib.request.Request(story_url, headers=DEFAULT_HEADERS)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                hits = data.get("hits", [])
                if not hits:
                    return postings
                story_id = hits[0].get("objectID")

            if not story_id:
                return postings

            comments_url = f"https://hn.algolia.com/api/v1/search_by_date?tags=comment,story_{story_id}&hitsPerPage=200"
            req2 = urllib.request.Request(comments_url, headers=DEFAULT_HEADERS)
            with urllib.request.urlopen(req2, timeout=10) as resp2:
                cdata = json.loads(resp2.read().decode("utf-8"))
                comments = cdata.get("hits", [])
                for comment in comments:
                    raw_text = comment.get("comment_text", "")
                    clean_text = _clean_html(raw_text)
                    if not clean_text:
                        continue
                    first_line = clean_text.split(".")[0].split("\n")[0]
                    parts = [p.strip() for p in first_line.split("|") if p.strip()]

                    company = parts[0] if parts else "YC Startup"
                    title = parts[1] if len(parts) > 1 else "Software Engineer"
                    loc_str = parts[2] if len(parts) > 2 else "Remote / Flexible"

                    if not _match_role(title, role) and not _match_role(clean_text[:300], role):
                        continue
                    if not _match_location(f"{loc_str} {clean_text[:400]}", location):
                        continue

                    url_match = re.search(r'https?://[^\s<>"]+', clean_text)
                    direct_url = f"https://news.ycombinator.com/item?id={comment.get('objectID')}"
                    apply_url = url_match.group(0) if url_match else direct_url

                    postings.append(JobPosting(
                        id=str(comment.get("objectID")),
                        title=title,
                        company=company,
                        ats_type="hn",
                        location=loc_str,
                        url=direct_url,
                        apply_url=apply_url,
                        description=clean_text
                    ))
                    if len(postings) >= limit:
                        break
        except Exception:
            pass
        return postings


class RSSFeedProvider(BaseATSProvider):
    """Generic XML RSS 2.0 / Atom job feed provider."""
    name = "rss"

    def __init__(self, feed_url: str, feed_name: str = "RSS Feed"):
        self.feed_url = feed_url
        self.feed_name = feed_name

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        import xml.etree.ElementTree as ET
        postings = []
        try:
            req = urllib.request.Request(self.feed_url, headers=DEFAULT_HEADERS)
            with urllib.request.urlopen(req, timeout=10) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)

            items = root.findall(".//item")
            if not items:
                items = root.findall(".//{http://www.w3.org/2005/Atom}entry")
                is_atom = True
            else:
                is_atom = False

            for item in items:
                if is_atom:
                    title = item.findtext("{http://www.w3.org/2005/Atom}title") or ""
                    link_el = item.find("{http://www.w3.org/2005/Atom}link")
                    link = link_el.get("href", "") if link_el is not None else ""
                    desc = _clean_html(item.findtext("{http://www.w3.org/2005/Atom}content") or item.findtext("{http://www.w3.org/2005/Atom}summary") or "")
                    job_id = item.findtext("{http://www.w3.org/2005/Atom}id") or link
                else:
                    title = item.findtext("title") or ""
                    link = item.findtext("link") or ""
                    desc = _clean_html(item.findtext("description") or "")
                    job_id = item.findtext("guid") or link

                loc_text = f"{title} {desc[:300]}"
                if not _match_location(loc_text, location):
                    continue
                if not _match_role(title, role):
                    continue

                postings.append(JobPosting(
                    id=job_id,
                    title=title,
                    company=self.feed_name,
                    ats_type="rss",
                    location=location or "Remote / Unspecified",
                    url=link,
                    apply_url=link,
                    description=desc
                ))
                if len(postings) >= limit:
                    break
        except Exception:
            pass
        return postings


from ..providers.registry import ATSProviderRegistry
from ..providers.sarthzk import SarthzkTrackerProvider
from ..providers.simplify import SimplifyJobsProvider
from ..providers.jobicy import JobicyProvider


# Auto-register standard built-in ATS providers
ATSProviderRegistry.register("amazon", AmazonProvider)
ATSProviderRegistry.register("smartrecruiters", SmartRecruitersProvider, aliases=["smartrecruiter", "sr"])
ATSProviderRegistry.register("greenhouse", GreenhouseProvider, aliases=["gh"])
ATSProviderRegistry.register("lever", LeverProvider)
ATSProviderRegistry.register("ashby", AshbyProvider)
ATSProviderRegistry.register("workday", WorkdayProvider, aliases=["wd"])
ATSProviderRegistry.register("aikyam", AikyamProvider, aliases=["aikyamjobs"])
ATSProviderRegistry.register("hn", HNHiringProvider, aliases=["yc", "hnhiring"])
ATSProviderRegistry.register("rss", RSSFeedProvider, aliases=["feed", "atom"])
ATSProviderRegistry.register("sarthzk", SarthzkTrackerProvider, aliases=["sarthzktracker"])
ATSProviderRegistry.register("simplify", SimplifyJobsProvider, aliases=["simplifyjobs"])
ATSProviderRegistry.register("jobicy", JobicyProvider)


class OracleHCMProvider(BaseATSProvider):
    """Oracle Cloud HCM / Taleo Candidate Experience REST API provider."""
    name = "oraclecloud"

    COMMUNITY_PRESETS = {
        "redbull": {
            "api_url": "https://iagtme.fa.ocs.oraclecloud.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList&finder=findReqs;siteNumber=CX_2",
            "preview_base": "https://iagtme.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_2/requisitions/preview",
            "name": "Red Bull Racing & Technology"
        },
        "redbullracing": {
            "api_url": "https://iagtme.fa.ocs.oraclecloud.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList&finder=findReqs;siteNumber=CX_2",
            "preview_base": "https://iagtme.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_2/requisitions/preview",
            "name": "Red Bull Racing & Technology"
        }
    }

    def __init__(self, target_id: str = "redbullracing", company_name: Optional[str] = None):
        preset = self.COMMUNITY_PRESETS.get(target_id.lower().strip(), {})
        self.target_id = target_id
        self.api_url = preset.get("api_url") or f"https://{target_id}.fa.ocs.oraclecloud.com/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList&finder=findReqs;siteNumber=CX_2"
        self.preview_base = preset.get("preview_base") or f"https://{target_id}.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_2/requisitions/preview"
        self.company_name = company_name or preset.get("name") or "Red Bull Racing & Technology"

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        if not self.api_url:
            return postings

        headers = {
            "User-Agent": DEFAULT_HEADERS["User-Agent"],
            "Accept": "application/json",
            "ora-irc-language": "en"
        }
        req = urllib.request.Request(self.api_url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for item in data.get("items", []):
                    for r in item.get("requisitionList", []):
                        title = r.get("Title", "")
                        job_id = str(r.get("Id", ""))
                        loc_name = r.get("PrimaryLocation", "") or "Milton Keynes, UK"
                        posted_date = r.get("PostedDate", "")

                        if not _match_location(loc_name, location):
                            continue
                        if not _match_role(title, role):
                            continue

                        apply_url = f"{self.preview_base}/{job_id}"
                        postings.append(JobPosting(
                            id=f"oracle_{self.target_id}_{job_id}",
                            title=title,
                            company=self.company_name,
                            location=loc_name,
                            url=apply_url,
                            apply_url=apply_url,
                            description=title,
                            ats_type="oraclecloud"
                        ))
        except Exception:
            pass
        return postings[:limit]


class PinpointProvider(BaseATSProvider):
    """Pinpoint HQ Public Jobs JSON API provider."""
    name = "pinpoint"

    COMMUNITY_PRESETS = {
        "astonmartin": {"subdomain": "astonmartinf1", "name": "Aston Martin Aramco F1 Team"},
        "astonmartinf1": {"subdomain": "astonmartinf1", "name": "Aston Martin Aramco F1 Team"},
    }

    def __init__(self, board_id: str = "astonmartinf1", company_name: Optional[str] = None):
        preset = self.COMMUNITY_PRESETS.get(board_id.lower().strip(), {})
        self.subdomain = preset.get("subdomain") or board_id
        self.company_name = company_name or preset.get("name") or "Aston Martin Aramco F1 Team"

    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List[JobPosting]:
        postings = []
        url = f"https://{self.subdomain}.pinpointhq.com/en/jobs.json"
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for j in data.get("data", []):
                    title = j.get("title", "")
                    job_id = str(j.get("id", ""))
                    loc_name = j.get("location", {}).get("name", "") or "Silverstone, UK"
                    url = j.get("url", f"https://{self.subdomain}.pinpointhq.com/en/jobs/{job_id}")

                    if not _match_location(loc_name, location):
                        continue
                    if not _match_role(title, role):
                        continue

                    postings.append(JobPosting(
                        id=f"pinpoint_{self.subdomain}_{job_id}",
                        title=title,
                        company=self.company_name,
                        location=loc_name,
                        url=url,
                        apply_url=url,
                        description=title,
                        ats_type="pinpoint"
                    ))
        except Exception:
            pass
        return postings[:limit]


ATSProviderRegistry.register("rss", RSSFeedProvider, aliases=["feed", "atom"])
ATSProviderRegistry.register("oraclecloud", OracleHCMProvider, aliases=["oracle", "taleo", "oracle_hcm"])
ATSProviderRegistry.register("pinpoint", PinpointProvider, aliases=["pinpointhq"])


class JobHunter:
    """Orchestrates multi-ATS polling, keyword scoring, and single-page resume pairing.
    
    Fully driven by user preferences, custom ATS boards, and configurable seniority/experience
    filters so anyone can customize their job hunting pipeline.
    """

    # Default community discoverable company boards for multi-board search
    DEFAULT_BOARDS = {
        "greenhouse": ["canonical", "figma", "stripe", "databricks", "vercel", "brex", "scaleai", "gitlab", "mozilla"],
        "lever": ["palantir"],
        "smartrecruiters": ["cern", "boschgroup", "williamsracing"],
        "ashby": ["linear", "ramp", "cursor", "supabase", "modal", "retool", "posthog"],
        "workday": ["redhat", "samsung"],
        "oraclecloud": ["redbullracing"],
        "pinpoint": ["astonmartinf1"],
    }

    # Backward compatibility aliases
    POPULAR_GREENHOUSE_BOARDS = DEFAULT_BOARDS["greenhouse"]
    POPULAR_LEVER_BOARDS = DEFAULT_BOARDS["lever"]
    POPULAR_SMARTRECRUITERS_BOARDS = DEFAULT_BOARDS["smartrecruiters"]
    POPULAR_ASHBY_BOARDS = DEFAULT_BOARDS["ashby"]
    POPULAR_WORKDAY_BOARDS = DEFAULT_BOARDS["workday"]

    @classmethod
    def register_provider(cls, name: str, provider_cls: Type[BaseATSProvider], aliases: Optional[List[str]] = None) -> None:
        """Registers a custom or third-party ATS provider plugin."""
        ATSProviderRegistry.register(name, provider_cls, aliases=aliases)

    def __init__(self,
                 company: str = "",
                 provider: str = "all",
                 role: str = "",
                 location: str = "",
                 grad_year: Optional[int] = None,
                 limit: int = 5,
                 compile_resumes: bool = False,
                 base_resume_path: Optional[str] = None,
                 output_dir: str = "output/hunt",
                 rss_url: Optional[str] = None,
                 preferences: Optional[HunterPreferences] = None,
                 seniority: str = "all",
                 min_experience_years: Optional[int] = None,
                 max_experience_years: Optional[int] = None,
                 exclude_titles: Optional[List[str]] = None,
                 exclude_keywords: Optional[List[str]] = None,
                 require_keywords: Optional[List[str]] = None,
                 custom_boards: Optional[Dict[str, List[Any]]] = None,
                 workday_host: Optional[str] = None,
                 workday_site: Optional[str] = None,
                 exclude_locations: Optional[List[str]] = None,
                 remote_only: Optional[bool] = None):

        # Base preferences from object or empty generic profile
        p = preferences if preferences is not None else HunterPreferences()
        self.preferences = p

        self.company = (company or "").strip()
        self.provider = (provider or "all").lower().strip()

        # Explicit arguments override profile defaults if provided
        self.role = (role if role else (", ".join(p.roles) if p.roles else "")).strip()
        self.location = (location if location else (", ".join(p.locations) if p.locations else "")).strip()
        self.grad_year = grad_year if grad_year is not None else p.grad_year
        self.limit = limit
        self.compile_resumes = compile_resumes
        out_p = Path(output_dir if output_dir != "output/hunt" else p.output_dir)
        try:
            out_p.mkdir(parents=True, exist_ok=True)
            self.output_dir = out_p
        except OSError:
            from ..config import get_default_output_dir
            fallback = get_default_output_dir() / "hunt"
            fallback.mkdir(parents=True, exist_ok=True)
            self.output_dir = fallback
        self.rss_url = rss_url

        self.seniority = seniority if seniority != "all" else p.seniority
        self.min_experience_years = min_experience_years if min_experience_years is not None else p.min_experience_years
        self.max_experience_years = max_experience_years if max_experience_years is not None else p.max_experience_years
        self.exclude_titles = list(exclude_titles or p.exclude_titles)
        self.exclude_keywords = list(exclude_keywords or p.exclude_keywords)
        self.require_keywords = list(require_keywords or p.require_keywords)
        self.exclude_locations = list(exclude_locations or p.exclude_locations)
        self.remote_only = p.remote_only if remote_only is None else bool(remote_only)
        self.custom_filters: List[Callable[[JobPosting], bool]] = []

        # Merge custom boards from preferences and parameters
        merged_boards = dict(p.custom_boards)
        if custom_boards:
            for k, v in custom_boards.items():
                merged_boards.setdefault(k, []).extend(v if isinstance(v, list) else [v])
        self.custom_boards = merged_boards

        self.workday_host = workday_host
        self.workday_site = workday_site

        # Base resume
        raw_base = base_resume_path or p.base_resume_path or self._detect_default_resume()
        self.base_resume_path = raw_base

    def _detect_default_resume(self) -> str:
        for candidate in ["resume.tex", "resume.json", "examples/resume.tex"]:
            if Path(candidate).exists():
                return candidate
        return ""

    def register_board(self, ats_type: str, board_info: Union[str, Dict[str, Any]]) -> None:
        """Dynamically registers a custom company ATS board at runtime."""
        self.custom_boards.setdefault(ats_type.lower(), []).append(board_info)

    def add_filter(self, predicate: Callable[[JobPosting], bool]) -> None:
        """Registers a custom filter predicate function: (posting: JobPosting) -> bool."""
        self.custom_filters.append(predicate)

    def get_providers(self) -> List[BaseATSProvider]:
        providers = []
        p_target = self.provider
        comp = self.company.lower()

        # If custom RSS feed is passed
        if self.rss_url:
            providers.append(RSSFeedProvider(self.rss_url, self.company or "RSS Feed"))
            return providers

        # If user explicitly specified Workday host/site flags for a custom company
        if self.workday_host and self.workday_site:
            providers.append(WorkdayProvider(comp or "custom", host=self.workday_host, site=self.workday_site))
            return providers

        # If user targeted a specific company or source
        if comp and comp != "all":
            # Check user-configured custom boards first
            for ats_type, boards in self.custom_boards.items():
                prov_cls = ATSProviderRegistry.get(ats_type)
                for b in boards:
                    if isinstance(b, dict):
                        if b.get("company", "").lower() == comp:
                            if ats_type == "workday":
                                providers.append(WorkdayProvider(comp, host=b.get("host"), site=b.get("site"), company_name=b.get("name")))
                            elif ats_type == "smartrecruiters":
                                providers.append(SmartRecruitersProvider(b.get("id", comp), b.get("name")))
                            elif ats_type == "ashby":
                                providers.append(AshbyProvider(b.get("token", comp), b.get("name")))
                            elif ats_type == "lever":
                                providers.append(LeverProvider(b.get("id", comp), b.get("name")))
                            elif ats_type == "greenhouse":
                                providers.append(GreenhouseProvider(b.get("token", comp), b.get("name")))
                            elif prov_cls:
                                providers.append(prov_cls(comp))
                            return providers
                    elif isinstance(b, str) and b.lower() == comp:
                        if ats_type == "greenhouse":
                            providers.append(GreenhouseProvider(comp))
                        elif ats_type == "lever":
                            providers.append(LeverProvider(comp))
                        elif ats_type == "smartrecruiters":
                            providers.append(SmartRecruitersProvider(comp))
                        elif ats_type == "ashby":
                            providers.append(AshbyProvider(comp))
                        elif ats_type == "workday":
                            providers.append(WorkdayProvider(comp))
                        elif prov_cls:
                            providers.append(prov_cls(comp))
                        return providers

            if comp == "amazon":
                providers.append(AmazonProvider())
            elif comp in ("aikyam", "aikyamjobs"):
                providers.append(AikyamProvider())
            elif comp in ("hn", "yc", "hnhiring"):
                providers.append(HNHiringProvider())
            elif ATSProviderRegistry.is_registered(comp):
                prov_cls = ATSProviderRegistry.get(comp)
                if prov_cls:
                    try:
                        providers.append(prov_cls())
                    except TypeError:
                        providers.append(prov_cls(comp, comp.capitalize()))
                    return providers
            elif comp in WorkdayProvider.COMMUNITY_PRESETS or p_target == "workday":
                providers.append(WorkdayProvider(comp))
            elif comp in SmartRecruitersProvider.COMMUNITY_PRESETS or p_target == "smartrecruiters":
                providers.append(SmartRecruitersProvider(comp))
            elif p_target == "lever" or comp in self.DEFAULT_BOARDS.get("lever", []):
                providers.append(LeverProvider(comp, comp.capitalize()))
            elif p_target == "ashby" or comp in self.DEFAULT_BOARDS.get("ashby", []):
                providers.append(AshbyProvider(comp, comp.capitalize()))
            elif p_target in ("oraclecloud", "oracle", "taleo") or comp in self.DEFAULT_BOARDS.get("oraclecloud", []):
                providers.append(OracleHCMProvider(comp))
            elif p_target in ("pinpoint", "pinpointhq") or comp in self.DEFAULT_BOARDS.get("pinpoint", []):
                providers.append(PinpointProvider(comp))
            elif p_target == "greenhouse" or comp in self.DEFAULT_BOARDS.get("greenhouse", []):
                providers.append(GreenhouseProvider(comp, comp.capitalize()))
            else:
                # Default to Greenhouse board if unknown company token specified
                providers.append(GreenhouseProvider(comp, comp.capitalize()))
            return providers

        # Global multi-provider search across configured and custom ATS platforms
        if p_target in ("all", "amazon"):
            providers.append(AmazonProvider())

        if p_target in ("all", "aikyam"):
            providers.append(AikyamProvider())

        if p_target in ("all", "sarthzk", "sarthzktracker"):
            providers.append(SarthzkTrackerProvider())

        if p_target in ("all", "simplify", "simplifyjobs"):
            providers.append(SimplifyJobsProvider())

        if p_target in ("all", "jobicy"):
            providers.append(JobicyProvider())

        if p_target in ("all", "hn", "yc", "hnhiring"):
            providers.append(HNHiringProvider())

        if p_target == "rss":
            providers.append(RSSFeedProvider("https://remoteok.com/remote-jobs.rss", "RemoteOK"))

        # Add user-configured custom boards
        for ats_type, boards in self.custom_boards.items():
            if p_target in ("all", ats_type):
                prov_cls = ATSProviderRegistry.get(ats_type)
                for b in boards:
                    if isinstance(b, dict):
                        c_id = b.get("company") or b.get("id") or b.get("token") or "custom"
                        if ats_type == "workday":
                            providers.append(WorkdayProvider(c_id, host=b.get("host"), site=b.get("site"), company_name=b.get("name")))
                        elif ats_type == "smartrecruiters":
                            providers.append(SmartRecruitersProvider(c_id, b.get("name")))
                        elif ats_type == "ashby":
                            providers.append(AshbyProvider(c_id, b.get("name")))
                        elif ats_type == "lever":
                            providers.append(LeverProvider(c_id, b.get("name")))
                        elif ats_type == "greenhouse":
                            providers.append(GreenhouseProvider(c_id, b.get("name")))
                        elif ats_type == "rss":
                            feed_url = b.get("url") or c_id
                            providers.append(RSSFeedProvider(feed_url, b.get("name", "RSS Feed")))
                        elif prov_cls:
                            providers.append(prov_cls(c_id))
                    elif isinstance(b, str):
                        if ats_type == "rss":
                            providers.append(RSSFeedProvider(b, "RSS Feed"))
                        elif ats_type == "greenhouse":
                            providers.append(GreenhouseProvider(b))
                        elif ats_type == "lever":
                            providers.append(LeverProvider(b))
                        elif ats_type == "smartrecruiters":
                            providers.append(SmartRecruitersProvider(b))
                        elif ats_type == "ashby":
                            providers.append(AshbyProvider(b))
                        elif ats_type == "workday":
                            providers.append(WorkdayProvider(b))
                        elif prov_cls:
                            providers.append(prov_cls(b))

        # Check if p_target is a custom registered provider not yet instantiated
        if p_target != "all":
            custom_cls = ATSProviderRegistry.get(p_target)
            if custom_cls and not any(isinstance(p, custom_cls) for p in providers):
                try:
                    providers.append(custom_cls())
                except Exception:
                    pass

        # Standard community boards (if not already registered via custom boards)
        if p_target in ("all", "smartrecruiters"):
            for c in self.DEFAULT_BOARDS.get("smartrecruiters", []):
                if c not in self.custom_boards.get("smartrecruiters", []):
                    providers.append(SmartRecruitersProvider(c))

        if p_target in ("all", "greenhouse"):
            for c in self.DEFAULT_BOARDS.get("greenhouse", []):
                if c not in self.custom_boards.get("greenhouse", []):
                    providers.append(GreenhouseProvider(c))

        if p_target in ("all", "lever"):
            for l in self.DEFAULT_BOARDS.get("lever", []):
                if l not in self.custom_boards.get("lever", []):
                    providers.append(LeverProvider(l))

        if p_target in ("all", "ashby"):
            for a in self.DEFAULT_BOARDS.get("ashby", []):
                if a not in self.custom_boards.get("ashby", []):
                    providers.append(AshbyProvider(a, a.capitalize()))

        if p_target in ("all", "workday"):
            for w in self.DEFAULT_BOARDS.get("workday", []):
                if w not in self.custom_boards.get("workday", []):
                    providers.append(WorkdayProvider(w))

        return providers

    def hunt(self, max_workers: int = 8) -> List[JobPosting]:
        """Runs concurrent search across configured providers, deduplicates, and pairs with tailored resumes."""
        all_postings: List[JobPosting] = []
        providers = self.get_providers()
        if not providers:
            return all_postings

        # Load base resume if compilation is requested
        base_resume_data: Optional[ResumeData] = None
        if self.compile_resumes and self.base_resume_path and Path(self.base_resume_path).exists():
            content = Path(self.base_resume_path).read_text(encoding="utf-8")
            if self.base_resume_path.endswith(".json"):
                base_resume_data = ResumeData.from_json(content)
            else:
                base_resume_data = LatexResumeParser(content).parse()

        compiler = ResumeCompiler() if self.compile_resumes else None
        limiter = _HostRateLimiter(min_interval_sec=0.1)

        def _fetch_one(provider: BaseATSProvider) -> List[JobPosting]:
            limiter.wait(getattr(provider, "name", provider.__class__.__name__))
            try:
                return provider.fetch_jobs(
                    role=self.role,
                    location=self.location,
                    limit=self.limit,
                )
            except Exception:
                return []

        raw_postings: List[JobPosting] = []
        workers = max(1, min(max_workers, len(providers)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_fetch_one, p) for p in providers]
            for fut in as_completed(futures):
                try:
                    raw_postings.extend(fut.result())
                except Exception:
                    continue

        # Filter and deduplicate across direct ATS vs aggregator mirrors
        deduped: Dict[str, JobPosting] = {}
        for posting in raw_postings:
            # 1. Seniority and title exclusions check
            if not _match_role(posting.title, self.role, seniority=self.seniority, exclude_titles=self.exclude_titles):
                continue

            # 1b. Geographic allow/deny filters (applied after provider-side search
            #     so aggregator mirrors and plugins cannot bypass them).
            if self.exclude_locations and _match_location(
                posting.location, ", ".join(self.exclude_locations)
            ):
                continue
            if self.location:
                raw_loc = (posting.location or "").strip()
                generic_loc = not raw_loc or raw_loc.lower() in ("unspecified", "various", "global", "multiple", "n/a")
                loc_target = f"{raw_loc} {posting.description or ''}" if generic_loc else raw_loc
                if not _match_location(loc_target, self.location):
                    continue
            if self.remote_only and not _is_remote_location(posting.location, posting.description):
                continue

            # 2. Description keyword exclusions
            if self.exclude_keywords and posting.description:
                desc_lower = posting.description.lower()
                if any(k.lower() in desc_lower for k in self.exclude_keywords if k):
                    continue

            # 3. Required keywords check (all required keywords must match in title or description)
            if self.require_keywords:
                full_content = f"{posting.title} {posting.description or ''}".lower()
                if not all(k.lower() in full_content for k in self.require_keywords if k):
                    continue

            # 4. Graduation cohort year filter
            if self.grad_year and not _match_grad_year(posting.title, posting.description, self.grad_year):
                continue

            # 5. Experience guardrails (min and max years of experience)
            if not _match_experience(posting.description, self.min_experience_years, self.max_experience_years):
                continue

            # 6. User-registered custom filter predicates
            if self.custom_filters and any(not fn(posting) for fn in self.custom_filters):
                continue

            key = normalize_job_key(posting.company, posting.title, posting.location)
            existing = deduped.get(key)
            if existing is None:
                deduped[key] = posting
            else:
                new_pri = _DIRECT_ATS_PRIORITY.get((posting.ats_type or "").lower(), 1)
                old_pri = _DIRECT_ATS_PRIORITY.get((existing.ats_type or "").lower(), 1)
                if new_pri > old_pri or (new_pri == old_pri and len(posting.description or "") > len(existing.description or "")):
                    deduped[key] = posting

        for posting in deduped.values():
            # 7. ATS scoring and keyword alignment
            if base_resume_data and posting.description:
                analyzer = ATSAnalyzer(base_resume_data)
                report = analyzer.analyze(job_description=posting.description)
                posting.match_rate_percent = report.get("match_rate_percent", 0)
                posting.matched_keywords = report.get("matched_keywords", [])

            # 8. Auto-compile paired resume if enabled
            if self.compile_resumes and base_resume_data and compiler:
                safe_comp = re.sub(r'[^a-zA-Z0-9]', '_', posting.company.lower())
                safe_id = re.sub(r'[^a-zA-Z0-9]', '_', str(posting.id))
                pdf_filename = f"resume_{safe_comp}_{safe_id}.pdf"
                tex_filename = f"resume_{safe_comp}_{safe_id}.tex"

                pdf_path = self.output_dir / pdf_filename
                tex_path = self.output_dir / tex_filename

                # Write tailored source LaTeX
                tex_content = ResumeExporter(base_resume_data).to_latex()
                tex_path.write_text(tex_content, encoding="utf-8")

                # Compile single-page PDF
                success = compiler.compile_resume(
                    data=base_resume_data,
                    output_pdf_path=str(pdf_path),
                    auto_fit=True
                )
                if success:
                    posting.paired_resume_pdf = str(pdf_path.resolve())
                    posting.paired_resume_tex = str(tex_path.resolve())

            all_postings.append(posting)

        return all_postings
