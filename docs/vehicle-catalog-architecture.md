# 新能源车型目录工程说明

本目录工程把“车型身份”和“维修资料意图”拆成两棵树，避免把车型词、系统词、部件词全部堆进同一个检索关键词列表。

## 目录分层

车型目录树负责识别车辆身份：

- 集团/OEM
- 品牌/子品牌
- 车系
- 车型
- 能源类型
- 车辆类别
- 别名
- 来源与置信度

维修系统树负责识别修理工真正要查的资料：

- 系统大类
- 系统
- 子系统
- 部件
- 资料单元类型

资料切分结果后续应映射到：

```text
车型节点 + 维修系统节点 + 资料单元类型 + 页码范围 + 来源文件 + 置信度
```

这样查询 `2018年比亚迪秦防盗系统ECU端子图` 时，可以先稳定识别 `比亚迪/秦`，再识别 `防盗系统/ECU端子图`，最后召回完整页组。

## 文件说明

- `config/catalog/vehicle_catalog.schema.json`：车型目录数据契约。
- `config/catalog/vehicle_catalog.cn.nev.seed.json`：中国境内新能源车型种子库。
- `config/catalog/repair_system_tree.cn.json`：维修系统与资料类型目录。
- `config/catalog/material_mapping.schema.json`：完整资料单元映射契约。
- `config/catalog/material_mapping.example.json`：跨页 ECU 端子图资料单元示例。
- `config/catalog/query_intent.schema.json`：统一查询意图契约。
- `config/catalog/query_intent.example.json`：查询意图解析示例。
- `scripts/build_vehicle_catalog_seed.py`：从参考 Excel/PDF 生成车型种子库。
- `packages/catalog/catalog/vehicle_catalog.py`：目录校验与车型意图匹配工具。
- `packages/catalog/catalog/repair_catalog.py`：维修系统和资料类型意图匹配工具。
- `packages/catalog/catalog/material_mapping.py`：资料单元映射校验工具。
- `packages/catalog/catalog/material_mapping_builder.py`：从 parser/chunker 输出生成资料单元映射的保守生成器。
- `packages/catalog/catalog/query_intent.py`：组合车型意图、维修意图和剩余查询词的统一解析层。

## 来源策略

当前 seed 是 reference seed，不声明为官方全集。原因是新能源车型迭代快，且参考 PDF 自身注明基于 2024 市场数据并由 AI 生成。

工程上必须保留 provenance：

- `source_id`
- `source_type`
- `source_path`
- `row` 或 `page`
- `confidence`
- `note`

后续补官方资料时，只需要重复导入并提升来源置信度，不需要重构目录模型。

## 与检索链路的关系

第一阶段只建立稳定目录底座，不直接改动线上检索行为。

后续接入建议：

1. 查询解析先调用车型目录，得到 brand/series/model 候选。
2. 查询解析再调用维修系统树，得到 system/subsystem/material_unit_type 候选。
3. 检索先按车型候选缩小范围，资料 metadata 不完整时退回别名匹配。
4. 排序阶段优先完整页组和明确资料单元，不再只看单页文本命中。
5. 前端展示时输出完整资料单元的文本和原 PDF 页图。

## 查询意图契约

网页端或 API 收到原始问题后，不应该直接把整句丢给检索器硬猜。查询应先被解析成：

- `vehicle_intent`：品牌、车系、车型候选。
- `repair_intent`：维修系统、子系统、部件和资料类型候选。
- `residual_query`：未被目录树消费的剩余词，例如年份、配置、特殊现象。
- `confidence`：目录解析可信度。

这个契约让 API、检索、排序、前端展示共享同一份判断，避免“前端看起来识别了车型，后端检索却把车型词当正文关键词”的错位。

## 完整资料单元

修理工要的不是“命中一页”，而是“命中一段完整资料”。因此资料切分后需要生成 material mapping：

- `material_unit_id`：稳定资料单元 id。
- `vehicle_refs`：绑定车型目录节点，可以只到品牌/车系，也可以精确到车型。
- `repair_refs`：绑定维修系统、子系统、部件和资料类型。
- `page_start/page_end`：完整资料页码范围。
- `content_refs`：文本 chunk 和 PDF 页图引用。
- `completeness`：声明单页、页组或跨页资料单元，以及是否完整。
- `provenance`：记录来源、解析器、置信度和审核状态。

例如 `2018年比亚迪秦防盗系统ECU端子图` 应该落成一个跨页资料单元，而不是两个互不相干的单页 chunk。

## 自动生成 material mapping

parser/chunker 输出 chunk 后，目录层先生成 material mapping，再交给检索或前端使用。当前生成器遵循保守规则：

- 以 chunk 的 `document_id/source_file/page_start/page_end/chunk_type/section_title` 生成稳定 `material_unit_id`。
- 如果传入 `vehicle_intent` 和 `repair_intent`，优先采用用户问题解析结果。
- 如果同时传入目录树，生成器会用 chunk 正文再次补全更细的子系统，例如从“防盗控制器”补到 `anti_theft_ecu`。
- 如果没有明确目录命中，仍保留合法低置信映射，避免完整页组在管线中丢失。
- 当 chunk metadata 已声明 `content_unit.unit_type` 且页码跨页时，标记为 `cross_page_unit`，前端必须整组展示。
- `page_image_base_uri` 会为页码范围内每一页生成 `page_image_uri`，支撑“文字 + 原页图”完整输出。

这层解决的是“命中资料单元”的工程合同，不直接改变 API 查询行为。下一阶段再把 query intent、material mapping 和 retrieval trace 接入 `services/api-query`。
