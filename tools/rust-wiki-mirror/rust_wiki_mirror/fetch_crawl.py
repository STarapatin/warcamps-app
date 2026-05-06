"""Скачивание HTML через Playwright (Cloudflare) и обход по ссылкам."""

from __future__ import annotations

import json
import os
import random
import time
from collections import deque
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from playwright.sync_api import sync_playwright

from .config import HOST_EN, HOST_RU, SEED_URLS, UA, default_out_dir, default_storage_state
from .url_policy import extract_wiki_links, is_allowed_wiki_url, normalize_wiki_url


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _html_path(out_dir: Path, url: str) -> Path:
    """Путь вида raw_html/wiki.rustclash.com/item/assault-rifle.html.

    Симметрично `parse_build._read_html_for_url`: slug-сегменты декодируем,
    чтобы файл с апострофом/амперсандом сохранялся как `captain's-log.html`,
    а не `captain%27s-log.html` (иначе parse не находит HTML).
    """
    p = urlparse(url)
    host = (p.netloc or "").lower()
    rel = (p.path or "/").strip("/")
    if p.query:
        rel = f"{rel}?{p.query}"
    segments = [unquote(s).replace("?", "_Q_") for s in rel.split("/") if s]
    if not segments:
        segments = ["index"]
    fname = segments[-1]
    if not fname.endswith(".html"):
        fname += ".html"
    segments[-1] = fname
    dest: Path = out_dir / "raw_html" / host
    for seg in segments:
        dest = dest / seg
    dest.parent.mkdir(parents=True, exist_ok=True)
    return dest


def _scroll_itemlist(page, rounds: int = 28) -> None:
    time.sleep(4.6)
    try:
        page.evaluate(
            """async (n) => {
              for (let i = 0; i < n; i++) {
                window.scrollBy(0, 900);
                await new Promise((r) => setTimeout(r, 350));
              }
            }""",
            max(8, min(80, rounds)),
        )
    except Exception:
        pass


def _retryable_http_status(st: int) -> bool:
    return st in (403, 429, 503, 0)


def _looks_like_cf_challenge(html: str) -> bool:
    if not html or len(html) < 800:
        return True
    low = html.lower()
    if "cf-mitigated" in low:
        return True
    if "just a moment" in low and "cloudflare" in low:
        return True
    if "checking your browser" in low:
        return True
    # нормальная страница предмета
    if "#left-column" in html or "left-column" in low or "main-icon" in low or "info-block" in low:
        return False
    if "group=itemlist" in low and "tab-block" in low:
        return False
    return "challenges.cloudflare.com" in low


def _urls_from_fetch_only_spec(raw: str) -> list[str]:
    """RUST_WIKI_FETCH_ONLY — тот же формат, что RUST_WIKI_PARSE_ONLY (см. parse_build)."""
    out: list[str] = []
    for part in raw.split(";"):
        part = part.strip()
        if not part or ":" not in part:
            continue
        kind, rest = part.split(":", 1)
        kl = kind.strip().lower()
        for seg in rest.split(","):
            s = seg.strip()
            if not s:
                continue
            path: str | None = None
            if kl == "item":
                path = f"/item/{quote(s, safe='-_.~')}"
            elif kl == "entity":
                path = f"/entity/{quote(s, safe='-_.~')}"
            elif kl == "building":
                path = f"/building/{quote(s, safe='-_.~')}"
            if not path:
                continue
            for host in (HOST_EN, HOST_RU):
                u = normalize_wiki_url(f"https://{host}{path}")
                if u and is_allowed_wiki_url(u):
                    out.append(u)
    return out


def _safe_close_playwright(page, context, browser) -> None:
    for obj, name in ((page, "page"), (context, "context"), (browser, "browser")):
        if obj is None:
            continue
        try:
            obj.close()
        except Exception:
            pass


