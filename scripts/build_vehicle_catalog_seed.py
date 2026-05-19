from __future__ import annotations

import argparse
from collections import OrderedDict
import hashlib
import json
import re
from pathlib import Path
from typing import Any


ENERGY_TYPES = [
    {"code": "BEV", "name_cn": "纯电动", "aliases": ["纯电", "纯电动", "EV", "BEV"]},
    {
        "code": "PHEV",
        "name_cn": "插电式混合动力",
        "aliases": ["插混", "插电混动", "插电式混合动力", "PHEV", "DM-i", "DM-p"],
    },
    {"code": "EREV", "name_cn": "增程式电动", "aliases": ["增程", "增程式", "EREV"]},
    {"code": "FCEV", "name_cn": "燃料电池", "aliases": ["燃料电池", "氢燃料", "FCEV"]},
    {"code": "UNKNOWN", "name_cn": "新能源类型待确认", "aliases": ["新能源", "NEV"]},
]

VEHICLE_CLASSES = [
    {"code": "passenger_car", "name_cn": "乘用车"},
    {"code": "suv", "name_cn": "SUV"},
    {"code": "mpv", "name_cn": "MPV"},
    {"code": "pickup", "name_cn": "皮卡"},
    {"code": "light_commercial_vehicle", "name_cn": "轻型商用车"},
    {"code": "truck", "name_cn": "中重型商用车"},
    {"code": "logistics_vehicle", "name_cn": "物流车"},
    {"code": "bus", "name_cn": "客车"},
    {"code": "special_vehicle", "name_cn": "专用车"},
]

PINYINISH = {
    "比亚迪": "byd",
    "腾势": "denza",
    "方程豹": "fangchengbao",
    "仰望": "yangwang",
    "吉利": "geely",
    "吉利远程": "geely_farizon",
    "极氪": "zeekr",
    "银河": "galaxy",
    "领克": "lynkco",
    "长安": "changan",
    "深蓝": "deepal",
    "阿维塔": "avatr",
    "广汽埃安": "gac_aion",
    "埃安": "aion",
    "昊铂": "hyptec",
    "上汽大通": "saic_maxus",
    "长安凯程": "changan_kaicene",
    "一汽解放": "faw_jiefang",
    "东风商用车": "dongfeng_commercial",
    "福田汽车": "foton",
    "宇通客车": "yutong_bus",
    "比亚迪客车": "byd_bus",
    "中通客车": "zhongtong_bus",
    "一汽-大众": "faw_vw",
    "一汽大众": "faw_vw",
    "上汽大众": "saic_vw",
    "华晨宝马": "bmw_brilliance",
    "北京奔驰": "beijing_benz",
    "一汽丰田": "faw_toyota",
    "广汽丰田": "gac_toyota",
    "东风日产": "dongfeng_nissan",
    "上汽通用别克": "saic_gm_buick",
    "上汽通用雪佛兰": "saic_gm_chevrolet",
    "长安福特": "changan_ford",
    "北京现代": "beijing_hyundai",
    "起亚": "kia",
    "特斯拉": "tesla",
    "保时捷": "porsche",
    "奥迪": "audi",
    "大众": "vw",
    "雷克萨斯": "lexus",
    "英菲尼迪": "infiniti",
    "福特": "ford",
    "通用": "gm",
    "沃尔沃": "volvo",
    "极星": "polestar",
    "奔驰": "mercedes_benz",
    "宝马": "bmw",
    "蔚来": "nio",
    "理想": "li_auto",
    "小鹏": "xpeng",
    "哪吒": "neta",
    "零跑": "leapmotor",
    "广汽本田": "gac_honda",
    "东风本田": "dongfeng_honda",
    "江铃福特": "jmc_ford",
    "长安马自达": "changan_mazda",
}

