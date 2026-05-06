"""Скачивание PNG иконок (CDN обычно без CF challenge)."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

from .config import WIKI_ITEMS180_DIRNAME, default_out_dir, repo_root_from_env

CDN_ICON = "https://wiki.rustclash.com/img/items180/{rust_id}.png"


def download_icons(
    *,
    out_icons: Path | None = None,
    catalog_path: Path | None = None,
    workers: int = 8,
    into_web_public: bool = False,
) -> int:
    """По умолчанию пишет PNG в ``<out>/icons/items180/`` (без прав на web/public).

    В репозиторий копирует шаг ``publish``. Сразу в ``web/public/data/rust-wiki/wiki-items180/``
    — только с ``into_web_public=True`` (нужна запись в каталог сайта).
    """
    out_dir = default_out_dir()
    catalog_path = catalog_path or (out_dir / "items.catalog.json")
    if not catalog_path.is_file():
        raise SystemExit(f"Нет каталога: {catalog_path} — сначала parse")

    data = json.loads(catalog_path.read_text(encoding="utf8"))
    items = data.get("items")
    if not isinstance(items, list):
        raise SystemExit("items.catalog.json: нет items")

    if out_icons is not None:
        dest = out_icons
    elif into_web_public:
        rr = repo_root_from_env()
        dest = rr / "web" / "public" / "data" / "rust-wiki" / WIKI_ITEMS180_DIRNAME
    else:
        dest = out_dir / "icons" / "items180"
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except PermissionError as exc:
        raise SystemExit(
            f"Нет прав на запись: {dest}\n"
            "Запустите без --into-web (иконки в tools/rust-wiki-mirror/out/icons/), "
            "затем ./run.sh publish — или исправьте владельца каталога web/public.",
        ) from exc

    ids = [str(r["id"]).strip() for r in items if isinstance(r, dict) and isinstance(r.get("id"), str)]

    def one(rid: str) -> tuple[str, bool]:
        url = CDN_ICON.format(rust_id=rid)
        target = dest / f"{rid}.png"
        if target.is_file() and target.stat().st_size > 32:
            return rid, True
        try:
            r = httpx.get(url, timeout=60.0, follow_redirects=True, headers={"User-Agent": "WarcampsRustWikiMirror/1.0"})
            if r.status_code == 200 and len(r.content) > 32 and r.content[:8] == b"\x89PNG\r\n\x1a\n":
                target.write_bytes(r.content)
                return rid, True
        except Exception:
            pass
        return rid, False

    ok = 0
    with ThreadPoolExecutor(max_workers=max(1, min(workers, 16))) as ex:
        futs = {ex.submit(one, rid): rid for rid in ids}
        for i, fut in enumerate(as_completed(futs), 1):
            rid, good = fut.result()
            if good:
                ok += 1
            if i % 200 == 0:
                print(f"  … иконок {i}/{len(ids)}", flush=True)
            time.sleep(0)

    print(f"OK icons: {ok}/{len(ids)} → {dest}", flush=True)
    return ok