def _fetch_one_url(
    page,
    url: str,
    *,
    is_group: bool,
    lang: str,
    itemlist_scroll_rounds: int,
) -> tuple[int, str | None]:
    """HTTP-статус и HTML или None при окончательной неудаче."""
    max_att = max(1, min(12, _env_int("RUST_WIKI_FETCH_MAX_RETRIES", 6)))
    backoff_base = max(4000, _env_int("RUST_WIKI_403_BACKOFF_MS", 16_000))
    page_wait_ms = max(600, _env_int("RUST_WIKI_PAGE_WAIT_MS", 2400))

    last_st = 0
    for attempt in range(1, max_att + 1):
        try:
            page.set_extra_http_headers({"Accept-Language": lang})
            res = page.goto(url, wait_until="domcontentloaded", timeout=240_000)
            last_st = res.status if res else 0
            time.sleep(page_wait_ms / 1000.0)

            if last_st >= 400 and _retryable_http_status(last_st) and attempt < max_att:
                wait_ms = min(
                    200_000,
                    int(backoff_base * (1.75 ** max(0, attempt - 2)) + random.random() * 4000),
                )
                print(
                    f"  ↳ HTTP {last_st} — пауза {wait_ms // 1000}s, повтор {attempt + 1}/{max_att} ({url[:72]}…)",
                    flush=True,
                )
                time.sleep(wait_ms / 1000.0)
                continue

            if last_st >= 400:
                return last_st, None

            if is_group:
                _scroll_itemlist(page, itemlist_scroll_rounds)

            html = page.content()
            if _looks_like_cf_challenge(html) and attempt < max_att:
                wait_ms = min(180_000, int(backoff_base * (1.4 ** (attempt - 1)) + random.random() * 3000))
                print(
                    f"  ↳ похоже на CF challenge — пауза {wait_ms // 1000}s, повтор {attempt + 1}/{max_att}",
                    flush=True,
                )
                time.sleep(wait_ms / 1000.0)
                continue

            return last_st, html

        except Exception as exc:
            last_st = 0
            if attempt < max_att:
                wait_ms = min(120_000, int(backoff_base * (1.2 ** (attempt - 1))))
                print(f"  ↳ ошибка: {exc!s} — ждём {wait_ms // 1000}s, повтор {attempt + 1}/{max_att}", flush=True)
                time.sleep(wait_ms / 1000.0)
                continue
            print(f"[warn] fetch fail {url}: {exc}", flush=True)
            return 0, None

    return last_st, None


