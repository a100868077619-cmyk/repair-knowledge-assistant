from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages" / "schema"))
sys.path.insert(0, str(ROOT / "packages" / "document-parser"))
sys.path.insert(0, str(ROOT / "packages" / "chunker"))
sys.path.insert(0, str(ROOT / "packages" / "catalog"))

from chunker import chunk_document
from catalog import build_material_mappings, load_catalog, load_repair_catalog
from document_parser import parse_document


VEHICLE_CATALOG_PATH = ROOT / "config" / "catalog" / "vehicle_catalog.cn.nev.seed.json"
REPAIR_CATALOG_PATH = ROOT / "config" / "catalog" / "repair_system_tree.cn.json"


def _load_vehicle_taxonomy() -> dict:
    path = ROOT / "config" / "taxonomy" / "nev.cn.json"
    if not path.exists():
        return {"brands": [], "energy_types": [], "scope": "new_energy_only"}
    return json.loads(path.read_text(encoding="utf-8"))


def _alias_hit(alias: str, *texts: str) -> bool:
    alias = alias.lower().strip()
    if not alias:
        return False
    if alias.isascii() and re.fullmatch(r"[a-z0-9][a-z0-9-]*", alias):
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])")
        return any(pattern.search(text) for text in texts)
    return any(alias in text for text in texts)


def _set_brand_metadata(
    metadata: dict[str, str],
    brand: dict,
    brand_id: str,
    brand_name_cn: str,
    brand_name_en: str,
) -> None:
    metadata["brand_id"] = brand_id
    metadata["brand"] = brand_name_cn or brand_name_en
    metadata["brand_name_cn"] = brand_name_cn
    metadata["brand_name_en"] = brand_name_en
    metadata["oem_group_id"] = str(brand.get("oem_group_id", ""))
    metadata["oem_group_name_cn"] = str(brand.get("oem_group_name_cn", ""))


def _taxonomy_metadata(object_key: str, text_body: str) -> dict[str, str]:
    taxonomy = _load_vehicle_taxonomy()
    lowered = object_key.lower()
    parts = [part.lower() for part in object_key.split("/")]
    metadata: dict[str, str] = {}

    energy_type_names = {
        str(energy_type.get("code", "")): str(energy_type.get("name_cn", ""))
        for energy_type in taxonomy.get("energy_types", [])
    }
    for energy_type in taxonomy.get("energy_types", []):
        if any(_alias_hit(str(alias), lowered, text_body) for alias in energy_type.get("aliases", [])):
            metadata.setdefault("energy_type", str(energy_type.get("code", "")))
            metadata.setdefault("energy_type_name_cn", str(energy_type.get("name_cn", "")))
            break

    path_brand_ids: list[str] = []
    for brand in taxonomy.get("brands", []):
        brand_id = str(brand.get("brand_id", ""))
        brand_name_cn = str(brand.get("brand_name_cn", ""))
        brand_name_en = str(brand.get("brand_name_en", ""))
        aliases = [str(alias) for alias in brand.get("aliases", [])]
        if any(alias.lower() in parts for alias in aliases + [brand_id]):
            path_brand_ids.append(brand_id)
        brand_text_hit = any(_alias_hit(alias, text_body) for alias in aliases)
        brand_filename_hit = any(_alias_hit(alias, lowered) for alias in aliases)
        if brand_text_hit or (brand_filename_hit and lowered.startswith("raw/inbox/")):
            _set_brand_metadata(metadata, brand, brand_id, brand_name_cn, brand_name_en)

        for sub_brand in brand.get("sub_brands", []):
            if any(_alias_hit(str(alias), text_body) for alias in sub_brand.get("aliases", [])):
                metadata["brand_id"] = str(sub_brand.get("brand_id", brand_id))
                metadata["brand"] = str(sub_brand.get("brand_name_cn", brand_name_cn))
                metadata["brand_name_cn"] = str(sub_brand.get("brand_name_cn", brand_name_cn))
                metadata["parent_brand_id"] = brand_id
                metadata["oem_group_id"] = str(brand.get("oem_group_id", ""))
                metadata["oem_group_name_cn"] = str(brand.get("oem_group_name_cn", ""))

        for series in brand.get("series", []):
            if any(_alias_hit(str(alias), lowered, text_body) for alias in series.get("aliases", [])):
                if "brand_id" not in metadata:
                    _set_brand_metadata(metadata, brand, brand_id, brand_name_cn, brand_name_en)
                metadata.setdefault("series_id", str(series.get("series_id", "")))
                metadata.setdefault("series_name_cn", str(series.get("series_name_cn", "")))
                metadata.setdefault("vehicle_class", str(series.get("vehicle_class", "")))

        for powertrain in brand.get("powertrains", []):
            if any(_alias_hit(str(alias), lowered, text_body) for alias in powertrain.get("aliases", [])):
                if metadata.get("brand_id") != brand_id:
                    continue
                # Brand-specific powertrain aliases are more precise than generic energy words.
                metadata["powertrain_family"] = str(powertrain.get("powertrain_id", ""))
                metadata["powertrain_name_cn"] = str(powertrain.get("powertrain_name_cn", ""))
                metadata["energy_type"] = str(powertrain.get("energy_type", ""))
                metadata["energy_type_name_cn"] = energy_type_names.get(metadata["energy_type"], "")

    if path_brand_ids and metadata.get("brand_id") and metadata["brand_id"] not in path_brand_ids:
        metadata["classification_status"] = "metadata_conflict"
        metadata["classification_note"] = f"path_brand_id={path_brand_ids[0]}; inferred_brand_id={metadata['brand_id']}"
    elif metadata.get("energy_type") or metadata.get("series_id") or metadata.get("powertrain_family"):
        metadata["classification_status"] = "classified"
    else:
        metadata["classification_status"] = "out_of_scope"
        metadata["classification_note"] = "No CN new-energy taxonomy match."

    metadata.setdefault("market", str(taxonomy.get("market", "CN")))
    metadata.setdefault("taxonomy_scope", str(taxonomy.get("scope", "new_energy_only")))
    metadata.setdefault("taxonomy_version", str(taxonomy.get("version", "0.2.0")))
    return metadata


