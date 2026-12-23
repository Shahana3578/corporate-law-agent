"""Source authority. Decided by host name only, never by the language model."""
from urllib.parse import urlsplit

OFFICIAL_SUFFIXES = ("gov.in", "nic.in", "rbi.org.in")
SEARCH_DOMAINS = ["mca.gov.in", "indiacode.nic.in", "egazette.gov.in", "sebi.gov.in", "rbi.org.in",
                  "labour.gov.in", "pib.gov.in", "incometaxindia.gov.in"]


def authority(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    return "official" if any(host == s or host.endswith("." + s) for s in OFFICIAL_SUFFIXES) else "secondary"
