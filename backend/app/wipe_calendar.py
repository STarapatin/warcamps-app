from __future__ import annotations

import re
from datetime import date

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def validate_iso_date_string(s: str) -> str:
    v = s.strip()
    if not _ISO_DATE.match(v):
        raise ValueError("wipe_date_must_be_yyyy_mm_dd")
    try:
        date.fromisoformat(v)
    except ValueError:
        raise ValueError("wipe_date_invalid_calendar") from None
    return v


def normalize_optional_hhmm(s: str | None) -> str | None:
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    m = _TIME_HHMM.match(t)
    if not m:
        raise ValueError("time_must_be_hh_mm")
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{h:02d}:{mi:02d}"


def normalize_wipe_calendar_dates(values: list[str]) -> list[str]:
    """Уникальные календарные даты YYYY-MM-DD, отсортированные по возрастанию."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in values:
        s = raw.strip()
        if not s or not _ISO_DATE.match(s):
            raise ValueError("wipe_date_must_be_yyyy_mm_dd")
        try:
            date.fromisoformat(s)
        except ValueError:
            raise ValueError("wipe_date_invalid_calendar")
        if s not in seen:
            seen.add(s)
            out.append(s)
    out.sort()
    return out
