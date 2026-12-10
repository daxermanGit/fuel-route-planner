"""Pure helpers to match US place names written in different ways ("St. Louis" vs "Saint Louis")."""

import re
import unicodedata

# 50 states + District of Columbia (USPS codes). Canadian provinces in the source CSV are excluded.
US_STATE_NAMES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}  # fmt: skip
US_STATE_CODES = frozenset(US_STATE_NAMES)
# Canadian provinces and territories (several appear in the source CSV); used to reject input.
CANADIAN_REGIONS: dict[str, str] = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories",
    "NU": "Nunavut", "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec",
    "SK": "Saskatchewan", "YT": "Yukon",
}  # fmt: skip
_CANADIAN_REGION_KEYS = frozenset(
    {code.lower() for code in CANADIAN_REGIONS}
    | {name.lower() for name in CANADIAN_REGIONS.values()}
)
_STATE_CODE_BY_NAME = {name.lower(): code for code, name in US_STATE_NAMES.items()}

# Word-level synonyms applied before building a key, so both spellings collapse to one form.
_WORD_SYNONYMS = {"saint": "st", "sainte": "ste", "fort": "ft", "mount": "mt"}

# Trailing legal/statistical descriptors used in Census Gazetteer names ("Austin city").
_CENSUS_SUFFIX = re.compile(
    r"\s+(city and borough|consolidated government|metropolitan government|metro government|"
    r"unified government|urban county|city|town|village|cdp|borough|municipality|township|"
    r"plantation|gore|grant|location|purchase|comunidad|zona urbana)$",
    flags=re.IGNORECASE,
)
_BALANCE = re.compile(r"\s*\(balance\)$", flags=re.IGNORECASE)


def place_key(name: str) -> str:
    """Return a comparison key: accent-free, lowercase, synonyms unified, no spaces/punctuation.

    >>> place_key("St. Louis") == place_key("Saint Louis") == place_key("SAINT-LOUIS")
    True
    """
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_text = "".join(char for char in decomposed if not unicodedata.combining(char)).lower()
    words = re.findall(r"[a-z0-9]+", ascii_text.replace("&", " and "))
    return "".join(_WORD_SYNONYMS.get(word, word) for word in words)


def strip_census_descriptor(census_name: str) -> str:
    """Drop the legal descriptor: "Indianapolis city (balance)" -> "Indianapolis"."""
    without_balance = _BALANCE.sub("", census_name.strip())
    return _CENSUS_SUFFIX.sub("", without_balance).strip()


def city_key_candidates(city: str) -> list[str]:
    """Return the keys to try for a city name from the fuel-price CSV, most specific first."""
    candidates = [place_key(city)]
    without_city_word = re.sub(r"\s+city$", "", city.strip(), flags=re.IGNORECASE)
    if without_city_word != city.strip():
        candidates.append(place_key(without_city_word))
    return list(dict.fromkeys(key for key in candidates if key))


def normalize_state(value: str) -> str | None:
    """Return the USPS code for a code or full state name ("tx", "Texas" -> "TX"), else None."""
    cleaned = value.strip()
    if cleaned.upper() in US_STATE_CODES:
        return cleaned.upper()
    return _STATE_CODE_BY_NAME.get(cleaned.lower())


def is_canadian_region(value: str) -> bool:
    """Return True for a Canadian province/territory code or name ("ON", "Ontario")."""
    return value.strip().lower() in _CANADIAN_REGION_KEYS
