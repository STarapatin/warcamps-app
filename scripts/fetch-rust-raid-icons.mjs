#!/usr/bin/env node
/**
 * Загружает PNG иконки предметов Rust в web/public/raid/item-icons/{id}.png
 * по манифесту web/public/data/raid-item-icons.manifest.json
 *
 * Использование: из корня репозитория: node scripts/fetch-rust-raid-icons.mjs
 */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, "..");
const MANIFEST = join(ROOT, "web", "public", "data", "raid-item-icons.manifest.json");
const DEST_DIR = join(ROOT, "web", "public", "raid", "item-icons");

async function main() {
  const raw = await readFile(MANIFEST, "utf8");
  const manifest = JSON.parse(raw);
  const explosives = manifest.explosives;
  if (!explosives || typeof explosives !== "object") {
    throw new Error("manifest.explosives missing");
  }
  const pattern = manifest.cdnPattern || "https://wiki.rustclash.com/img/items180/{shortName}.png";
  await mkdir(DEST_DIR, { recursive: true });

  for (const [id, meta] of Object.entries(explosives)) {
    const shortName = meta?.shortName;
    if (typeof shortName !== "string" || !shortName) {
      console.warn(`skip ${id}: no shortName`);
      continue;
    }
    const url = pattern.replace("{shortName}", () => shortName);
    const outPath = join(DEST_DIR, `${id}.png`);
    process.stdout.write(`${id} <- ${shortName} ... `);
    try {
      const res = await fetch(url, {
        redirect: "follow",
        headers: { Accept: "image/png,*/*" },
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status} ${url}`);
      }
      const buf = Buffer.from(await res.arrayBuffer());
      if (buf.length < 32 || buf[0] !== 0x89) {
        throw new Error(`Not a PNG: ${url}`);
      }
      await writeFile(outPath, buf);
      console.log("ok");
    } catch (e) {
      console.log("FAIL", e instanceof Error ? e.message : e);
      process.exitCode = 1;
    }
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
