/**
 * Типизированный снимок для калькуляторов: числа из EN-таба destroyed-by и строки craft.
 * Запуск из корня: node scripts/build-wiki-calc-typed.mjs
 * Читает: web/public/data/rust-wiki/source/scraped/details/*.json
 *         и web/public/data/rust-wiki/source/scraped/buildings/*.json (цели рейда без rustId)
 * Пишет: web/public/data/rust-wiki/derived/wiki-calc-typed.json
 */
import fs from "node:fs/promises";
import path from "node:path";

const DETAILS = path.join(process.cwd(), "web/public/data/rust-wiki/source/scraped/details");
const BUILDINGS = path.join(process.cwd(), "web/public/data/rust-wiki/source/scraped/buildings");
const OUT = path.join(process.cwd(), "web/public/data/rust-wiki/derived/wiki-calc-typed.json");
/** Префикс ключа в калькуляторе: не пересекается с short_name предметов (там нет «b:»). */
const BKEY = (slug) => `b:${slug}`;
const MAX_RAID_ROWS = Number(process.env.WIKI_TYPED_MAX_RAID || 96);
const MAX_CRAFT_ROWS = Number(process.env.WIKI_TYPED_MAX_CRAFT || 24);
const WIKI_INT_SENTINEL = 2_100_000_000;
const WIKI_ORIGIN = "https://wiki.rustclash.com";

function wikiAbsFromPath(iconPath) {
  if (!iconPath || typeof iconPath !== "string") return null;
  const p = iconPath.trim();
  if (!p) return null;
  const abs = p.startsWith("/") ? p : `/${p}`;
  return `${WIKI_ORIGIN}${abs}`;
}

function numLoose(s) {
  if (s == null) return null;
  const t = String(s).replace(/,/g, ".").replace(/×/g, "").replace(/~/g, "").trim();
  if (!t || t === "-" || /^n\/?a$/i.test(t)) return null;
  const m = t.match(/-?\d+(\.\d+)?/);
  if (!m) return null;
  const n = Number(m[0]);
  return Number.isFinite(n) ? n : null;
}