BRAND_TO_GROUP = {
    "比亚迪": "比亚迪集团",
    "腾势": "比亚迪集团",
    "方程豹": "比亚迪集团",
    "仰望": "比亚迪集团",
    "吉利": "吉利控股集团",
    "吉利远程": "吉利控股集团",
    "极氪": "吉利控股集团",
    "银河": "吉利控股集团",
    "领克": "吉利控股集团",
    "长安": "长安汽车集团",
    "深蓝": "长安汽车集团",
    "阿维塔": "长安汽车集团",
    "长安凯程": "长安汽车集团",
    "特斯拉": "特斯拉",
    "蔚来": "蔚来汽车",
    "理想": "理想汽车",
    "小鹏": "小鹏汽车",
    "哪吒": "合众新能源",
    "零跑": "零跑汽车",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a CN NEV vehicle catalog seed from reference files.")
    parser.add_argument("--excel", type=Path, help="Reference Excel workbook with 集团/品牌/车系/车型/动力形式 columns.")
    parser.add_argument("--pdf", type=Path, help="Reference PDF directory tree for commercial/JV/import NEVs.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    builder = CatalogBuilder()
    if args.excel:
        builder.add_excel(args.excel)
    if args.pdf:
        builder.add_pdf(args.pdf)

    catalog = builder.to_catalog()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class CatalogBuilder:
    def __init__(self) -> None:
        self.groups: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def add_excel(self, path: Path) -> None:
        try:
            import openpyxl
        except ModuleNotFoundError as exc:
            raise SystemExit("openpyxl is required for --excel import") from exc

        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            return
        headers = [str(value).strip() for value in rows[0]]
        index = {name: idx for idx, name in enumerate(headers)}
        required = ["集团", "品牌", "车系", "车型", "动力形式"]
        missing = [name for name in required if name not in index]
        if missing:
            raise SystemExit(f"Excel missing required columns: {missing}")

        for row_number, row in enumerate(rows[1:], start=2):
            if not row or not any(row):
                continue
            group = clean_cell(row[index["集团"]])
            brand = clean_cell(row[index["品牌"]])
            series = clean_cell(row[index["车系"]])
            model = clean_cell(row[index["车型"]])
            energy_text = clean_cell(row[index["动力形式"]])
            note = clean_cell(row[index.get("备注", -1)]) if "备注" in index else ""
            if not (group and brand and series and model):
                continue
            self.add_model(
                group_name=group,
                brand_name=brand,
                series_name=series,
                model_name=model,
                energy_type=infer_energy_type(energy_text + " " + model),
                vehicle_class=infer_vehicle_class(model, default="passenger_car"),
                brand_type="domestic_passenger",
                provenance={
                    "source_id": "cn_nev_models_2026_05_excel",
                    "source_type": "xlsx_reference",
                    "source_path": str(path),
                    "row": row_number,
                    "confidence": 0.82,
                    "note": note or "用户提供的2026年5月新车车型数据库",
                },
            )

    def add_pdf(self, path: Path) -> None:
        try:
            from pypdf import PdfReader
        except ModuleNotFoundError as exc:
            raise SystemExit("pypdf is required for --pdf import") from exc

        reader = PdfReader(path)
        section = ""
        category = ""
        brand = ""
        series = ""
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for raw_line in text.splitlines():
                line = clean_pdf_line(raw_line)
                if not line:
                    continue
                if re.match(r"^[一二三四五]、", line):
                    section = line
                    category = ""
                    brand = ""
                    series = ""
                    continue
                numbered = re.match(r"^\d+\.(.+)$", line)
                if numbered and not line.startswith("2024"):
                    category = numbered.group(1).strip()
                    brand = ""
                    series = ""
                    continue
                if line.startswith("品牌："):
                    brand = line.split("：", 1)[1].strip()
                    continue
                if line.startswith("车系："):
                    series = line.split("：", 1)[1].strip()
                    continue
                if line.startswith("具体车型：") and brand and series:
                    model = line.split("：", 1)[1].strip()
                    group_name = infer_group_from_pdf(section, category, brand)
                    self.add_model(
                        group_name=group_name,
                        brand_name=brand,
                        series_name=series,
                        model_name=model,
                        energy_type=infer_energy_type(model + " " + series + " " + category),
                        vehicle_class=infer_pdf_vehicle_class(section, category, model),
                        brand_type=infer_brand_type(section),
                        provenance={
                            "source_id": "cn_nev_commercial_jv_import_pdf",
                            "source_type": "pdf_reference",
                            "source_path": str(path),
                            "page": page_number,
                            "confidence": 0.62,
                            "note": "用户提供的商用车、合资、进口新能源目录树参考；需后续用官方来源复核",
                        },
                    )

    def add_model(
        self,
        *,
        group_name: str,
        brand_name: str,
        series_name: str,
        model_name: str,
        energy_type: str,
        vehicle_class: str,
        brand_type: str,
        provenance: dict[str, Any],
    ) -> None:
        group_id = stable_id("group", group_name)
        brand_id = stable_id("brand", brand_name)
        series_id = stable_id("series", brand_name, series_name)
        model_id = stable_id("model", brand_name, series_name, model_name)

        group = self.groups.setdefault(
            group_id,
            {
                "group_id": group_id,
                "name_cn": group_name,
                "ownership": brand_type,
                "aliases": aliases_for(group_name),
                "brands": OrderedDict(),
                "provenance": [provenance],
            },
        )
        brand = group["brands"].setdefault(
            brand_id,
            {
                "brand_id": brand_id,
                "name_cn": brand_name,
                "brand_type": brand_type,
                "aliases": aliases_for(brand_name),
                "series": OrderedDict(),
                "provenance": [provenance],
            },
        )
        series = brand["series"].setdefault(
            series_id,
            {
                "series_id": series_id,
                "name_cn": series_name,
                "aliases": aliases_for(series_name),
                "vehicle_class": vehicle_class,
                "models": OrderedDict(),
                "provenance": [provenance],
            },
        )
        model = series["models"].setdefault(
            model_id,
            {
                "model_id": model_id,
                "name_cn": model_name,
                "aliases": aliases_for(model_name),
                "energy_type": energy_type,
                "vehicle_class": vehicle_class,
                "provenance": [],
            },
        )
        if provenance not in model["provenance"]:
            model["provenance"].append(provenance)

    def to_catalog(self) -> dict[str, Any]:
        groups: list[dict[str, Any]] = []
        for group in self.groups.values():
            brands: list[dict[str, Any]] = []
            for brand in group.pop("brands").values():
                series_list: list[dict[str, Any]] = []
                for series in brand.pop("series").values():
                    series["models"] = list(series["models"].values())
                    series_list.append(series)
                brand["series"] = series_list
                brands.append(brand)
            group["brands"] = brands
            groups.append(group)
        return {
            "version": "0.1.0",
            "market": "CN",
            "scope": "new_energy_only",
            "language": "zh-CN",
            "display_name_cn": "中国境内新能源车型目录种子库",
            "excluded_scopes": ["ICE", "diesel", "gasoline", "non_plugin_hev"],
            "source_policy": {
                "status": "reference_seed",
                "description": "Seed catalog built from user-provided references. Nodes are stable and provenance-aware, but market completeness must be maintained through repeated imports and official-source review.",
            },
            "energy_types": ENERGY_TYPES,
            "vehicle_classes": VEHICLE_CLASSES,
            "groups": groups,
        }


def clean_cell(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def clean_pdf_line(value: str) -> str:
    text = re.sub(r"\s+", " ", value).strip()
    text = re.sub(r"(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])", "", text)
    text = re.sub(r"\s*：\s*", "：", text)
    text = re.sub(r"\s*/\s*", "/", text)
    return text


def aliases_for(name: str) -> list[str]:
    aliases = [name]
    compact = re.sub(r"[\s·/]+", "", name)
    if compact and compact != name:
        aliases.append(compact)
    asciiish = re.sub(r"[^A-Za-z0-9]+", "", name).casefold()
    if (
        asciiish
        and re.fullmatch(r"[A-Za-z0-9\s·/_.:#-]+", name)
        and asciiish not in {alias.casefold() for alias in aliases}
    ):
        aliases.append(asciiish)
    return list(dict.fromkeys(aliases))


def stable_id(prefix: str, *parts: str) -> str:
    text = ".".join(part for part in parts if part)
    mapped = PINYINISH.get(text)
    if not mapped and len(parts) == 1:
        mapped = PINYINISH.get(parts[0])
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    ascii_text = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").casefold()
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", text))
    if mapped:
        body = mapped
    elif ascii_text and not has_cjk:
        body = ascii_text[:48]
    elif ascii_text:
        body = f"{ascii_text[:32]}_{digest}"
    else:
        body = f"cn_{digest}"
    return f"{prefix}.{body}"


def infer_energy_type(text: str) -> str:
    value = text.casefold()
    if any(token in value for token in ("燃料电池", "氢", "fcev")):
        return "FCEV"
    if any(token in value for token in ("增程", "erev")):
        return "EREV"
    if any(token in value for token in ("插混", "phev", "dm-i", "dm-p", "双擎e+")):
        return "PHEV"
    if any(token in value for token in ("纯电", "bev", " ev", "ev", "electric", "e-tron", "id.")):
        return "BEV"
    return "UNKNOWN"


def infer_vehicle_class(model: str, *, default: str) -> str:
    value = model.casefold()
    if any(token in value for token in ("mpv", "mega", "gl8", "em90")):
        return "mpv"
    if any(token in value for token in ("皮卡", "pickup")):
        return "pickup"
    if any(token in value for token in ("客车", "bus", "e10", "e12")):
        return "bus"
    if any(token in value for token in ("卡", "truck", "重卡", "轻卡")):
        return "truck"
    return default


def infer_pdf_vehicle_class(section: str, category: str, model: str) -> str:
    text = section + category + model
    if "客车" in text:
        return "bus"
    if "中重型" in text or "重卡" in text:
        return "truck"
    if "商用" in text or "轻卡" in text:
        return "light_commercial_vehicle"
    return infer_vehicle_class(model, default="passenger_car")


def infer_brand_type(section: str) -> str:
    if "商用" in section:
        return "commercial"
    if "合资" in section:
        return "joint_venture"
    if "进口" in section:
        return "import"
    if "新势力" in section:
        return "new_force"
    return "unknown"


def infer_group_from_pdf(section: str, category: str, brand: str) -> str:
    if brand in BRAND_TO_GROUP:
        return BRAND_TO_GROUP[brand]
    if "商用" in section:
        return f"{brand}商用车"
    if "进口" in section:
        return f"{brand}进口"
    if "合资" in section:
        return brand
    return brand


if __name__ == "__main__":
    main()
