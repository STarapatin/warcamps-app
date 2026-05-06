/**
 * Снимок табов «крафт» и «рейд» (destroyed-by) из scraped/details для внешних калькуляторов.
 * Запуск из корня репозитория: node scripts/extract-wiki-calc-snapshot.mjs
 */
import fs from "node:fs/promises";
import path from "node:path";

const DETAILS = path.join(process.cwd(), "web/public/data/rust-wiki/source/scraped/details");
const OUT = path.join(process.cwd(), "web/public/data/rust-wiki/derived/wiki-calc-snapshot.json");

const ALLOWED = new Set(["craft", "destroyed-by"]);
/** Снимок для репозитория: одна локаль + ограничение строк (полный прогон — см. флаги в скрипте). */
const MAX_ROWS_PER_TAB = Number(process.env.WIKI_CALC_MAX_ROWS || 32);
const LOCALES_ONLY = (process.env.WIKI_CALC_LOCALES || "en").split(",").map((s) => s.trim()).filter(Boolean);

function compactTable(tab) {
  if (!tab || typeof tab !== "object") return null;
  const headers = Array.isArray(tab.headers) ? tab.headers.map((h) => (typeof h === "string" ? h : "")) : [];
  const rows = Array.isArray(tab.rows) ? tab.rows.slice(0, MAX_ROWS_PER_TAB) : [];
  const outRows = [];
  for (const row of rows) {
    const cells = Array.isArray(row?.cells) ? row.cells : [];
    outRows.push(
      cells.map((c) => {
        if (!c || typeof c !== "object") return { text: "" };
        const text = typeof c.text === "string" ? c.text : "";
        const links = Array.isArray(c.links)
          ? c.links.map((l) =>
              l && typeof l === "object"
                ? {
                    label: typeof l.label === "string" ? l.label : "",
                    itemSlug: typeof l.itemSlug === "string" ? l.itemSlug : null,
                    entitySlug: typeof l.entitySlug === "string" ? l.entitySlug : null,
                  }
                : null,
            )
          : [];
        return { text, links: links.filter(Boolean) };
      }),
    );
  }
  if (!outRows.length && !headers.length) return null;
  return { headers, rows: outRows };
}

async function main() {
  let names;
  try {
    names = await fs.readdir(DETAILS);
  } catch (e) {
    console.error("No details dir:", DETAILS, e.message);
    process.exit(1);
  }
  const jsonFiles = names.filter((n) => n.endsWith(".json"));
  const items = {};
  for (const file of jsonFiles) {
    const p = path.join(DETAILS, file);
    let raw;
    try {
      raw = JSON.parse(await fs.readFile(p, "utf8"));
    } catch {
      continue;
    }
    const rustId = typeof raw.rustId === "string" && raw.rustId.trim() ? raw.rustId.trim() : file.replace(/\.json$/i, "");
    const locales = raw.locales && typeof raw.locales === "object" ? raw.locales : null;
    if (!locales) continue;
    const entry = {};
    let any = false;
    for (const loc of LOCALES_ONLY.length ? LOCALES_ONLY : ["en", "ru"]) {
      const L = locales[loc];
      const tabs = L && typeof L === "object" && L.tabs && typeof L.tabs === "object" ? L.tabs : null;
      if (!tabs) continue;
      if (!entry[loc]) entry[loc] = {};
      for (const key of ALLOWED) {
        const t = tabs[key];
        const c = compactTable(t);
        if (c) {
          entry[loc][key] = c;
          any = true;
        }
      }
    }
    if (any) items[rustId] = entry;
  }
  const payload = {
    schema: 1,
    generatedAt: new Date().toISOString(),
    source: "web/public/data/rust-wiki/source/scraped/details",
    note: `craft + destroyed-by; locales=${LOCALES_ONLY.join(",")}; maxRowsPerTab=${MAX_ROWS_PER_TAB}. Full dump: WIKI_CALC_LOCALES=en,ru WIKI_CALC_MAX_ROWS=9999`,
    itemCount: Object.keys(items).length,
    items,
  };
  await fs.mkdir(path.dirname(OUT), { recursive: true });
  await fs.writeFile(OUT, JSON.stringify(payload), "utf8");
  console.error("OK wrote", OUT, "items=", payload.itemCount);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
