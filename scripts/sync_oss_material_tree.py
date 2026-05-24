from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
import time
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VEHICLE_CATALOG = ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"
REPAIR_CATALOG = ROOT / "config" / "catalog" / "repair_system_tree.cn.json"
OUT_DIR = ROOT / "data" / "registry"
UPLOAD_GENERAL_SYSTEM = {
    "system_id": "general_material",
    "name_cn": "通用资料/整车资料",
    "slug": "general_material",
}
UPLOAD_OTHER_SYSTEM = {
    "system_id": "other_system",
    "name_cn": "其他/未定系统",
    "slug": "other_system",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync the standard OSS material directory tree.")
    parser.add_argument("--bucket", default="repair-knowledge-dev")
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--aliyun", default="aliyun")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="Upload at most N directory markers for smoke tests.")
    args = parser.parse_args()

    tree = build_tree()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT_DIR / "oss_material_tree_manifest.json"
    manifest_path.write_text(json.dumps(tree["manifest"], ensure_ascii=False, indent=2), encoding="utf-8")
    prefix_path = OUT_DIR / "oss_material_tree_prefixes.txt"
    prefix_path.write_text("\n".join(tree["prefixes"]) + "\n", encoding="utf-8")

    print(json.dumps(tree["manifest"], ensure_ascii=False, indent=2))
    if args.dry_run:
        print(f"Dry run. Wrote {prefix_path}")
        return 0

    uploaded = sync_prefixes(
        prefixes=tree["prefixes"],
        bucket=args.bucket,
        region=args.region,
        aliyun=args.aliyun,
        limit=args.limit,
    )
    upload_file(args.aliyun, args.region, manifest_path, f"oss://{args.bucket}/registry/oss_material_tree_manifest.json")
    upload_file(args.aliyun, args.region, prefix_path, f"oss://{args.bucket}/registry/oss_material_tree_prefixes.txt")
    print(f"Uploaded {uploaded} OSS directory markers.")
    print(f"Uploaded manifest to oss://{args.bucket}/registry/oss_material_tree_manifest.json")
    return 0


def build_tree() -> dict[str, object]:
    vehicle_catalog = json.loads(VEHICLE_CATALOG.read_text(encoding="utf-8"))
    repair_catalog = json.loads(REPAIR_CATALOG.read_text(encoding="utf-8"))
    catalog_systems = [
        {
            "system_id": system["system_id"],
            "name_cn": system.get("name_cn", system["system_id"]),
            "slug": slug(system["system_id"]),
        }
        for group in repair_catalog.get("system_groups", [])
        for system in group.get("systems", [])
        if system.get("system_id")
    ]
    systems = ordered_systems(catalog_systems)
    doc_types = ordered_doc_types([
        {
            "code": item["code"],
            "name_cn": item.get("name_cn", item["code"]),
            "slug": slug(item["code"]),
        }
        for item in repair_catalog.get("material_unit_types", [])
        if item.get("code")
    ])

    prefixes: list[str] = []
    brand_count = 0
    series_count = 0
    for group in vehicle_catalog.get("groups", []):
        for brand in group.get("brands", []):
            brand_slug = catalog_slug(brand.get("brand_id"), brand.get("name_cn"))
            if not brand_slug:
                continue
            brand_count += 1
            prefixes.append(f"raw/brand/{brand_slug}/")
            prefixes.append(f"raw/brand/{brand_slug}/series/")
            for series in brand.get("series", []):
                series_slug = catalog_slug(series.get("series_id"), series.get("name_cn"))
                if not series_slug:
                    continue
                series_count += 1
                prefixes.append(f"raw/brand/{brand_slug}/series/{series_slug}/")
                prefixes.append(f"raw/brand/{brand_slug}/series/{series_slug}/system/")
                for system in systems:
                    system_prefix = f"raw/brand/{brand_slug}/series/{series_slug}/system/{system['slug']}/"
                    prefixes.append(system_prefix)
                    prefixes.append(f"{system_prefix}doc_type/")
                    for doc_type in doc_types:
                        prefixes.append(f"{system_prefix}doc_type/{doc_type['slug']}/")

    unique_prefixes = sorted(dict.fromkeys(prefixes))
    manifest = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "layout_version": "oss_material_tree_v1",
        "root": "raw/",
        "standard_pattern": "raw/brand/<brand>/series/<series>/system/<system>/doc_type/<doc_type>/",
        "vehicle_catalog": str(VEHICLE_CATALOG.relative_to(ROOT)),
        "repair_catalog": str(REPAIR_CATALOG.relative_to(ROOT)),
        "counts": {
            "brands": brand_count,
            "series": series_count,
            "systems": len(systems),
            "doc_types": len(doc_types),
            "prefixes": len(unique_prefixes),
        },
        "systems": systems,
        "doc_types": doc_types,
    }
    return {"manifest": manifest, "prefixes": unique_prefixes}


