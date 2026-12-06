"""Remove tracking junk from copied links (utm_source, fbclid, ...)."""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(
    r"^(?:utm_[a-z_]+|fbclid|gclid|gclsrc|dclid|gbraid|wbraid|msclkid|yclid|twclid|ttclid|igshid|igsh|"
    r"mc_cid|mc_eid|_hsenc|_hsmi|hsa_[a-z]+|mkt_tok|oly_anon_id|oly_enc_id|vero_id|wickedid|"
    r"ref_src|ref_url|s_cid|spm|scm|_ga|_gl|si|feature|pp|share_id|sharer)$", re.I)
# Parameters that only some sites use for tracking.
_SITE_ONLY = {"si": ("youtube.com", "youtu.be", "spotify.com"), "feature": ("youtube.com", "youtu.be"),
              "pp": ("youtube.com",), "igsh": ("instagram.com",), "igshid": ("instagram.com",)}


def clean_url(url: str) -> str:
    """The same link without tracking parameters. Anything that isn't a plain http(s) link is returned as is."""
    raw = url.strip()
    if not re.match(r"^https?://\S+$", raw, re.I):
        return url
    try:
        parts = urlsplit(raw)
    except ValueError:
        return url
    host = parts.netloc.lower()
    kept = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        if _TRACKING.match(k):
            sites = _SITE_ONLY.get(k.lower())
            if sites is None or any(host == s or host.endswith("." + s) for s in sites):
                continue
        kept.append((k, v))
    if len(kept) == len(parse_qsl(parts.query, keep_blank_values=True)):
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept, doseq=True), parts.fragment))
