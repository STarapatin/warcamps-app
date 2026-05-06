from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from .config import HOST_EN, HOST_RU

_ALLOWED_HOSTS = frozenset({HOST_EN, HOST_RU})

_DENY_SKIN_TIP_RE = re.compile(
    r"(^|/)(skin|skins|tip|tips)(/|$)",
    re.I,
)

_ALLOWED_GROUP_RE = re.compile(r"group=(itemlist|environment)", re.I)
_ALLOWED_PATH_RE = re.compile(r"^/(item|entity|building)/[^/?#]+/?$", re.I)


def is_allowed_wiki_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except Exception:
        return False
    if p.scheme not in ("http", "https"):
        return False
    host = (p.netloc or "").lower()
    if host not in _ALLOWED_HOSTS:
        return False
    combined = f"{p.path or ''}?{p.query or ''}"
    if _DENY_SKIN_TIP_RE.search(p.path or "") or _DENY_SKIN_TIP_RE.search(combined):
        return False
    low = combined.lower()
    # Разрешаем только:
    # - /item/<slug>
    # - /entity/<slug>
    # - /building/<slug>
    # - group=itemlist|environment
    if "group=" in low:
        return bool(_ALLOWED_GROUP_RE.search(combined))
    return bool(_ALLOWED_PATH_RE.match(p.path or ""))


def normalize_wiki_url(url: str, base: str | None = None) -> str | None:
    abs_url = urljoin(base or "", url) if base else url
    try:
        p = urlparse(abs_url)
    except Exception:
        return None
    if not p.scheme.startswith("http"):
        return None
    host = (p.netloc or "").lower()
    if host not in _ALLOWED_HOSTS:
        return None
    return p._replace(fragment="").geturl()


def extract_wiki_links(html: str, page_url: str) -> list[str]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    out: list[str] = []
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        nu = normalize_wiki_url(href, page_url)
        if nu and is_allowed_wiki_url(nu):
            out.append(nu)
    return out
