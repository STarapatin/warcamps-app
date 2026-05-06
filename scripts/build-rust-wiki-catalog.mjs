#!/usr/bin/env node
/**
 * Собирает `web/public/data/rust-wiki/items.catalog.json` из локального дампа имён + URL изображений
 * (`source/community-item-names-en.raw.json` — см. gist Bonfire Community / rustlabs-подобная схема).
 *
 * CDN иконок в каталоге: https://wiki.rustclash.com/img/items180/{id}.png
 * (страницы вики RustClash с `group=itemlist` за Cloudflare для «голого» curl — браузер/Playwright вручную).
 *
 * Опциональные русские названия: `source/name-ru.overrides.json` → { "rifle.ak": "..." }
 *
 * Usage: из корня репозитория: node scripts/build-rust-wiki-catalog.mjs
 */
import { readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, "..");
const INGEST = join(ROOT, "web", "public", "data", "rust-wiki", "source", "community-item-names-en.raw.json");
const OVERRIDES = join(ROOT, "web", "public", "data", "rust-wiki", "source", "name-ru.overrides.json");
const OUT = join(ROOT, "web", "public", "data", "rust-wiki", "items.catalog.json");
const CDN_BASE = "https://wiki.rustclash.com/img/items180";

function shortNameFromImageUrl(imageUrl) {
  try {
    const u = new URL(imageUrl);
    const seg = u.pathname.split("/").filter(Boolean);
    const base = seg[seg.length - 1];
    if (!base || !base.endsWith(".png")) return null;
    return decodeURIComponent(base.replace(/\.png$/i, ""));
  } catch {
    return null;
  }
}

function isValidId(id) {
  return typeof id === "string" && id.length >= 2 && /^[a-zA-Z0-9._\-]+$/.test(id);
}

async function loadOverrides() {
  try {
    const raw = await readFile(OVERRIDES, "utf8");
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return {};
    const out = {};
    for (const [k, v] of Object.entries(parsed)) {
      if (typeof v === "string" && v.trim() && isValidId(k)) {
        out[k] = v.trim();
      }
    }
    return out;
  } catch {
    return {};
  }
}

async function main() {
  const raw = await readFile(INGEST, "utf8");
  const rows = JSON.parse(raw);
  if (!Array.isArray(rows)) {
    throw new Error("Expected JSON array ingest");
  }
  const overrides = await loadOverrides();
  const dedup = new Map();

  for (const row of rows) {
    if (!row || typeof row.image !== "string" || typeof row.name !== "string") continue;
    const id = shortNameFromImageUrl(row.image.trim());
    if (!id || !isValidId(id)) continue;
    const nameEn = row.name.trim();
    if (!nameEn) continue;
    dedup.set(id, {
      id,
      nameEn,
      nameRu: overrides[id],
      iconUrl: `${CDN_BASE}/${id}.png`,
    });
  }

  const items = [...dedup.values()].sort((a, b) => {
    const c = a.nameEn.localeCompare(b.nameEn, "en", { sensitivity: "base" });
    if (c !== 0) return c;
    return a.id.localeCompare(b.id);
  });

  const catalog = {
    schema: 1,
    generatedAt: new Date().toISOString(),
    source: "web/public/data/rust-wiki/source/community-item-names-en.raw.json",
    sourceNote:
      "English names from community JSON (rustlabs icon URLs in source). Regenerate after updating ingest. RU: name-ru.overrides.json.",
    iconBase: CDN_BASE,
    itemCount: items.length,
    items: items.map(({ id, nameEn, nameRu, iconUrl }) => {
      const row = { id, nameEn, iconUrl };
      if (nameRu) row.nameRu = nameRu;
      return row;
    }),
  };

  await writeFile(OUT, `${JSON.stringify(catalog, null, 2)}\n`, "utf8");
  console.log(`Wrote ${OUT} (${catalog.itemCount} items)`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
