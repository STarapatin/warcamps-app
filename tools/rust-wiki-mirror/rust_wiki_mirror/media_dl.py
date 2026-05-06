"""Скачивание всех /img/* из scraped JSON и group=*.html → out/media/<bucket>/."""

from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

from .config import default_out_dir

_IMG_SRC_RE = re.compile(r'"(/img/[^"\'\s>]+)"')
_URL_IMG_RE = re.compile(r'https://(?:wiki|ru-wiki)\.rustclash\.com(/img/[^\s"\')]+)')


def _bucket_for_path(img_path: str) -> str:
    """img_path вида /img/items180/foo.png → bucket items180."""
    low = img_path.lower().strip("/")
    parts = [p for p in low.split("/") if p]
    if len(parts) >= 2 and parts[0] == "img":
        seg = parts[1]
        if seg in ("items180", "items40", "items20", "screenshots", "bb"):
            return seg
    return "other"


def _collect_urls_from_json(obj: object, found: set[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_urls_from_json(v, found)
    elif isinstance(obj, list):
        for x in obj:
            _collect_urls_from_json(x, found)
    elif isinstance(obj, str):
        s = obj.strip()
        if s.startswith("/img/"):
            found.add(s.split("?")[0])
        for m in _URL_IMG_RE.findall(s):
            found.add(m.split("?")[0])


def _collect_urls_from_html(html: str, found: set[str]) -> None:
    for m in _IMG_SRC_RE.findall(html):
        found.add(m.split("?")[0])


def collect_media_urls(out_dir: Path | None = None) -> set[str]:
    out_dir = out_dir or default_out_dir()
    found: set[str] = set()

    scraped_root = out_dir / "scraped"
    for sub in ("details", "entities", "buildings"):
        d = scraped_root / sub
        if not d.is_dir():
            continue
        for p in d.glob("*.json"):
            try:
                raw = json.loads(p.read_text(encoding="utf8"))
            except json.JSONDecodeError:
                continue
            _collect_urls_from_json(raw, found)

    rel_path = out_dir / "scraped" / "relationships.json"
    if rel_path.is_file():
        try:
            raw = json.loads(rel_path.read_text(encoding="utf8"))
            _collect_urls_from_json(raw, found)
        except json.JSONDecodeError:
            pass

    wc = out_dir / "wiki-categories.json"
    if wc.is_file():
        try:
            raw = json.loads(wc.read_text(encoding="utf8"))
            _collect_urls_from_json(raw, found)
        except json.JSONDecodeError:
            pass

    raw_html = out_dir / "raw_html"
    if raw_html.is_dir():
        for html_path in raw_html.rglob("*.html"):
            try:
                _collect_urls_from_html(html_path.read_text(encoding="utf8", errors="replace"), found)
            except OSError:
                pass

    return found


def download_media(*, out_dir: Path | None = None, workers: int = 10) -> Path:
    """Пишет ``out_dir/media/<bucket>/…``, ``media-manifest.json``."""
    out_dir = out_dir or default_out_dir()
    urls = sorted(collect_media_urls(out_dir))
    media_root = out_dir / "media"
    media_root.mkdir(parents=True, exist_ok=True)

    origin = "https://wiki.rustclash.com"

    manifest_entries: list[dict[str, object]] = []
    ok = 0

    def one(rel: str) -> tuple[str, bool, str | None]:
        rel_clean = rel.split("?")[0].strip()
        if not rel_clean.startswith("/img/"):
            return rel_clean, False, None
        bucket = _bucket_for_path(rel_clean)
        fname = rel_clean.rstrip("/").split("/")[-1]
        if not fname:
            return rel_clean, False, None
        dest_dir = media_root / bucket
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / fname
        if dest.is_file() and dest.stat().st_size > 16:
            return rel_clean, True, f"{bucket}/{fname}"
        url = origin + rel_clean
        try:
            r = httpx.get(
                url,
                timeout=90.0,
                follow_redirects=True,
                headers={"User-Agent": "WarcampsRustWikiMirror/1.1"},
            )
            if r.status_code == 200 and len(r.content) > 8:
                dest.write_bytes(r.content)
                return rel_clean, True, f"{bucket}/{fname}"
        except Exception:
            pass
        return rel_clean, False, None

    with ThreadPoolExecutor(max_workers=max(1, min(workers, 20))) as ex:
        futs = {ex.submit(one, u): u for u in urls}
        for fut in as_completed(futs):
            rel_clean, good, local_rel = fut.result()
            if good:
                ok += 1
            manifest_entries.append(
                {
                    "wikiPath": rel_clean,
                    "localPath": (f"/data/rust-wiki/media/{local_rel}" if local_rel else None),
                    "ok": good,
                },
            )

    manifest_entries.sort(key=lambda x: str(x.get("wikiPath", "")))
    man_path = media_root / "media-manifest.json"
    man_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "downloaded": ok,
                "total": len(urls),
                "entries": manifest_entries,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf8",
    )
    print(f"OK media: {ok}/{len(urls)} файлов → {media_root}", flush=True)
    return media_root
