#!/usr/bin/env node
/**
 * Read-only crawler for the "AI名车宝典" desktop app vehicle tree.
 *
 * Purpose: Plan-B scope expansion (2026-10-07 user decision). Harvests the
 * brand -> series -> model-variant skeleton from the app's public plugin API
 * so it can be merged into config/catalog/vehicle_catalog.cn.full.seed.json.
 *
 * What it copies: brand names (cn/tc/en), series names, year/engine/chassis
 * variant dimensions. Public automotive facts only.
 * What it never copies: logos, document URLs, table_link ids, COS objects.
 *
 * Usage:
 *   MCBD_TOKEN=... MCBD_MAC=... node scripts/crawl_mcbd_vehicle_tree.mjs \
 *     --dh-utils /tmp/aimcbd/dh/dh-utils.mjs \
 *     --out data/catalog-import/mcbd
 *
 * --dh-utils must point to the dh-utils ES module extracted from the locally
 * installed app (the module is third-party licensed code and is intentionally
 * not vendored into this repository).
 *
 * Resume: safe to re-run; already-fetched brands/series are skipped based on
 * the checkpoint files in the output directory.
 */

import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

function parseArgs(argv) {
  const args = { out: "data/catalog-import/mcbd", throttleMs: 500, partId: "4" };
  for (let i = 2; i < argv.length; i += 2) {
    const key = String(argv[i]).replace(/^--/, "");
    const value = argv[i + 1];
    if (key === "dh-utils") args.dhUtils = value;
    else if (key === "out") args.out = value;
    else if (key === "throttle-ms") args.throttleMs = Number(value);
    else if (key === "part-id") args.partId = value;
  }
  return args;
}

const args = parseArgs(process.argv);
const TOKEN = process.env.MCBD_TOKEN;
const MAC = process.env.MCBD_MAC;
if (!TOKEN || !MAC) {
  console.error("MCBD_TOKEN and MCBD_MAC env vars are required");
  process.exit(2);
}
if (!args.dhUtils || !fs.existsSync(args.dhUtils)) {
  console.error("--dh-utils <path> is required (module extracted from the installed app)");
  process.exit(2);
}

const DHUtils = (await import(path.resolve(args.dhUtils))).default;
const API = "https://www.aimcbd.cn/plugin.php?id=mcbd_api:car";

fs.mkdirSync(args.out, { recursive: true });
fs.mkdirSync(path.join(args.out, "series"), { recursive: true });
fs.mkdirSync(path.join(args.out, "info"), { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function call(action, params) {
  const priv = DHUtils.generatePrivateKey();
  const pub = DHUtils.calculatePublicKey(priv);
  const body = new URLSearchParams({ ac: action, ...params });
  let lastErr = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const res = await fetch(API, {
        method: "POST",
        headers: {
          "content-type": "application/x-www-form-urlencoded",
          "get-market": "aimcbd",
          "get-time": String(pub),
          "get-token": TOKEN,
          "get-mac": MAC,
          "get-type": "windows",
          "get-language": "zh-Hans",
        },
        body: body.toString(),
      });
      const raw = await res.text();
      let data;
      try {
        data = JSON.parse(raw);
      } catch {
        throw new Error(`non-JSON response (HTTP ${res.status}): ${raw.slice(0, 120)}`);
      }
      if (data?.status === 200) {
        if (data?.data?.time) {
          return DHUtils.decryptResponse(data.data, priv);
        }
        return data.data ?? data;
      }
      if (data?.status === 203) throw new Error("auth pending");
      // 201 / 205 / anything else: caller decides whether it is fatal
      return { __error_status: data?.status, __error_msg: data?.msg };
    } catch (err) {
      lastErr = err;
      await sleep(1500 * (attempt + 1));
    }
  }
  throw lastErr ?? new Error("request failed");
}

function condenseInfo(info) {
  // info_list returns recursive groups following the brand filter chain.
  // Condense to the variant dimensions we keep in the catalog seed.
  const out = {
    years: new Set(),
    engines: new Set(),
    chassis: new Set(),
    fuels: new Set(),
    factories: new Set(),
    model_names: new Set(),
    driving_modes: new Set(),
    variant_count: 0,
  };
  const walk = (node) => {
    if (Array.isArray(node)) {
      node.forEach(walk);
      return;
    }
    if (!node || typeof node !== "object") return;
    if (node.car_id) {
      out.variant_count += 1;
      if (node.model_year) out.years.add(String(node.model_year));
      if (node.engine_no) out.engines.add(String(node.engine_no));
      if (node.Chassis_code) out.chassis.add(String(node.Chassis_code));
      if (node.fuel_type) out.fuels.add(String(node.fuel_type));
      if (node.factory) out.factories.add(String(node.factory));
      if (node.model) out.model_names.add(String(node.model));
      if (node.driving_mode) out.driving_modes.add(String(node.driving_mode));
      return;
    }
    if (Array.isArray(node.children)) walk(node.children);
  };
  walk(info);
  const toSorted = (s) => [...s].filter((v) => v && v !== "null").sort();
  return {
    years: toSorted(out.years),
    engines: toSorted(out.engines),
    chassis_codes: toSorted(out.chassis),
    fuel_types: toSorted(out.fuels),
    factories: toSorted(out.factories),
    model_names: toSorted(out.model_names),
    driving_modes: toSorted(out.driving_modes),
    variant_count: out.variant_count,
  };
}

