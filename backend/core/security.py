"""Host / Origin validation. CORS only tells browsers what they may *read*; it does not stop a request from
being *sent*. These checks reject DNS-rebinding (bad Host) and cross-site state changes (bad Origin/Referer)."""
from typing import Mapping, Optional
from urllib.parse import urlparse

STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}

def check_request(method: str, headers: Mapping[str, str], allowed_hosts, allowed_origins,
                  strict_origin: bool = False) -> Optional[str]:
    """Return a rejection reason, or None if the request is acceptable."""
    if (headers.get("host") or "").lower() not in allowed_hosts:
        return "Host header not allowed"
    if method.upper() not in STATE_CHANGING:
        return None
    origin = headers.get("origin")
    if origin is not None:
        return None if origin.lower() in allowed_origins else "Origin not allowed"  # also rejects "null"
    referer = headers.get("referer")
    if referer:
        p = urlparse(referer)
        return None if f"{p.scheme}://{p.netloc}".lower() in allowed_origins else "Referer not allowed"
    site = headers.get("sec-fetch-site")
    if site and site.lower() not in ("same-origin", "none"):
        return "Cross-site request blocked"
    if strict_origin:
        return "Origin header required"
    return None  # no browser headers at all: a local script/curl, which a web page cannot forge
