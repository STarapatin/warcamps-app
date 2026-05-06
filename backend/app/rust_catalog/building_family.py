"""Тип блока строения после снятия префиксов материала/лодки с wiki_slug (для фильтра в каталоге)."""

from __future__ import annotations

# Порядок: итеративно снимаем слева (triangle-boat-floor → floor).
_BUILDING_SLUG_PREFIXES: tuple[str, ...] = (
    "twig",
    "wooden",
    "wood",
    "stone",
    "metal",
    "armored",
    "hqm",
    "boat",
    "triangle",
    "square",
)


def building_family_slug(wiki_slug: str) -> str:
    """Напр. ``metal-wall`` → ``wall``, ``triangle-boat-hull`` → ``hull``."""
    s = (wiki_slug or "").strip().lower()
    if not s:
        return "unknown"
    changed = True
    while changed:
        changed = False
        for p in _BUILDING_SLUG_PREFIXES:
            prefix = f"{p}-"
            if s.startswith(prefix):
                s = s[len(prefix) :]
                changed = True
                break
    return s or "unknown"