async function main() {
  const startedAt = Date.now();
  let requests = 0;

  // ---- phase 1: brands ----
  const brandsPath = path.join(args.out, "brands.json");
  let brands;
  if (fs.existsSync(brandsPath)) {
    brands = JSON.parse(fs.readFileSync(brandsPath, "utf8"));
    console.log(`[brands] checkpoint found: ${brands.length} brands`);
  } else {
    const raw = await call("brand_list");
    requests += 1;
    if (!raw || raw.__error_status) throw new Error(`brand_list failed: ${JSON.stringify(raw).slice(0, 120)}`);
    const map = new Map();
    for (const item of [...(raw.recommended || []), ...Object.values(raw.grouped || {}).flat()]) {
      map.set(item.brand_id, item);
    }
    brands = [...map.values()];
    fs.writeFileSync(brandsPath, JSON.stringify(brands, null, 1));
    console.log(`[brands] fetched ${brands.length} brands`);
    await sleep(args.throttleMs);
  }

  // ---- phase 2: series per brand ----
  const brandSeries = new Map();
  for (const brand of brands) {
    const fp = path.join(args.out, "series", `${brand.brand_id}.json`);
    if (fs.existsSync(fp)) {
      brandSeries.set(brand.brand_id, JSON.parse(fs.readFileSync(fp, "utf8")));
      continue;
    }
    const res = await call("series_list", {
      brand_id: brand.brand_id,
      part_id: args.partId,
      part_type: "outside_match",
    });
    requests += 1;
    const series = Array.isArray(res) ? res : [];
    const payload = {
      brand_id: brand.brand_id,
      brand: brand.brand,
      series,
      error: !Array.isArray(res) ? res : undefined,
    };
    fs.writeFileSync(fp, JSON.stringify(payload, null, 1));
    brandSeries.set(brand.brand_id, payload);
    if (requests % 20 === 0) console.log(`[series] ${requests} requests, at ${brand.brand}`);
    await sleep(args.throttleMs);
  }
  const totalSeries = [...brandSeries.values()].reduce((n, b) => n + (b.series?.length || 0), 0);
  console.log(`[series] done: ${totalSeries} series across ${brandSeries.size} brands`);

  // ---- phase 3: model variants per series ----
  let done = 0;
  let consecutiveFailures = 0;
  for (const payload of brandSeries.values()) {
    for (const series of payload.series || []) {
      const fp = path.join(args.out, "info", `${payload.brand_id}_${series.series_id}.json`);
      if (fs.existsSync(fp)) {
        done += 1;
        continue;
      }
      try {
        const res = await call("info_list", {
          brand_id: payload.brand_id,
          series_id: series.series_id,
          part_id: args.partId,
          part_type: "outside_match",
        });
        requests += 1;
        consecutiveFailures = 0;
        const condensed = Array.isArray(res)
          ? condenseInfo(res)
          : { error: res };
        fs.writeFileSync(
          fp,
          JSON.stringify(
            {
              brand_id: payload.brand_id,
              brand: payload.brand,
              series_id: series.series_id,
              series: series.series,
              ...condensed,
            },
            null,
            1,
          ),
        );
      } catch (err) {
        consecutiveFailures += 1;
        console.error(`[info] FAIL ${payload.brand}/${series.series}: ${err.message}`);
        if (consecutiveFailures >= 5) {
          console.error("5 consecutive failures - token may have expired. Stopping for resume.");
          process.exit(1);
        }
      }
      done += 1;
      if (done % 50 === 0) {
        const elapsedMin = ((Date.now() - startedAt) / 60000).toFixed(1);
        console.log(`[info] ${done}/${totalSeries} (${elapsedMin} min, ${requests} requests)`);
      }
      await sleep(args.throttleMs);
    }
  }
  console.log(`[info] complete: ${done}/${totalSeries}, ${requests} requests, ${((Date.now() - startedAt) / 60000).toFixed(1)} min`);
}

await main();
