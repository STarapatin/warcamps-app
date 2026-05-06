"""CLI: python -m rust_wiki_mirror <команда>.

Флаги --out и --repo задаются после имени подкоманды, например:
  ./run.sh all --repo /home/me/WARCAMPS
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from .config import default_out_dir, default_storage_state, repo_root_from_env
from .fetch_crawl import crawl_html, login_interactive
from .icons_dl import download_icons
from .media_dl import download_media
from .parse_build import parse_items_and_entities
from .publish import publish_mirror


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def main() -> int:
    _common = argparse.ArgumentParser(add_help=False)
    _common.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Каталог вывода (по умолчанию …/tools/rust-wiki-mirror/out)",
    )
    _common.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Корень монорепо WarCamps (для publish и icons; не каталог tools/rust-wiki-mirror)",
    )

    p = argparse.ArgumentParser(description="Зеркало RustClash Wiki (Python + Playwright)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("login", help="Один раз: браузер, Cloudflare, сохранить storage-state.json")
    sp.add_argument("--headless", action="store_true", help="Без окна (обычно не подходит для Cloudflare)")
    sp.add_argument("--channel", default=os.environ.get("PLAYWRIGHT_CHROME_CHANNEL", "").strip() or None)

    sp = sub.add_parser("fetch", parents=[_common], help="Скачать HTML по ссылкам (нужен login)")
    sp.add_argument("--max-pages", type=int, default=_int_env("RUST_WIKI_MAX_PAGES", 8000))
    sp.add_argument("--headed", action="store_true")
    sp.add_argument("--channel", default=os.environ.get("PLAYWRIGHT_CHROME_CHANNEL", "").strip() or None)
    sp.add_argument(
        "--only-slugs",
        dest="only_slugs",
        metavar="SPEC",
        default=None,
        help="Только перечисленные страницы EN+RU (ENV RUST_WIKI_FETCH_ONLY): "
        "item:assault-rifle;entity:bear;building:armored-doorway",
    )

    sp = sub.add_parser("parse", parents=[_common], help="HTML → JSON (details, entities, buildings, категории)")
    sp.add_argument(
        "--parse-only",
        dest="parse_only",
        metavar="SPEC",
        default=None,
        help="Узкий прогон в ENV RUST_WIKI_PARSE_ONLY (формат: item:slug;entity:slug;building:slug)",
    )

    sp = sub.add_parser(
        "media",
        parents=[_common],
        help="Скачать все /img/* из scraped JSON и raw_html → out/media/",
    )
    sp.add_argument("--workers", type=int, default=10)

    sp = sub.add_parser(
        "icons",
        parents=[_common],
        help="Скачать PNG в out/icons/items180 (по умолчанию); в web/public — флаг --into-web",
    )
    sp.add_argument("--workers", type=int, default=8)
    sp.add_argument(
        "--into-web",
        action="store_true",
        help="Писать сразу в web/public/data/rust-wiki/wiki-items180 (нужны права на каталог)",
    )

    sub.add_parser("publish", parents=[_common], help="Скопировать JSON из out/ в web/public/data/rust-wiki/")

    sp = sub.add_parser("all", parents=[_common], help="fetch + parse + icons + media + publish (без login)")
    sp.add_argument("--headed-fetch", action="store_true", help="Playwright с окном на этапе fetch")
    sp.add_argument("--max-pages", type=int, default=_int_env("RUST_WIKI_MAX_PAGES", 8000))
    sp.add_argument(
        "--only-slugs",
        dest="only_slugs",
        metavar="SPEC",
        default=None,
        help="Узкий fetch+parse: те же slug, что для --parse-only (ставит RUST_WIKI_FETCH_ONLY и RUST_WIKI_PARSE_ONLY)",
    )

    ns = p.parse_args()

    out_raw = getattr(ns, "out", None)
    repo_raw = getattr(ns, "repo", None)
    out = out_raw or default_out_dir()
    if out_raw:
        os.environ["RUST_WIKI_OUT_DIR"] = str(out.resolve())
    if repo_raw:
        os.environ["WARCAMPS_REPO_ROOT"] = str(repo_raw.resolve())

    state = default_storage_state()

    if ns.cmd == "login":
        login_interactive(
            state_path=state,
            headless=bool(ns.headless),
            channel=ns.channel,
        )
        return 0

    if ns.cmd == "fetch":
        fo = getattr(ns, "only_slugs", None)
        if fo:
            os.environ["RUST_WIKI_FETCH_ONLY"] = fo.strip()
        crawl_html(
            out_dir=out,
            state_path=state,
            headless=not ns.headed,
            channel=ns.channel,
            max_pages=ns.max_pages,
        )
        return 0

    if ns.cmd == "parse":
        po = getattr(ns, "parse_only", None)
        if po:
            os.environ["RUST_WIKI_PARSE_ONLY"] = po.strip()
        parse_items_and_entities(out_dir=out, rr=repo_root_from_env())
        return 0

    if ns.cmd == "media":
        download_media(out_dir=out, workers=int(getattr(ns, "workers", 10)))
        return 0

    if ns.cmd == "icons":
        download_icons(workers=ns.workers, into_web_public=bool(getattr(ns, "into_web", False)))
        return 0

    if ns.cmd == "publish":
        publish_mirror(out_dir=out, rr=repo_root_from_env())
        return 0

    if ns.cmd == "all":
        headed = bool(getattr(ns, "headed_fetch", False))
        only = getattr(ns, "only_slugs", None)
        if only:
            spec = only.strip()
            os.environ["RUST_WIKI_FETCH_ONLY"] = spec
            os.environ["RUST_WIKI_PARSE_ONLY"] = spec
        crawl_html(
            out_dir=out,
            state_path=state,
            headless=not headed,
            channel=os.environ.get("PLAYWRIGHT_CHROME_CHANNEL", "").strip() or None,
            max_pages=ns.max_pages,
        )
        parse_items_and_entities(out_dir=out, rr=repo_root_from_env())
        download_icons()
        download_media(out_dir=out)
        publish_mirror(out_dir=out, rr=repo_root_from_env())
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
