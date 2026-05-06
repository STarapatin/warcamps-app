from __future__ import annotations

import re

_PLAYERS_RE = re.compile(
    r"players\s*:\s*(\d+)\s*\((\d+)\s+max\)",
    re.IGNORECASE | re.MULTILINE,
)


def parse_rust_status_text(text: str) -> tuple[int | None, int | None]:
    """Разбор вывода консольной команды `status` (Rust)."""
    m = _PLAYERS_RE.search(text)
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2))


def hostname_from_status(text: str) -> str | None:
    for line in text.splitlines():
        low = line.lower().strip()
        if low.startswith("hostname:"):
            return line.split(":", 1)[1].strip() or None
    return None
