#!/usr/bin/env python3
"""Build the full-market vehicle catalog seed from the NEV seed + surveyed tree.

Plan-B scope expansion (user decision 2026-10-07): the catalog moves from
CN new-energy-only to the full China market (domestic / joint-venture /
import, all fuel types).

Inputs:
  config/catalog/vehicle_catalog.cn.nev.seed.json     (high-fidelity NEV base)
  data/catalog-import/mcbd/brands.json                (surveyed brand layer)
  data/catalog-import/mcbd/series/<brand_id>.json     (surveyed series layer)
  data/catalog-import/mcbd/info/<brand>_<series>.json (condensed variants)

Output:
  config/catalog/vehicle_catalog.cn.full.seed.json    (scope=all_fuel_types)

Only public automotive facts are copied (brand/series names, years, engines,
chassis codes, factories). No third-party logos, document links, or internal
database ids are carried over.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from catalog import validate_catalog  # noqa: E402
from catalog.vehicle_catalog import VALID_DRILL_DIMENSIONS  # noqa: E402

NEV_SEED = ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"
CRAWL_DIR = ROOT / "data" / "catalog-import" / "mcbd"
OUTPUT = ROOT / "config" / "catalog" / "vehicle_catalog.cn.full.seed.json"

SOURCE_PROVENANCE = {
    "source_id": "mcbd_vehicle_tree_2026_10_07",
    "source_type": "external_app_survey",
    "note": "vehicle tree skeleton from read-only survey of a mechanic reference app; public automotive facts only",
}

# Crawl brand -> existing seed brand node (same company, different naming).
BRAND_EQUIVALENCE = {
    "吉利几何": "几何",
    "长安深蓝": "深蓝",
    "五菱": "上汽通用五菱",
    "宝骏": "上汽通用五菱",
    "大通": "上汽大通",
    "福田": "福田汽车",
    "Smart": "smart",
}

# Crawl brand -> existing seed group name, for brands that clearly belong to
# an existing 集团 but do not exist as a seed brand node yet.
BRAND_TO_EXISTING_GROUP = {
    "吉利": "吉利集团",
    "领克": "吉利集团",
    "奇瑞": "奇瑞集团",
    "荣威": "上汽集团",
    "名爵": "上汽集团",
    "启辰": "其他主流品牌",
    "长安": "长安集团",
    "长安启源": "长安集团",
    "长安欧尚": "长安集团",
    "iCAR": "奇瑞集团",
    "萤火虫": "蔚来集团",
    "尊界": "华为智选",
}

# Ownership classification for brands that need a NEW group. This is an
# editorial, capital-structure-based classification (SGMW 五菱/宝骏 merge into
# the seed 上汽通用五菱 node instead of appearing here).
NEW_BRAND_OWNERSHIP: dict[str, str] = {
    # domestic passenger
    "中华": "domestic_passenger",
    "东风奕派": "domestic_passenger",
    "东风纳米": "domestic_passenger",
    "东风风度": "domestic_passenger",
    "东风风神": "domestic_passenger",
    "东风风行": "domestic_passenger",
    "传祺": "domestic_passenger",
    "享界": "domestic_passenger",
    "众泰": "domestic_passenger",
    "凯翼": "domestic_passenger",
    "北京汽车": "domestic_passenger",
    "北京越野": "domestic_passenger",
    "北汽新能源": "domestic_passenger",
    "合创": "domestic_passenger",
    "吉利雷达": "domestic_passenger",
    "哈弗": "domestic_passenger",
    "坦克": "domestic_passenger",
    "长城": "domestic_passenger",
    "长安启源": "domestic_passenger",
    "长安欧尚": "domestic_passenger",
    "极石": "domestic_passenger",
    "极越": "domestic_passenger",
    "枫叶": "domestic_passenger",
    "高合": "domestic_passenger",
    "猛士": "domestic_passenger",
    "赛力斯": "domestic_passenger",
    "捷达": "domestic_passenger",
    "奔腾": "domestic_passenger",
    "海马": "domestic_passenger",
    "红旗": "domestic_passenger",
    "陆风": "domestic_passenger",
    "睿蓝": "domestic_passenger",
    # joint venture
    "丰田": "joint_venture",
    "本田": "joint_venture",
    "日产": "joint_venture",
    "别克": "joint_venture",
    "雪佛兰": "joint_venture",
    "凯迪拉克": "joint_venture",
    "林肯": "joint_venture",
    "Jeep": "joint_venture",
    "马自达": "joint_venture",
    "三菱": "joint_venture",
    "现代": "joint_venture",
    "标致": "joint_venture",
    "雪铁龙": "joint_venture",
    "DS": "joint_venture",
    "斯柯达": "joint_venture",
    "捷豹": "joint_venture",
    "路虎": "joint_venture",
    "讴歌": "joint_venture",
    # import
    "劳斯莱斯": "import",
    "宾利": "import",
    "玛莎拉蒂": "import",
    "路特斯": "import",
    "捷尼赛思": "import",
    "道奇": "import",
    "克莱斯勒": "import",
    "菲亚特": "import",
    "雷诺": "import",
    "铃木": "import",
    "斯巴鲁": "import",
    "西亚特": "import",
    # commercial
    "开瑞": "commercial",
    "金杯": "commercial",
    "江铃": "commercial",
    "五十铃": "commercial",
}

# Group naming for new domestic multi-brand families.
FAMILY_GROUPS: dict[str, tuple[str, str]] = {
    # crawl brand -> (group name, ownership)
    "东风风神": ("东风集团", "domestic_passenger"),
    "东风风行": ("东风集团", "domestic_passenger"),
    "东风奕派": ("东风集团", "domestic_passenger"),
    "东风纳米": ("东风集团", "domestic_passenger"),
    "东风风度": ("东风集团", "domestic_passenger"),
    "长城": ("长城集团", "domestic_passenger"),
    "哈弗": ("长城集团", "domestic_passenger"),
    "坦克": ("长城集团", "domestic_passenger"),
    "中华": ("华晨集团", "domestic_passenger"),
    "北京汽车": ("北京汽车集团", "domestic_passenger"),
    "北京越野": ("北京汽车集团", "domestic_passenger"),
    "北汽新能源": ("北京汽车集团", "domestic_passenger"),
}

EXTRA_ENERGY_TYPES = [
    {"code": "ICE_GAS", "name_cn": "汽油", "aliases": ["汽油", "燃油", "gasoline"]},
    {"code": "ICE_DIESEL", "name_cn": "柴油", "aliases": ["柴油", "diesel"]},
    {"code": "HEV", "name_cn": "油电混合（非插电）", "aliases": ["油电混合", "混动", "HEV"]},
]


def norm(value: str) -> str:
    text = str(value or "").casefold()
    text = re.sub(r"[\s_\-·/]+", "", text)
    text = re.sub(r"[（）()【】\[\]{}:：,，.。]+", "", text)
    return text


def slug(value: str) -> str:
    # ids must be ascii lowercase; CJK-only names collapse to a stable prefix
    # and uniqueness is guaranteed by the appended short hash.
    text = norm(value)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    if not text:
        text = "cn"
    return text[:48]


def short_hash(value: str) -> str:
    return hashlib.md5(value.encode("utf-8")).hexdigest()[:8]


def infer_energy(fuel_types: list[str]) -> str:
    joined = "|".join(fuel_types)
    if not fuel_types:
        return "UNKNOWN"
    has_ev = any(k in joined for k in ("纯电", "电动"))
    has_phev = any(k in joined for k in ("插电", "插混", "DM-i", "DM-p", "PHEV"))
    has_erev = "增程" in joined
    has_fcev = any(k in joined for k in ("燃料电池", "氢"))
    fuels = {f for f in fuel_types if f in ("汽油", "柴油", "油电混合", "混动", "HEV")}
    kinds = [k for k, flag in (("BEV", has_ev), ("PHEV", has_phev), ("EREV", has_erev), ("FCEV", has_fcev)) if flag]
    kinds += [f for f in ("汽油", "柴油", "油电混合", "混动") if f in fuels]
    unique = {{"汽油": "ICE_GAS", "柴油": "ICE_DIESEL", "油电混合": "HEV", "混动": "HEV"}.get(k, k) for k in kinds}
    unique.discard("UNKNOWN")
    if len(unique) == 1:
        return unique.pop()
    if not unique:
        return "UNKNOWN"
    return "UNKNOWN"


def load_crawl():
    brands = json.loads((CRAWL_DIR / "brands.json").read_text(encoding="utf-8"))
    series_by_brand: dict[str, list[dict]] = {}
    for fp in sorted((CRAWL_DIR / "series").glob("*.json")):
        payload = json.loads(fp.read_text(encoding="utf-8"))
        series_by_brand[payload["brand_id"]] = payload.get("series", [])
    info_by_key: dict[tuple[str, str], dict] = {}
    for fp in sorted((CRAWL_DIR / "info").glob("*.json")):
        payload = json.loads(fp.read_text(encoding="utf-8"))
        info_by_key[(str(payload["brand_id"]), str(payload["series_id"]))] = payload
    return brands, series_by_brand, info_by_key


def brand_extension(brand_row: dict) -> dict:
    ext: dict = {}
    if brand_row.get("initial"):
        ext["initial"] = brand_row["initial"]
    if brand_row.get("brand_en"):
        ext["name_en"] = brand_row["brand_en"]
    canon = {dim.casefold(): dim for dim in VALID_DRILL_DIMENSIONS}
    drill = []
    for f in (brand_row.get("filter_1"), brand_row.get("filter_2"), brand_row.get("filter_3")):
        if f:
            drill.append(canon.get(str(f).strip().casefold(), str(f).strip()))
    if drill:
        ext["drill_config"] = drill
    return ext


def build_series_node(brand_id_slug: str, series_row: dict, info: dict | None, used_ids: set[str]) -> dict:
    series_name = str(series_row.get("series") or "").strip()
    variants = None
    models: list[dict] = []
    if info and not info.get("error"):
        variants = {
            key: info.get(key, [])
            for key in ("years", "engines", "chassis_codes", "fuel_types", "factories", "model_names", "driving_modes")
        }
        variants["variant_count"] = int(info.get("variant_count") or 0)
        energy = infer_energy(info.get("fuel_types", []))
        names = sorted({n for n in info.get("model_names", []) if n.strip()})
        seen_model_names: set[str] = set()
        for name in names:
            name_key = norm(name)
            if name_key in seen_model_names:
                continue
            seen_model_names.add(name_key)
            model_id = f"model.{slug(series_name)}.{slug(name)}.{short_hash(brand_id_slug + series_name + name)}"
            if model_id in used_ids:
                continue
            used_ids.add(model_id)
            models.append(
                {
                    "model_id": model_id,
                    "name_cn": name,
                    "aliases": [],
                    "energy_type": energy,
                    "vehicle_class": "unknown",
                    "provenance": [dict(SOURCE_PROVENANCE)],
                }
            )
    if not models:
        energy = infer_energy((variants or {}).get("fuel_types", [])) if variants else "UNKNOWN"
        model_id = f"model.{slug(series_name)}.{short_hash(brand_id_slug + series_name)}"
        if model_id not in used_ids:
            used_ids.add(model_id)
            models.append(
                {
                    "model_id": model_id,
                    "name_cn": series_name,
                    "aliases": [],
                    "energy_type": energy,
                    "vehicle_class": "unknown",
                    "provenance": [dict(SOURCE_PROVENANCE)],
                }
            )
    series_id = f"series.{slug(series_name)}.{short_hash(brand_id_slug + series_name)}"
    while series_id in used_ids:
        series_id += "x"
    used_ids.add(series_id)
    node = {
        "series_id": series_id,
        "name_cn": series_name,
        "aliases": [],
        "models": models,
        "provenance": [dict(SOURCE_PROVENANCE)],
    }
    if variants:
        node["variants"] = variants
    return node


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    seed = json.loads(NEV_SEED.read_text(encoding="utf-8"))
    brands_rows, series_by_brand, info_by_key = load_crawl()

    catalog = {
        "version": "0.2.0",
        "market": "CN",
        "scope": "all_fuel_types",
        "language": "zh-CN",
        "display_name_cn": "中国境内全品牌车型目录种子库",
        "excluded_scopes": [],
        "source_policy": {
            "status": "reference_seed",
            "description": "Full-market catalog: NEV seed (user-provided references) merged with a 2026-10-07 read-only survey skeleton of a mechanic reference app. Vehicle identity facts only.",
        },
        "energy_types": seed.get("energy_types", []) + EXTRA_ENERGY_TYPES,
        "vehicle_classes": seed.get("vehicle_classes", [])
        + [{"code": "unknown", "name_cn": "待确认"}],
        "groups": [],
    }

    # Index seed brands by normalized name for merging.
    seed_brand_nodes: dict[str, tuple[dict, dict]] = {}
    used_ids: set[str] = set()
    for group in seed["groups"]:
        catalog["groups"].append(group)
        _ = group["group_id"]
        used_ids.add(group["group_id"])
        for brand in group["brands"]:
            used_ids.add(brand["brand_id"])
            for series in brand["series"]:
                used_ids.add(series["series_id"])
                for model in series["models"]:
                    used_ids.add(model["model_id"])
            seed_brand_nodes[norm(brand["name_cn"])] = (group, brand)

    # Track brand alias ownership to drop cross-brand conflicts before validate.
    brand_alias_owner: dict[str, str] = {}
    for group in catalog["groups"]:
        for brand in group["brands"]:
            for alias in brand.get("aliases", []) + [brand["name_cn"]]:
                key = norm(alias)
                if key:
                    brand_alias_owner[key] = brand["brand_id"]

    new_groups_by_name: dict[str, dict] = {}

    def ensure_group(name: str, ownership: str) -> dict:
        if name in new_groups_by_name:
            return new_groups_by_name[name]
        group = {
            "group_id": f"group.{slug(name)}.{short_hash('group:' + name)}",
            "name_cn": name,
            "ownership": ownership,
            "aliases": [],
            "brands": [],
            "provenance": [dict(SOURCE_PROVENANCE)],
        }
        while group["group_id"] in used_ids:
            group["group_id"] += "x"
        used_ids.add(group["group_id"])
        catalog["groups"].append(group)
        new_groups_by_name[name] = group
        return group

    merged_brands = added_brands = merged_series = added_series = 0

    for row in brands_rows:
        brand_name = str(row.get("brand") or "").strip()
        if not brand_name:
            continue
        target_name = BRAND_EQUIVALENCE.get(brand_name, brand_name)
        crawl_series = series_by_brand.get(str(row["brand_id"]), [])
        ext = brand_extension(row)

        hit = seed_brand_nodes.get(norm(target_name))
        if hit is None:
            # also try matching an existing seed group brand by alias-free name
            hit = seed_brand_nodes.get(norm(brand_name))

        if hit is not None:
            _, brand_node = hit
            merged_brands += 1
            for key, value in ext.items():
                brand_node.setdefault(key, value)
            existing = {norm(s["name_cn"]) for s in brand_node["series"]}
            for series_row in crawl_series:
                series_name = str(series_row.get("series") or "").strip()
                if not series_name:
                    continue
                if norm(series_name) in existing:
                    # enrich an existing seed series with surveyed variants
                    for s in brand_node["series"]:
                        if norm(s["name_cn"]) == norm(series_name) and "variants" not in s:
                            info = info_by_key.get((str(row["brand_id"]), str(series_row.get("series_id"))))
                            if info and not info.get("error"):
                                s["variants"] = {
                                    k: info.get(k, [])
                                    for k in ("years", "engines", "chassis_codes", "fuel_types", "factories", "model_names", "driving_modes")
                                }
                                s["variants"]["variant_count"] = int(info.get("variant_count") or 0)
                            break
                    continue
                info = info_by_key.get((str(row["brand_id"]), str(series_row.get("series_id"))))
                brand_node["series"].append(build_series_node(norm(brand_node["name_cn"]), series_row, info, used_ids))
                existing.add(norm(series_name))
                added_series += 1
            continue

        # new brand node
        added_brands += 1
        aliases = [brand_name]
        for extra in (row.get("brand_en"), row.get("brand_tc")):
            if extra and norm(extra) not in {norm(a) for a in aliases}:
                aliases.append(extra)

        if brand_name in BRAND_TO_EXISTING_GROUP:
            group_name = BRAND_TO_EXISTING_GROUP[brand_name]
            group = next(g for g in catalog["groups"] if g["name_cn"] == group_name)
            ownership = group.get("ownership")
        elif brand_name in FAMILY_GROUPS:
            group_name, ownership = FAMILY_GROUPS[brand_name]
            group = ensure_group(group_name, ownership)
        else:
            ownership = NEW_BRAND_OWNERSHIP.get(brand_name)
            if ownership is None:
                raise SystemExit(f"no ownership classification for brand: {brand_name}")
            group = ensure_group(brand_name if ownership != "commercial" else brand_name + "商用车", ownership)

        brand_id = f"brand.{slug(brand_name)}.{short_hash('brand:' + brand_name)}"
        while brand_id in used_ids:
            brand_id += "x"
        used_ids.add(brand_id)

        series_nodes = []
        seen_series_norms: set[str] = set()
        for series_row in crawl_series:
            series_name = str(series_row.get("series") or "").strip()
            if not series_name:
                continue
            series_norm = norm(series_name)
            if series_norm in seen_series_norms:
                continue
            seen_series_norms.add(series_norm)
            info = info_by_key.get((str(row["brand_id"]), str(series_row.get("series_id"))))
            series_nodes.append(build_series_node(slug(brand_name), series_row, info, used_ids))
            added_series += 1

        brand_node = {
            "brand_id": brand_id,
            "name_cn": brand_name,
            "aliases": [],
            "brand_type": ownership,
            "series": series_nodes,
            "provenance": [dict(SOURCE_PROVENANCE)],
        }
        brand_node.update(ext)
        group["brands"].append(brand_node)

        # register aliases, dropping any that already belong to another brand
        kept = []
        for alias in aliases:
            key = norm(alias)
            owner = brand_alias_owner.get(key)
            if owner and owner != brand_id:
                continue
            brand_alias_owner[key] = brand_id
            kept.append(alias)
        brand_node["aliases"] = [a for a in kept if a != brand_name]

    validate_catalog(catalog)

    counts = {
        "groups": len(catalog["groups"]),
        "brands": sum(len(g["brands"]) for g in catalog["groups"]),
        "series": sum(len(b["series"]) for g in catalog["groups"] for b in g["brands"]),
        "models": sum(len(s["models"]) for g in catalog["groups"] for b in g["brands"] for s in b["series"]),
        "merged_brands": merged_brands,
        "added_brands": added_brands,
        "added_series": added_series,
    }
    print(json.dumps(counts, ensure_ascii=False, indent=1))

    if not args.dry_run:
        OUTPUT.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"written: {OUTPUT} ({OUTPUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