def _normalize_vehicle_token(value: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(value or "").strip().lower())


def _path_series_hit(series: dict, path_series: str) -> bool:
    target = _normalize_vehicle_token(path_series)
    if not target:
        return False
    candidates = [
        str(series.get("series_id", "")),
        str(series.get("series_name_cn", "")),
        *[str(alias) for alias in series.get("aliases", [])],
    ]
    for candidate in candidates:
        normalized = _normalize_vehicle_token(candidate)
        if not normalized:
            continue
        if normalized == target:
            return True
        if len(target) <= 3 and normalized.endswith(target):
            return True
    return False


def _backfill_taxonomy_from_raw_path(object_key: str, metadata: dict[str, str]) -> dict[str, str]:
    parts = [part for part in object_key.split("/") if part]
    if len(parts) < 5 or parts[0] != "raw" or parts[1] != "brand":
        return metadata

    path_brand = parts[2]
    path_series = parts[4] if len(parts) >= 5 and parts[3] == "series" else ""
    taxonomy = _load_vehicle_taxonomy()
    enriched = dict(metadata)
    for brand in taxonomy.get("brands", []):
        brand_id = str(brand.get("brand_id", ""))
        brand_name_cn = str(brand.get("brand_name_cn", ""))
        brand_name_en = str(brand.get("brand_name_en", ""))
        aliases = [str(alias) for alias in brand.get("aliases", [])]
        if not any(_normalize_vehicle_token(alias) == _normalize_vehicle_token(path_brand) for alias in aliases + [brand_id]):
            continue
        _set_brand_metadata(enriched, brand, brand_id, brand_name_cn, brand_name_en)
        for series in brand.get("series", []):
            if not _path_series_hit(series, path_series):
                continue
            enriched["series_id"] = str(series.get("series_id", ""))
            enriched["series_name_cn"] = str(series.get("series_name_cn", ""))
            enriched["vehicle_class"] = str(series.get("vehicle_class", ""))
            break
        for powertrain in brand.get("powertrains", []):
            if str(powertrain.get("energy_type", "")):
                enriched.setdefault("powertrain_family", str(powertrain.get("powertrain_id", "")))
                enriched.setdefault("powertrain_name_cn", str(powertrain.get("powertrain_name_cn", "")))
                enriched.setdefault("energy_type", str(powertrain.get("energy_type", "")))
                break
        break

    if (
        enriched.get("classification_status") == "out_of_scope"
        and (enriched.get("energy_type") or enriched.get("series_id") or enriched.get("powertrain_family"))
    ):
        enriched["classification_status"] = "classified"
        enriched.pop("classification_note", None)
    return enriched


def _aliyun_cli_default() -> Path:
    configured = Path.home() / ".local" / "bin" / "aliyun"
    if configured.exists():
        return configured
    return Path("aliyun")


