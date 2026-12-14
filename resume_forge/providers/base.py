"""Base ATS Provider and shared filtering / text utilities."""

import html
import json
import re
import urllib.request
import urllib.error
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Set, TYPE_CHECKING

if TYPE_CHECKING:
    from ..core.hunter import JobPosting

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/html, */*"
}

ISO_COUNTRY_MAP = {
    "us": "USA", "usa": "USA", "united states": "USA",
    "uk": "GBR", "gbr": "GBR", "united kingdom": "GBR",
    "ca": "CAN", "can": "CAN", "canada": "CAN",
    "de": "DEU", "deu": "DEU", "germany": "DEU",
    "in": "IND", "ind": "IND", "india": "IND",
    "ch": "CHE", "che": "CHE", "switzerland": "CHE",
    "fr": "FRA", "fra": "FRA", "france": "FRA",
    "nl": "NLD", "nld": "NLD", "netherlands": "NLD",
    "au": "AUS", "aus": "AUS", "australia": "AUS",
    "ie": "IRL", "irl": "IRL", "ireland": "IRL",
    "sg": "SGP", "sgp": "SGP", "singapore": "SGP",
    "jp": "JPN", "jpn": "JPN", "japan": "JPN",
    "se": "SWE", "swe": "SWE", "sweden": "SWE",
    "es": "ESP", "esp": "ESP", "spain": "ESP",
    "it": "ITA", "ita": "ITA", "italy": "ITA",
    "pl": "POL", "pol": "POL", "poland": "POL",
    "br": "BRA", "bra": "BRA", "brazil": "BRA"
}

ISO_2_MAP = {
    "us": "us", "usa": "us", "united states": "us",
    "uk": "gb", "gbr": "gb", "united kingdom": "gb",
    "ca": "ca", "can": "ca", "canada": "ca",
    "de": "de", "deu": "de", "germany": "de",
    "in": "in", "ind": "in", "india": "in",
    "ch": "ch", "che": "ch", "switzerland": "ch",
    "fr": "fr", "fra": "fr", "france": "fr",
    "nl": "nl", "nld": "nl", "netherlands": "nl",
    "au": "au", "aus": "au", "australia": "au",
    "ie": "ie", "irl": "ie", "ireland": "ie",
    "sg": "sg", "sgp": "sg", "singapore": "sg",
    "jp": "jp", "jpn": "jp", "japan": "jp",
    "se": "se", "swe": "se", "sweden": "se",
    "es": "es", "esp": "es", "spain": "es",
    "it": "it", "ita": "it", "italy": "it",
    "pl": "pl", "pol": "pl", "poland": "pl",
    "br": "br", "bra": "br", "brazil": "br"
}

REMOTE_TERMS = {"remote", "anywhere", "worldwide", "distributed", "virtual", "telecommute", "wfh"}
EARLY_CAREER_BASE_TERMS = ("intern", "internship", "student", "summer student", "co-op", "coop", "trainee")
EARLY_CAREER_SYNONYMS = ("intern", "interns", "internship", "internships", "student", "students", "summer student", "co-op", "coop", "trainee", "trainees")
_EARLY_CAREER_RE = re.compile(
    r'\b(?:intern|interns|internship|internships|student|students|summer\s+student|co-op|coop|trainee|trainees)\b'
)


def clean_html(raw_html: str) -> str:
    """Strips HTML markup and decodes entities into clean plain text."""
    if not raw_html:
        return ""
    clean = html.unescape(raw_html)
    clean = re.sub(r'<[^<]+?>', ' ', clean)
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


# NOTE: mirrors core.hunter._match_location (see the note there); the two
# implementations are intentionally duplicated for now and must stay in sync.
def match_location(job_location_str: str, target_location: str = "") -> bool:
    """Matches job location against requested location query.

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

        if token in ("ca", "can", "canada"):
            if _CA_PROVINCE_RE.search(job_loc_raw) or any(
                re.search(r'\b' + re.escape(c) + r'\b', job_loc_lower) for c in _LOCATION_ALIASES["canada"]
            ):
                return True
            continue

        candidates = (token,) + _LOCATION_ALIASES.get(token, ())
        if any(re.search(r'\b' + re.escape(c) + r'\b', job_loc_lower) for c in candidates):
            return True

        iso_code = ISO_COUNTRY_MAP.get(token)
        if iso_code and re.search(r'\b' + re.escape(iso_code.lower()) + r'\b', job_loc_lower):
            return True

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


def is_remote_location(location: str, description: str = "") -> bool:
    """Returns True when a posting is explicitly remote/distributed."""
    text = f"{location or ''} {description or ''}".lower()
    return any(re.search(r'\b' + re.escape(word) + r'\b', text) for word in _REMOTE_WORDS)



def match_seniority(title: str, target_seniority: str = "all", role_query: str = "") -> bool:
    """Matches role title against target seniority level, preventing false positives."""
    sen = (target_seniority or "all").lower().strip()
    title_lower = title.lower()
    query_lower = (role_query or "").lower()

    if sen == "all":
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


def _match_single_role_phrase(title_lower: str, phrase: str, early_career_synonyms) -> bool:
    phrase_clean = phrase.strip().lower()
    if not phrase_clean:
        return True

    has_early_match = bool(_EARLY_CAREER_RE.search(title_lower))
    if not has_early_match and any(s not in EARLY_CAREER_SYNONYMS for s in early_career_synonyms):
        extra = [s for s in early_career_synonyms if s not in EARLY_CAREER_SYNONYMS]
        has_early_match = any(re.search(r'\b' + re.escape(term) + r'\b', title_lower) for term in extra)

    if phrase_clean in EARLY_CAREER_BASE_TERMS:
        return has_early_match

    tokens = [tok.strip() for tok in phrase_clean.split() if tok.strip()]
    for tok in tokens:
        if tok in EARLY_CAREER_BASE_TERMS:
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


def match_role(title: str,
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
    if not match_seniority(title, seniority, role_query):
        return False

    if not role_query:
        return True

    # Support comma-separated role alternatives (OR matching)
    sub_queries = [sq.strip() for sq in role_query.split(",") if sq.strip()]
    if not sub_queries:
        return True

    syns = EARLY_CAREER_SYNONYMS
    if re.search(r'\bfellow\b', role_query.lower()):
        syns = syns + ("fellow",)

    return any(_match_single_role_phrase(title_lower, sq, syns) for sq in sub_queries)


def match_experience(description: str,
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


def match_grad_year(title: str, description: str, target_year: Optional[int]) -> bool:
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
    supported_years: Set[int] = set()
    for y1, y2 in cohort_mentions:
        if y1:
            supported_years.add(int(y1))
        if y2:
            supported_years.add(int(y2))
            if y1:
                for yr in range(int(y1), int(y2) + 1):
                    supported_years.add(yr)
    return target_year in supported_years


class BaseATSProvider(ABC):
    """Abstract base class for ATS API providers and scrapers.
    
    All standard ATS providers and third-party custom plugins inherit from this class.
    """
    name: str = "base"

    @abstractmethod
    def fetch_jobs(self, role: str = "", location: str = "", limit: int = 10) -> List["JobPosting"]:
        """Queries the ATS platform and returns verified, structured JobPosting objects."""
        raise NotImplementedError
