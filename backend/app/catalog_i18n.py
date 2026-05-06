from __future__ import annotations

from decimal import Decimal
from typing import Any


def kit_display_name(titles: dict[str, Any], locale: str) -> str:
    loc = (locale or "ru").lower()[:8]
    if isinstance(titles, dict):
        v = titles.get(loc) or titles.get("ru") or titles.get("en")
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def price_display_usd(d: Decimal) -> str:
    q = d.quantize(Decimal("0.01"))
    if q == q.to_integral_value():
        return str(int(q))
    s = format(q, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s
