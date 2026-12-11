"""Shared, dependency-free consumer-scope rules for capture audit and wave planning."""

from urllib.parse import urlparse

DEFAULT_NON_C_END_PREFIXES = (
    "/ir",
    "/huahuo",
    "/mcn",
    "/e",
    "/bdata",
    "/basc",
    "/cc",
    "/trends",
    "/cool",
    "/b",
    "/protocal",
    "/event",
)

DEFAULT_NON_C_END_HOSTS = (
    "ir.",
    "huahuo.",
    "mcn.",
    "e.",
    "bdata.",
    "cc.",
    "trends.",
    "cool.",
    "cm.",
)

def is_non_c_end_family(family: str, url: str = "") -> bool:
    pu = urlparse(url or "")
    host = (pu.netloc or "").lower()
    if any(host.startswith(h) for h in DEFAULT_NON_C_END_HOSTS):
        return True
    for pref in DEFAULT_NON_C_END_PREFIXES:
        if family == pref or family.startswith(pref + "/"):
            return True
    return False