def crawl_html(
    *,
    out_dir: Path | None = None,
    state_path: Path | None = None,
    max_pages: int = 8000,
    delay_ms: tuple[int, int] | None = None,
    headless: bool = True,
    channel: str | None = None,
    itemlist_scroll_rounds: int = 28,
) -> Path:
    out_dir = out_dir or default_out_dir()
    state_path = state_path or default_storage_state()
    if not state_path.is_file():
        raise SystemExit(
            f"Нет сессии Playwright: {state_path}\n"
            "Сначала: python -m rust_wiki_mirror login",
        )

    if delay_ms is None:
        # ru-wiki чаще банит; базовые паузы выше дефолта Node-скрейпера
        delay_ms = (
            _env_int("RUST_WIKI_DELAY_MS_MIN", 3200),
            _env_int("RUST_WIKI_DELAY_MS_MAX", 6200),
        )
    ru_mult = max(1.0, min(3.5, float(os.environ.get("RUST_WIKI_RU_DELAY_MULT", "1.75") or "1.75")))

    raw_root = out_dir / "raw_html"
    raw_root.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "fetch-manifest.json"
    visited: set[str] = set()
    saved: dict[str, str] = {}

    fetch_only_raw = os.environ.get("RUST_WIKI_FETCH_ONLY", "").strip()
    only_urls = _urls_from_fetch_only_spec(fetch_only_raw) if fetch_only_raw else []
    link_crawl = not bool(fetch_only_raw)

    queue: deque[str] = deque()
    if only_urls:
        for u in only_urls:
            if u not in queue:
                queue.append(u)
        max_pages = min(max_pages, max(len(only_urls), 1))
    else:
        for u in SEED_URLS:
            nu = normalize_wiki_url(u)
            if nu and is_allowed_wiki_url(nu):
                queue.append(nu)

        # EN: докачать /building/* по списку файлов из RU-зеркала (если уже есть после прошлого fetch).
        ru_bdir = raw_root / HOST_RU / "building"
        if ru_bdir.is_dir():
            for f in sorted(ru_bdir.glob("*.html")):
                slug = f.stem
                bu = normalize_wiki_url(f"https://{HOST_EN}/building/{slug}")
                if bu and is_allowed_wiki_url(bu):
                    queue.append(bu)

    launch_kwargs: dict = {
        "headless": headless,
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--disable-features=IsolateOrigins,site-per-process",
        ],
        "ignore_default_args": ["--enable-automation"],
    }
    if channel:
        launch_kwargs["channel"] = channel

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            storage_state=str(state_path),
            viewport={"width": 1390, "height": 900},
            user_agent=UA,
            locale="en-US",
            color_scheme="dark",
        )
        page = context.new_page()
        # Не дёргать сеть для уже валидных страниц: ускоряет выборочные доборы.
        skip_existing = bool(int(os.environ.get("RUST_WIKI_SKIP_EXISTING", "1") or "1"))
        try:
            while queue and len(visited) < max_pages:
                url = queue.popleft()
                if url in visited:
                    continue

                is_group = "group=itemlist" in url or "group=environment" in url
                lang = "ru-RU,ru;q=0.9,en;q=0.5" if "ru-wiki" in url else "en-US,en;q=0.9"

                # Если HTML уже скачан и не похож на CF challenge — переиспользуем без сети.
                dest = _html_path(out_dir, url)
                if skip_existing and dest.is_file() and dest.stat().st_size > 4_000:
                    try:
                        cached = dest.read_text(encoding="utf8", errors="replace")
                    except OSError:
                        cached = ""
                    if cached and not _looks_like_cf_challenge(cached):
                        visited.add(url)
                        saved[url] = str(dest.relative_to(out_dir))
                        if link_crawl:
                            for link in extract_wiki_links(cached, url):
                                if link not in visited:
                                    queue.append(link)
                        continue

                st, html = _fetch_one_url(
                    page,
                    url,
                    is_group=is_group,
                    lang=lang,
                    itemlist_scroll_rounds=itemlist_scroll_rounds,
                )

                visited.add(url)

                if not html:
                    print(f"[warn] HTTP {st} (нет HTML) {url}", flush=True)
                    continue

                dest.write_text(html, encoding="utf8")
                saved[url] = str(dest.relative_to(out_dir))

                if link_crawl:
                    for link in extract_wiki_links(html, url):
                        if link not in visited:
                            queue.append(link)

                lo, hi = delay_ms[0], delay_ms[1]
                if "ru-wiki" in url:
                    lo = int(lo * ru_mult)
                    hi = int(hi * ru_mult)
                gap = random.randint(lo, hi) / 1000.0
                time.sleep(gap)
        except KeyboardInterrupt:
            print("\n[info] Прервано пользователем (Ctrl+C). Частичный manifest будет записан.", flush=True)
        finally:
            _safe_close_playwright(page, context, browser)

    manifest = {
        "schema": 1,
        "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pageCount": len(saved),
        "urls": saved,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"OK fetch: {len(saved)} страниц → {out_dir}", flush=True)
    return manifest_path


def login_interactive(
    *,
    state_path: Path | None = None,
    headless: bool = False,
    channel: str | None = None,
) -> Path:
    state_path = state_path or default_storage_state()
    state_path.parent.mkdir(parents=True, exist_ok=True)

    launch_kwargs: dict = {
        "headless": headless,
        "args": ["--disable-blink-features=AutomationControlled"],
        "ignore_default_args": ["--enable-automation"],
    }
    if channel:
        launch_kwargs["channel"] = channel

    print("Откроется браузер. Пройдите Cloudflare при необходимости.", flush=True)
    print(f"RU: {SEED_URLS[0]}", flush=True)
    input("Когда страница RU загрузится — Enter ")

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(
            viewport={"width": 1390, "height": 900},
            user_agent=UA,
            locale="ru-RU",
            extra_http_headers={"Accept-Language": "ru-RU,ru;q=0.9"},
        )
        page = context.new_page()
        page.goto(SEED_URLS[0], wait_until="domcontentloaded", timeout=240_000)
        input("RU готов — Enter для шага EN (или Ctrl+C чтобы сохранить только RU)… ")

        print(f"EN: https://{urlparse(SEED_URLS[2]).netloc}/", flush=True)
        skip = input("Открыть EN wiki для cookie? [Enter=yes / n=skip]: ").strip().lower()
        if skip != "n" and skip != "no":
            page.goto("https://wiki.rustclash.com/", wait_until="domcontentloaded", timeout=240_000)
            input("EN готов — Enter чтобы сохранить storage… ")

        context.storage_state(path=str(state_path))
        _safe_close_playwright(page, context, browser)

    print(f"Сохранено: {state_path}", flush=True)
    return state_path