def catalog_slug(identifier: object, label: object) -> str:
    text = str(label or identifier or "").strip()
    if "." in text:
        text = text.rsplit(".", 1)[-1]
    return slug(text)


def ordered_systems(systems: list[dict[str, str]]) -> list[dict[str, str]]:
    reserved = {UPLOAD_GENERAL_SYSTEM["system_id"], UPLOAD_OTHER_SYSTEM["system_id"]}
    catalog_systems = [
        item
        for item in systems
        if item["system_id"] not in reserved
    ]
    return [
        dict(UPLOAD_GENERAL_SYSTEM),
        *sorted(catalog_systems, key=lambda item: item["name_cn"]),
        dict(UPLOAD_OTHER_SYSTEM),
    ]


def ordered_doc_types(doc_types: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(
        doc_types,
        key=lambda item: (
            0 if item["code"] == "repair_manual" else 2 if item["code"] == "other_material" else 1,
            item["name_cn"],
        ),
    )


def slug(value: object) -> str:
    text = str(value or "").strip().lower()
    aliases = {
        "比亚迪": "byd",
        "腾势": "denza",
        "仰望": "yangwang",
        "方程豹": "fangchengbao",
        "蔚来": "nio",
        "小鹏": "xpeng",
        "理想": "li_auto",
        "问界": "aito",
        "极氪": "zeekr",
        "特斯拉": "tesla",
        "奥迪": "audi",
        "宝马": "bmw",
        "奔驰": "benz",
        "秦": "qin",
        "汉": "han",
        "唐": "tang",
        "宋": "song",
        "元": "yuan",
        "海豚": "dolphin",
        "海鸥": "seagull",
        "海豹": "seal",
        "海狮": "sea_lion",
        "电子驻车": "epb",
        "电子驻车系统": "epb",
        "epb电子驻车": "epb",
        "维修手册": "repair_manual",
    }
    text = aliases.get(text, text)
    return re.sub(r"[^a-z0-9_\-\u4e00-\u9fff]+", "-", text).strip("-")


def sync_prefixes(*, prefixes: list[str], bucket: str, region: str, aliyun: str, limit: int) -> int:
    selected = prefixes[:limit] if limit > 0 else prefixes
    with tempfile.TemporaryDirectory() as temp_dir:
        tree_root = Path(temp_dir) / "oss-material-tree"
        marker_count = materialize_tree_markers(selected, tree_root)
        destination = f"oss://{bucket}/"
        command = [
            aliyun,
            "oss",
            "sync",
            str(tree_root),
            destination,
            "--region",
            region,
            "--force",
            "--jobs",
            "16",
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError(f"OSS tree sync failed: {detail}")
    return marker_count


def materialize_tree_markers(prefixes: list[str], tree_root: Path) -> int:
    if tree_root.exists():
        shutil.rmtree(tree_root)
    marker_count = 0
    for prefix in prefixes:
        directory = tree_root / prefix.strip("/")
        directory.mkdir(parents=True, exist_ok=True)
        marker = directory / ".keep"
        if not marker.exists():
            marker.write_text("directory marker for Repair Knowledge Assistant\n", encoding="utf-8")
            marker_count += 1
    return marker_count


def upload_file(aliyun: str, region: str, source: Path, destination: str) -> None:
    command = [aliyun, "oss", "cp", str(source), destination, "--region", region, "--force"]
    completed = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(f"OSS upload failed for {destination}: {detail}")


if __name__ == "__main__":
    raise SystemExit(main())
