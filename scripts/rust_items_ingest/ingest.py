#!/usr/bin/env python3
"""
Rust items без Playwright: community ingest JSON → PNG → items.catalog.json + NDJSON → **Postgres**
(`rust_catalog_*`; если есть `source/scraped/details/*.json`, подмешиваются **имена EN/RU и описания с вики**).

Зависимости: httpx; для выгрузки в БД — окружение API (DATABASE_URL и пакет `app` под `/app` или `backend/`).

**После зеркала вики** (`tools/rust-wiki-mirror/run.sh …`): **`./scripts/rust_wiki_data_refresh.sh`** — derived JSON и синк в Postgres; импорт только в БД: **`backend/scripts/import_rust_wiki_data.py`**. Если нужны свежие PNG из community JSON: **`WITH_COMMUNITY_INGEST=1 ./scripts/rust_wiki_data_refresh.sh`** или **`scripts/rust_catalog_full_pipeline.sh`**.

  python3 scripts/rust_items_ingest/ingest.py

  docker compose -f compose.yaml -f compose.dev.yaml exec api \\
    python3 /workspace/scripts/rust_items_ingest/ingest.py

Повторная заливка в БД (+ обновление имён из scraped/details, без пересборки из community):

  python3 scripts/rust_items_ingest/ingest.py --sync-only

Только файлы без БД:

  python3 scripts/rust_items_ingest/ingest.py --no-sync-db

Только собрать JSON из уже имеющихся icons/*.png:

  python3 scripts/rust_items_ingest/ingest.py --no-download
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

ID_RE = re.compile(r"^[a-zA-Z0-9._\-]+$")


def repo_root_from_here() -> Path:
    return Path(__file__).resolve().parents[2]


def short_name_from_image_url(url: str) -> str | None:
    try:
        path = urlparse(url.strip()).path.strip("/")
        seg = [p for p in path.split("/") if p]
        if not seg:
            return None
        base = seg[-1]
        if not base.lower().endswith(".png"):
            return None
        return unquote(base[:-4])
    except Exception:
        return None


def is_valid_id(i: str) -> bool:
    return bool(i) and len(i) >= 2 and bool(ID_RE.fullmatch(i))


def load_overrides(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf8"))
        if not isinstance(raw, dict):
            return {}
        out: dict[str, str] = {}
        for k, v in raw.items():
            if isinstance(k, str) and isinstance(v, str) and v.strip() and is_valid_id(k):
                out[k] = v.strip()
        return out
    except Exception:
        return {}


def dedup_items(ingest: list[dict[str, Any]]) -> dict[str, tuple[str, str]]:
    dedup: dict[str, tuple[str, str]] = {}
    for row in ingest:
        if not isinstance(row, dict):
            continue
        img = row.get("image")
        name = row.get("name")
        if not isinstance(img, str) or not isinstance(name, str):
            continue
        img_s, name_s = img.strip(), name.strip()
        if not img_s or not name_s:
            continue
        iid = short_name_from_image_url(img_s)
        if not iid or not is_valid_id(iid):
            continue
        dedup[iid] = (name_s, img_s)
    return dedup


def inject_backend_app_into_syspath(rr: Path) -> None:
    """Находит корень backend (docker: /app; локально: <repo>/backend) и добавляет в sys.path."""

    rr = rr.resolve()
    candidates = []
    dock = Path("/app")
    if (dock / "app").is_dir():
        candidates.append(dock.resolve())
    be = rr / "backend"
    if (be / "app").is_dir():
        candidates.append(be.resolve())
    if not candidates:
        raise RuntimeError(
            "Не найден Python-пакет app (ожидался /app или <repo-root>/backend). "
            "Для сборки только JSON запустите с --no-sync-db.",
        )
    root = candidates[0]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def sync_rust_catalog_db(rr: Path, *, enrich_catalog: bool = True) -> int:
    inject_backend_app_into_syspath(rr)
    from app.rust_catalog.sync_from_catalog import enrich_catalog_json_from_scraped_details, sync_rust_catalog_to_db

    if enrich_catalog:
        enrich_catalog_json_from_scraped_details(rr)
    return sync_rust_catalog_to_db(rr)


def try_download(
    client: httpx.Client,
    *,
    url: str,
    dest: Path,
    user_agent: str,
) -> tuple[bool, str]:
    try:
        r = client.get(url.strip(), headers={"User-Agent": user_agent})
        if r.status_code != 200:
            return False, f"HTTP {r.status_code}"
        ctype = (r.headers.get("content-type") or "").lower()
        body = r.content
        if len(body) < 32:
            return False, "short body"
        if "png" not in ctype and not body.startswith(b"\x89PNG"):
            return False, f"unexpected type {ctype!r}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return True, "ok"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def main() -> int:
    root = repo_root_from_here()
    parser = argparse.ArgumentParser(description="Rust items: download icons + rebuild catalog.")
    parser.add_argument("--repo-root", type=Path, default=root, help="Корень репозитория.")
    parser.add_argument(
        "--ingest",
        type=Path,
        default=Path("web/public/data/rust-wiki/source/community-item-names-en.raw.json"),
        help="Ingest относительно repo-root.",
    )
    parser.add_argument(
        "--overrides",
        type=Path,
        default=Path("web/public/data/rust-wiki/source/name-ru.overrides.json"),
    )
    parser.add_argument(
        "--icons-dir",
        type=Path,
        default=Path("web/public/data/rust-wiki/icons"),
    )
    parser.add_argument(
        "--catalog-out",
        type=Path,
        default=Path("web/public/data/rust-wiki/items.catalog.json"),
    )
    parser.add_argument(
        "--manifest-out",
        type=Path,
        default=Path("web/public/data/rust-wiki/source/ingest-python.manifest.json"),
    )
    parser.add_argument(
        "--export-out",
        type=Path,
        default=Path("web/public/data/rust-wiki/source/items.export.ndjson"),
    )
    parser.add_argument(
        "--fallback-template",
        default="https://wiki.rustclash.com/img/items180/{id}.png",
        help="Fallback URL если primary не скачался.",
    )
    parser.add_argument("--timeout", type=float, default=45.0)
    parser.add_argument(
        "--user-agent",
        default="WarCampsRustIngest/1.0 (+https://warcamps.local)",
    )
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument(
        "--no-sync-db",
        action="store_true",
        help="Не вызывать заливку в Postgres (только items.catalog.json, manifest, ndjson, иконки).",
    )
    parser.add_argument(
        "--sync-only",
        action="store_true",
        help="Ничего не качать: обогатить items.catalog.json из scraped/details (если есть) и залить в Postgres.",
    )
    parser.add_argument(
        "--no-enrich-catalog",
        action="store_true",
        help="Перед синком не перезаписывать имена в items.catalog.json из scraped/details.",
    )
    ns = parser.parse_args()

    rr: Path = ns.repo_root.resolve()

    if ns.sync_only:
        if ns.no_sync_db:
            parser.error("--sync-only несовместим с --no-sync-db")
        if ns.no_download:
            parser.error("--sync-only несовместим с --no-download")
        try:
            return sync_rust_catalog_db(rr, enrich_catalog=not ns.no_enrich_catalog)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    ingest_path = rr / ns.ingest
    icons_dir_rr = rr / ns.icons_dir
    catalog_out = rr / ns.catalog_out
    manifest_out = rr / ns.manifest_out
    export_out = rr / ns.export_out
    overrides_path = rr / ns.overrides
    tmpl: str | None = (ns.fallback_template or "").strip() or None

    if not ingest_path.is_file():
        print(f"Нет ingest: {ingest_path}", file=sys.stderr)
        return 1

    raw = json.loads(ingest_path.read_text(encoding="utf8"))
    if not isinstance(raw, list):
        print("ingest: ожидается JSON array", file=sys.stderr)
        return 1

    overrides = load_overrides(overrides_path)
    dedup = dedup_items(raw)
    if not dedup:
        print("ingest: пусто после разбора id", file=sys.stderr)
        return 1

    public_root = rr / "web" / "public"
    manifest_failed: list[dict[str, str]] = []
    downloaded = 0

    def process_one(
        client: httpx.Client | None,
        iid: str,
        source_url: str,
    ) -> tuple[str, str | None]:
        """Возвращает (iconUrl для каталога, used_url или None)."""
        nonlocal downloaded
        dest = icons_dir_rr / f"{iid}.png"

        if ns.no_download:
            if dest.is_file():
                rel = dest.relative_to(public_root)
                return ("/" + rel.as_posix(), None)
            if tmpl:
                return (tmpl.format(id=iid), None)
            return (source_url, None)

        assert client is not None
        errors: list[str] = []
        for candidate in (source_url, tmpl.format(id=iid) if tmpl else ""):
            if not candidate or not candidate.strip():
                continue
            ok, err = try_download(client, url=candidate, dest=dest, user_agent=ns.user_agent)
            if ok:
                downloaded += 1
                rel = dest.relative_to(public_root)
                return ("/" + rel.as_posix(), candidate)
            errors.append(f"{candidate}: {err}")

        manifest_failed.append({"id": iid, "errors": "; ".join(errors)})
        if tmpl:
            return (tmpl.format(id=iid), None)
        return (source_url, None)

    if ns.no_download:
        client_ctx: httpx.Client | None = None
    else:
        client_ctx = httpx.Client(timeout=ns.timeout, follow_redirects=True)

    items_out: list[dict[str, str]] = []
    export_lines: list[str] = []

    try:
        for iid in sorted(dedup.keys()):
            name_en, source_url = dedup[iid]
            icon_url, used = process_one(client_ctx, iid, source_url)
            name_ru = overrides.get(iid)

            row: dict[str, str] = {
                "id": iid,
                "nameEn": name_en,
                "iconUrl": icon_url,
            }
            if name_ru:
                row["nameRu"] = name_ru
            items_out.append(row)

            expo: dict[str, str | None] = {
                "id": iid,
                "name_en": name_en,
                "name_ru": name_ru,
                "icon_url": icon_url,
                "icon_source_url": source_url,
                "download_used_url": used,
            }
            export_lines.append(json.dumps(expo, ensure_ascii=False))

    finally:
        if client_ctx is not None:
            client_ctx.close()

    items_out.sort(key=lambda x: (x["nameEn"].lower(), x["id"]))

    try:
        icon_base = "/" + icons_dir_rr.resolve().relative_to(public_root.resolve()).as_posix().rstrip("/")
    except ValueError:
        icon_base = "/data/rust-wiki/icons"

    catalog = {
        "schema": 1,
        "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": str(ns.ingest.as_posix()),
        "sourceNote": (
            "Python ingest: community JSON + downloaded icons (scripts/rust_items_ingest/ingest.py). "
            "RU: name-ru.overrides.json. iconUrl — локальный /data/... или fallback CDN."
        ),
        "iconBase": icon_base,
        "itemCount": len(items_out),
        "items": items_out,
    }

    catalog_out.parent.mkdir(parents=True, exist_ok=True)
    catalog_out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

    manifest = {
        "schema": 1,
        "generatedAt": catalog["generatedAt"],
        "ingest": str(ns.ingest.as_posix()),
        "iconsDir": str(ns.icons_dir.as_posix()),
        "noDownload": ns.no_download,
        "downloadedCount": downloaded,
        "itemCount": len(items_out),
        "failed": manifest_failed,
    }
    manifest_out.parent.mkdir(parents=True, exist_ok=True)
    manifest_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

    export_out.write_text("\n".join(export_lines) + "\n", encoding="utf8")

    print(
        f"OK: items={len(items_out)}, downloaded_png={downloaded}, "
        f"failures={len(manifest_failed)}\n{catalog_out}\n{export_out}\n{manifest_out}",
        file=sys.stderr,
    )

    if ns.no_sync_db:
        return 0

    try:
        db_code = sync_rust_catalog_db(rr, enrich_catalog=not ns.no_enrich_catalog)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if db_code != 0:
        return db_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