def run(command: list[str]) -> str:
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise SystemExit(
            f"Command failed: {' '.join(command)}\n"
            f"STDOUT:\n{completed.stdout}\n"
            f"STDERR:\n{completed.stderr}"
        )
    return completed.stdout


def oss_cp(aliyun: Path, region: str, source: str | Path, destination: str | Path) -> None:
    run(
        [
            str(aliyun),
            "oss",
            "cp",
            str(source),
            str(destination),
            "--region",
            region,
            "--force",
        ]
    )


def parse_report_task(
    aliyun: Path,
    region: str,
    report_uri: str,
    work_dir: Path,
) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    report_path = work_dir / "task-report.json"
    oss_cp(aliyun, region, report_uri, report_path)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    task = report["task"]
    bucket = task["bucket"]
    object_key = task["object_key"]
    source_uri = f"oss://{bucket}/{object_key}"
    source_path = work_dir / Path(object_key).name
    oss_cp(aliyun, region, source_uri, source_path)

    document = parse_document(source_path, source_uri=source_uri)
    document = _with_metadata(document, _infer_metadata(object_key, document))
    chunks = chunk_document(document)
    material_mappings = _build_material_mappings(chunks, bucket=bucket)

    normalized_path = work_dir / f"{document.document_id}.normalized.json"
    chunks_path = work_dir / f"{document.document_id}.chunks.jsonl"
    material_mappings_path = work_dir / f"{document.document_id}.material-mappings.jsonl"
    normalized_path.write_text(
        json.dumps(document.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    chunks_path.write_text(
        "".join(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n" for chunk in chunks),
        encoding="utf-8",
    )
    material_mappings_path.write_text(
        "".join(json.dumps(mapping, ensure_ascii=False) + "\n" for mapping in material_mappings),
        encoding="utf-8",
    )

    normalized_uri = f"oss://{bucket}/normalized/{document.document_id}.json"
    chunks_uri = f"oss://{bucket}/chunks/{document.document_id}.jsonl"
    material_mappings_uri = f"oss://{bucket}/material-mappings/{document.document_id}.jsonl"
    oss_cp(aliyun, region, normalized_path, normalized_uri)
    oss_cp(aliyun, region, chunks_path, chunks_uri)
    oss_cp(aliyun, region, material_mappings_path, material_mappings_uri)

    status = {
        "task_id": task["task_id"],
        "source_uri": source_uri,
        "normalized_uri": normalized_uri,
        "chunks_uri": chunks_uri,
        "material_mappings_uri": material_mappings_uri,
        "page_count": len(document.pages),
        "chunk_count": len(chunks),
        "material_mapping_count": len(material_mappings),
        "status": "PARSED",
    }
    status_path = work_dir / f"{task['task_id']}.parse-status.json"
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    status_uri = f"oss://{bucket}/reports/parse-status/{task['task_id']}.json"
    oss_cp(aliyun, region, status_path, status_uri)
    return status


def _build_material_mappings(chunks: list, *, bucket: str) -> list[dict]:
    vehicle_catalog = load_catalog(VEHICLE_CATALOG_PATH).data
    repair_catalog = load_repair_catalog(REPAIR_CATALOG_PATH).data
    return build_material_mappings(
        chunks,
        vehicle_catalog=vehicle_catalog,
        repair_catalog=repair_catalog,
        page_image_base_uri=f"oss://{bucket}/page-images",
        provenance={
            "source_type": "parser_chunker",
            "parser": "cloud_parse_worker",
            "review_status": "auto",
        },
    )


def _infer_metadata(object_key: str, document) -> dict[str, str]:
    lowered = object_key.lower()
    parts = [part.lower() for part in object_key.split("/")]
    raw_text = "\n".join(page.text for page in document.pages)
    text_body = raw_text.lower()
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    title = lines[0].lower() if lines else ""
    lead_text = "\n".join(lines[:8]).lower()
    metadata: dict[str, str] = {}

    metadata.update(_taxonomy_metadata(object_key, text_body))
    metadata.update(_metadata_from_raw_path(object_key))
    metadata = _backfill_taxonomy_from_raw_path(object_key, metadata)

    for part in parts:
        if part.isdigit() and len(part) == 4:
            metadata["year"] = part
            break
    if "year" not in metadata:
        year_match = re.search(r"\b(19\d{2}|20\d{2}|21\d{2})\b", text_body)
        if year_match:
            metadata["year"] = year_match.group(1)

    if "model" not in metadata:
        for model in ("x5", "x3", "x1", "3 series", "5 series", "touareg", "tiguan", "汉ev", "汉 ev", "秦plus", "秦 plus"):
            if model in lowered or model in text_body:
                metadata["model"] = model.upper().replace(" ", "") if model.isascii() else model.replace(" ", "")
                break

    dtc_match = re.search(r"\b([PBCU]\d{4})\b", text_body.upper())
    if dtc_match:
        metadata["dtc"] = dtc_match.group(1)

    system_rules = {
        "cooling": ("coolant", "water pump", "thermostat", "radiator", "cooling"),
        "electrical": ("wiring", "can bus", "circuit", "voltage", "relay", "electrical", "电路", "原理图"),
        "fuel": ("fuel", "injector", "rail pressure", "mixture", "燃油"),
        "intake": ("intake", "maf", "boost leak", "进气", "air flow"),
        "engine": ("oil", "engine", "misfire", "timing", "crankcase", "点火", "lubrication"),
    }
    system_scores: dict[str, int] = {}
    for system_name, keywords in system_rules.items():
        score = 0
        for keyword in keywords:
            if keyword in lowered:
                score += 3
            if keyword in title:
                score += 4
            if keyword in lead_text:
                score += 2
            score += text_body.count(keyword)
        if score:
            system_scores[system_name] = score
    if system_scores:
        metadata["system"] = max(sorted(system_scores.items()), key=lambda item: item[1])[0]

    fault_code_mentions = (
        len(re.findall(r"\bfault code\b", text_body))
        + len(re.findall(r"\bdtc\b", text_body))
        + text_body.count("故障码")
        + len(re.findall(r"\b[PBCU]\d{4}\b", text_body.upper()))
    )
    maintenance_hints = (
        _contains_any(title, ("maintenance schedule", "service interval", "保养计划", "保养周期"))
        or _contains_any(lead_text, ("maintenance", "schedule", "interval", "保养", "周期"))
        or _contains_any(text_body, ("maintenance schedule", "service interval", "whichever comes first", "保养计划", "保养周期"))
    )
    procedure_hints = (
        "service" in title
        or "procedure" in lead_text
        or "oil service" in text_body
        or "replacement procedure" in text_body
    )
    wiring_hints = (
        _contains_any(lowered, ("wiring", "diagram"))
        or _contains_any(text_body, ("电路", "原理图", "接线图"))
    )
    explicit_fault_doc = (
        _contains_any(lowered, ("fault-code", "fault_code", "dtc"))
        or title.startswith("fault code")
        or title.startswith("故障码")
    )

    if wiring_hints:
        metadata["doc_type"] = "wiring_diagram"
    elif maintenance_hints and not explicit_fault_doc:
        metadata["doc_type"] = "maintenance_schedule"
    elif explicit_fault_doc or (fault_code_mentions >= 2 and not procedure_hints):
        metadata["doc_type"] = "fault_code"
    else:
        metadata.setdefault("doc_type", "repair_manual")

    return metadata


def _metadata_from_raw_path(object_key: str) -> dict[str, str]:
    parts = [part for part in object_key.split("/") if part]
    if len(parts) < 5 or parts[0] != "raw" or parts[1] == "inbox":
        return {}
    if len(parts) >= 9 and parts[1] == "brand" and parts[3] == "series" and parts[5] == "system":
        metadata = {
            "brand": parts[2],
            "model": parts[4],
            "system": parts[6],
        }
        if len(parts) >= 10 and parts[7] == "doc_type":
            metadata["doc_type"] = parts[8]
        return metadata
    metadata: dict[str, str] = {}
    field_names = ("brand", "model", "system", "doc_type")
    for field_name, value in zip(field_names, parts[1:5]):
        if value:
            metadata[field_name] = value
    return metadata


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _with_metadata(document, metadata: dict[str, str]):
    from repair_schema import NormalizedDocument

    merged = dict(document.metadata)
    merged.update(metadata)
    return NormalizedDocument(
        document_id=document.document_id,
        source_uri=document.source_uri,
        source_file=document.source_file,
        content_type=document.content_type,
        parser_version=document.parser_version,
        pages=document.pages,
        metadata=merged,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse one OSS ingest task report.")
    parser.add_argument("report_uri")
    parser.add_argument("--aliyun", type=Path, default=_aliyun_cli_default())
    parser.add_argument("--region", default="cn-beijing")
    parser.add_argument("--work-dir", type=Path, default=ROOT / "data" / "cloud-parse-worker")
    args = parser.parse_args()

    status = parse_report_task(
        aliyun=args.aliyun,
        region=args.region,
        report_uri=args.report_uri,
        work_dir=args.work_dir,
    )
    print(json.dumps(status, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