function headerNorm(h) {
  return String(h || "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

function colIndexByKeywords(headers, keywords) {
  const hs = headers.map(headerNorm);
  for (let i = 0; i < hs.length; i++) {
    const h = hs[i];
    if (keywords.every((k) => h.includes(k))) return i;
  }
  for (let i = 0; i < hs.length; i++) {
    const h = hs[i];
    if (keywords.some((k) => h.includes(k))) return i;
  }
  return -1;
}

/**
 * Часто первая ячейка строки пустая (колонка под иконку в HTML), тогда cells.length === headers.length + 1
 * и ячейка с индексом H по заголовку лежит в cells[H + offset].
 */
function headerRowCellOffset(headers, cells) {
  if (!Array.isArray(headers) || !Array.isArray(cells)) return 0;
  const d = cells.length - headers.length;
  if (d <= 0) return 0;
  if (d === 1) {
    const c0 = cells[0];
    const links0 = Array.isArray(c0?.links) ? c0.links : [];
    const t0 = typeof c0?.text === "string" ? c0.text.trim() : "";
    const dv0 = c0?.dataValue != null ? String(c0.dataValue).trim() : "";
    const empty = links0.length === 0 && !t0 && (!dv0 || dv0 === "-");
    return empty ? 1 : 0;
  }
  return 0;
}

function sanitizeWikiNumber(n) {
  if (n == null || !Number.isFinite(n)) return null;
  if (Math.abs(n) >= WIKI_INT_SENTINEL) return null;
  return n;
}

/** У строений под «Tool» часто две колонки: только иконка, затем ссылка/slug. */
function lastToolColumnIndex(headers, toolHeaderIdx) {
  if (!Array.isArray(headers) || toolHeaderIdx < 0) return toolHeaderIdx;
  let last = toolHeaderIdx;
  for (let hi = toolHeaderIdx + 1; hi < headers.length; hi++) {
    const hn = headerNorm(headers[hi]);
    if (hn === "") last = hi;
    else break;
  }
  return last;
}

function scoreToolCandidate(cell) {
  if (!cell) return 0;
  const links = Array.isArray(cell.links) ? cell.links : [];
  if (links.some((l) => l && typeof l.itemSlug === "string" && l.itemSlug.trim())) return 4;
  if (links.some((l) => l && typeof l.href === "string" && /\/item\//.test(l.href))) return 3;
  if (links.some((l) => l && (l.label || l.href))) return 2;
  const dv = cell.dataValue != null ? String(cell.dataValue).trim() : "";
  const tx = typeof cell.text === "string" ? cell.text.trim() : "";
  if (tx || (dv && dv !== "-")) return 1;
  return 0;
}

function parseRaidRow(headers, cells) {
  const off = headerRowCellOffset(headers, cells);
  const cellAt = (headerIdx) => {
    if (headerIdx < 0) return undefined;
    const i = headerIdx + off;
    return i < cells.length ? cells[i] : undefined;
  };
  const dvAt = (headerIdx) => {
    const c = cellAt(headerIdx);
    return c && typeof c.dataValue === "string" ? c.dataValue : null;
  };
  const txAt = (headerIdx) => {
    const c = cellAt(headerIdx);
    return c && typeof c.text === "string" ? c.text : null;
  };

  const toolH =
    colIndexByKeywords(headers, ["tool"]) >= 0
      ? colIndexByKeywords(headers, ["tool"])
      : colIndexByKeywords(headers, ["инструмент"]);
  const toolHeaderIdx = toolH >= 0 ? toolH : 0;
  const lastToolHi = lastToolColumnIndex(headers, toolHeaderIdx);
  let toolCell = cellAt(toolHeaderIdx) || {};
  let bestScore = scoreToolCandidate(toolCell);
  for (let hi = toolHeaderIdx + 1; hi <= lastToolHi; hi++) {
    const c = cellAt(hi);
    const s = scoreToolCandidate(c);
    if (s > bestScore) {
      toolCell = c;
      bestScore = s;
    }
  }

  const dmgIdx =
    colIndexByKeywords(headers, ["damage"]) >= 0
      ? colIndexByKeywords(headers, ["damage"])
      : colIndexByKeywords(headers, ["урон"]);
  const qtyIdx =
    colIndexByKeywords(headers, ["quantity"]) >= 0
      ? colIndexByKeywords(headers, ["quantity"])
      : colIndexByKeywords(headers, ["количеств"]);
  const sulIdx =
    colIndexByKeywords(headers, ["sulfur"]) >= 0
      ? colIndexByKeywords(headers, ["sulfur"])
      : colIndexByKeywords(headers, ["сер"]);
  const timeIdx =
    colIndexByKeywords(headers, ["time"]) >= 0
      ? colIndexByKeywords(headers, ["time"])
      : colIndexByKeywords(headers, ["врем"]);

  const toolText = typeof toolCell.text === "string" ? toolCell.text.trim() : "";
  const links = Array.isArray(toolCell.links) ? toolCell.links : [];
  const mainLink = links.find((l) => l && typeof l === "object" && (l.label || l.href)) || null;
  const toolLabel =
    (mainLink && typeof mainLink.label === "string" && mainLink.label.trim()) ||
    (typeof toolCell.dataValue === "string" && toolCell.dataValue.trim()) ||
    toolText ||
    "";

  const damage = sanitizeWikiNumber(dmgIdx >= 0 ? numLoose(dvAt(dmgIdx) ?? txAt(dmgIdx)) : null);
  const quantity = sanitizeWikiNumber(qtyIdx >= 0 ? numLoose(dvAt(qtyIdx) ?? txAt(qtyIdx)) : null);
  let sulfur = sanitizeWikiNumber(sulIdx >= 0 ? numLoose(dvAt(sulIdx) ?? txAt(sulIdx)) : null);
  if (sulIdx >= 0 && sulfur == null && txAt(sulIdx)) {
    const m = String(txAt(sulIdx)).match(/×\s*([\d.,]+)/);
    if (m) sulfur = sanitizeWikiNumber(numLoose(m[1]));
  }

  let timeText = null;
  if (timeIdx >= 0) {
    const tt = txAt(timeIdx)?.trim();
    if (tt) timeText = tt;
  }

  return {
    toolLabel,
    itemSlug: mainLink && typeof mainLink.itemSlug === "string" ? mainLink.itemSlug.trim() : null,
    damage,
    quantity,
    sulfur,
    timeText,
  };
}

function parseCraftRow(cells) {
  const bits = [];
  for (const cell of cells) {
    const links = Array.isArray(cell?.links) ? cell.links : [];
    for (const ln of links) {
      if (!ln || typeof ln !== "object") continue;
      const slug = typeof ln.itemSlug === "string" ? ln.itemSlug.trim() : null;
      const qty = typeof ln.qtyHint === "string" ? ln.qtyHint.trim() : null;
      if (slug) bits.push({ itemSlug: slug, qtyHint: qty });
    }
  }
  return bits.length ? { ingredients: bits } : null;
}

function extractFromDetail(raw) {
  const rustId = typeof raw.rustId === "string" && raw.rustId.trim() ? raw.rustId.trim() : null;
  if (!rustId) return null;
  const en = raw.locales?.en;
  const tabs = en?.tabs;
  if (!tabs || typeof tabs !== "object") return null;
  const out = {};
  const wikiSlug = typeof raw.wikiSlug === "string" && raw.wikiSlug.trim() ? raw.wikiSlug.trim() : null;

  const raid = tabs["destroyed-by"];
  if (raid && Array.isArray(raid.rows) && Array.isArray(raid.headers)) {
    const rows = raid.rows.slice(0, MAX_RAID_ROWS).map((r) => {
      const cells = Array.isArray(r?.cells) ? r.cells : [];
      return parseRaidRow(raid.headers, cells);
    });
    out.raid = { headers: raid.headers, rows };
  }

  const craft = tabs.craft;
  if (craft && Array.isArray(craft.rows)) {
    const rows = craft.rows.slice(0, MAX_CRAFT_ROWS).map((r) => {
      const cells = Array.isArray(r?.cells) ? r.cells : [];
      return parseCraftRow(cells);
    });
    out.craft = { headers: craft.headers || [], rows: rows.filter(Boolean) };
  }

  return Object.keys(out).length ? { rustId, wikiSlug, ...out } : null;
}

function extractFromBuilding(raw) {
  const wikiSlug =
    typeof raw.wikiSlug === "string" && raw.wikiSlug.trim() ? raw.wikiSlug.trim() : null;
  if (!wikiSlug) return null;
  const rustId = BKEY(wikiSlug);
  const titles = raw.titles && typeof raw.titles === "object" ? raw.titles : {};
  const nameEn = typeof titles.en === "string" && titles.en.trim() ? titles.en.trim() : wikiSlug;
  const nameRu =
    typeof titles.ru === "string" && titles.ru.trim() ? titles.ru.trim() : null;
  const en = raw.locales?.en;
  const tabs = en?.tabs;
  if (!tabs || typeof tabs !== "object") return null;
  const out = { kind: "building", nameEn, nameRu, wikiSlug, rustId };
  const iconRel = typeof en?.iconPath === "string" ? en.iconPath.trim() : "";
  const iconUrl = wikiAbsFromPath(iconRel);
  if (iconUrl) out.iconUrl = iconUrl;

  const raid = tabs["destroyed-by"];
  if (raid && Array.isArray(raid.rows) && Array.isArray(raid.headers)) {
    const rows = raid.rows.slice(0, MAX_RAID_ROWS).map((r) => {
      const cells = Array.isArray(r?.cells) ? r.cells : [];
      return parseRaidRow(raid.headers, cells);
    });
    out.raid = { headers: raid.headers, rows };
  }

  const craft = tabs.craft;
  if (craft && Array.isArray(craft.rows)) {
    const rows = craft.rows.slice(0, MAX_CRAFT_ROWS).map((r) => {
      const cells = Array.isArray(r?.cells) ? r.cells : [];
      return parseCraftRow(cells);
    });
    out.craft = { headers: craft.headers || [], rows: rows.filter(Boolean) };
  }

  if (!out.raid?.rows?.length && !out.craft?.rows?.length) return null;
  return out;
}

async function main() {
  let names;
  try {
    names = await fs.readdir(DETAILS);
  } catch (e) {
    console.error("No details:", e.message);
    process.exit(1);
  }
  const items = {};
  for (const name of names) {
    if (!name.endsWith(".json") || name.includes(".raw.")) continue;
    let raw;
    try {
      raw = JSON.parse(await fs.readFile(path.join(DETAILS, name), "utf8"));
    } catch {
      continue;
    }
    const block = extractFromDetail(raw);
    if (block) items[block.rustId] = block;
  }

  let buildingCount = 0;
  try {
    const bnames = await fs.readdir(BUILDINGS);
    for (const name of bnames) {
      if (!name.endsWith(".json") || name.includes(".raw.")) continue;
      let raw;
      try {
        raw = JSON.parse(await fs.readFile(path.join(BUILDINGS, name), "utf8"));
      } catch {
        continue;
      }
      if (raw.kind !== "building") continue;
      const block = extractFromBuilding(raw);
      if (block && items[block.rustId] == null) {
        items[block.rustId] = block;
        buildingCount += 1;
      }
    }
  } catch {
    /* buildings dir optional */
  }

  const payload = {
    schema: 3,
    generatedAt: new Date().toISOString(),
    note:
      "Typed hints from EN destroyed-by + craft links (items + buildings with key b:{wikiSlug}); merge with public/data/raid-damage.json in app code.",
    itemCount: Object.keys(items).length,
    buildingCount,
    items,
  };
  await fs.mkdir(path.dirname(OUT), { recursive: true });
  await fs.writeFile(OUT, JSON.stringify(payload), "utf8");
  console.error("OK", OUT, "entries=", payload.itemCount, "buildings=", payload.buildingCount);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
